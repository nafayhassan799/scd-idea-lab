"""Authorize, fetch, normalize and trace one controlled operation."""

import json
import math
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Protocol
from urllib.parse import urljoin
from uuid import uuid4

from contracts.scouting import FetchRequest, FetchResponse, Source, SourceTrace
from services.source_api import SourceFailure, emit_trace
from services.tools.discussion_allowlist import origin_for
from services.tools.sources import POLICIES, normalize, route
from services.tools.state import Store
from services.tools.transport import Reply, check_target

USER_AGENT = "IdeaLab-CS4032/1.0 (public academic scouting)"
HN_RULES = {"user-agent: *", "allow: /*.json$", "allow: /*.json?*$", "disallow: /"}
STALE_ERRORS = {"source_timeout", "source_unavailable", "source_rate_limited"}
ATTEMPT_SECONDS = 4.0
OPERATION_SECONDS = 11.0


class GetTransport(Protocol):
    def get(self, url: str, host: str, headers: dict[str, str], timeout: float) -> Reply: ...


@dataclass
class Attempt:
    deadline: float
    pages: int = 0
    retries: int = 0


def retry_delay(headers: dict[str, str], now: float) -> int:
    value = headers.get("retry-after")
    if value:
        try:
            return max(1, int(value))
        except ValueError:
            try:
                return max(1, math.ceil(parsedate_to_datetime(value).timestamp() - now))
            except (ValueError, OverflowError, OSError):
                pass
    if headers.get("x-ratelimit-remaining") == "0":
        try:
            return max(1, math.ceil(int(headers["x-ratelimit-reset"]) - now))
        except (ValueError, KeyError, OverflowError):
            pass
    return 60


class Fetcher:
    def __init__(
        self, store: Store, transport: GetTransport, github_token: str = "",
        *, clock: Callable[[], float] = time.time, monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep, trace: Callable[[SourceTrace], None] = emit_trace,
        discussion_allowlist: frozenset[tuple[str, str, str, str]] = frozenset(),
    ):
        self.store = store
        self.transport = transport
        self.github_token = github_token
        self.clock = clock
        self.monotonic = monotonic
        self.sleep = sleep
        self.trace = trace
        self.discussion_allowlist = discussion_allowlist

    def _get(self, request: FetchRequest, source: Source, path: str, attempt: Attempt) -> Reply:
        policy = POLICIES[source]
        url = f"https://{policy.host}{path}"
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "identity"}
        if source == "github":
            headers["Accept"] = "application/vnd.github+json"
            headers["X-GitHub-Api-Version"] = "2026-03-10"
            if self.github_token:
                headers["Authorization"] = f"Bearer {self.github_token}"
        for number in range(2):
            remaining = attempt.deadline - self.monotonic()
            if remaining <= 0:
                raise SourceFailure("source_timeout")
            self.store.reserve_page(request, source, policy, self.clock())
            attempt.pages += 1
            attempt.retries += number
            try:
                response = self.transport.get(url, policy.host, headers, min(remaining, ATTEMPT_SECONDS))
                if response.status == 200:
                    return response
                if response.status in {301, 302, 303, 307, 308}:
                    check_target(urljoin(url, response.headers.get("location", "")), policy.host)
                    raise SourceFailure("redirect_denied")
                if response.status == 429 or (
                    response.status == 403 and (
                        "retry-after" in response.headers or response.headers.get("x-ratelimit-remaining") == "0"
                    )
                ):
                    now = self.clock()
                    delay = retry_delay(response.headers, now)
                    self.store.embargo(source, now + delay)
                    raise SourceFailure("source_rate_limited", delay)
                if response.status == 403 and source == "github":
                    self.store.embargo(source, self.clock() + 60)
                    raise SourceFailure("source_rate_limited", 60)
                if response.status < 500:
                    raise SourceFailure("invalid_upstream")
                raise SourceFailure("source_unavailable")
            except SourceFailure as exc:
                backoff = max(0.25, policy.minimum_gap)
                if (
                    number or exc.error.code not in {"source_timeout", "source_unavailable"}
                    or self.monotonic() + backoff >= attempt.deadline
                ):
                    raise
                self.sleep(backoff)
        raise AssertionError("Every attempt returns or raises.")

    def _check_robots(self, request: FetchRequest, path: str, attempt: Attempt) -> None:
        host = POLICIES["hackernews"].host
        if not path.endswith(".json"):
            raise SourceFailure("robots_denied")
        if self.store.robots_checked(host, self.clock()):
            return
        reply = self._get(request, "hackernews", "/robots.txt", attempt)
        try:
            lines = [
                line.partition("#")[0].strip().lower()
                for line in reply.body.decode("utf-8-sig").splitlines()
            ]
        except UnicodeError as exc:
            raise SourceFailure("robots_denied") from exc
        if (
            not reply.headers.get("content-type", "").startswith("text/plain")
            or {line for line in lines if line} != HN_RULES
            or next((line for line in lines if line), "") != "user-agent: *"
        ):
            raise SourceFailure("robots_denied")
        self.store.save_robots_check(host, self.clock())

    def fetch(self, request: FetchRequest) -> FetchResponse:
        source, path = route(request)
        step_id = uuid4().hex
        started = self.monotonic()
        attempt = Attempt(deadline=started + OPERATION_SECONDS)
        result: FetchResponse | None = None
        failure: SourceFailure | None = None
        try:
            result = self._fetch(request, source, path, step_id, attempt)
            return result
        except sqlite3.Error as exc:
            failure = SourceFailure("not_ready")
            raise failure from exc
        except SourceFailure as exc:
            failure = exc
            raise
        finally:
            error = result.warning if result else (failure.error if failure else None)
            self.trace(SourceTrace(
                scope=request.scope, parent_step=request.parent_step, step_id=step_id,
                agent="tools", kind="tool_call", tool=request.operation, source=source,
                status=result.status if result else "unavailable",
                ts=datetime.fromtimestamp(self.clock(), UTC),
                latency_ms=round((self.monotonic() - started) * 1000),
                pages=attempt.pages, retries=attempt.retries,
                cache_hit=result.cache_hit if result else False,
                sanitized_count=sum(item.sanitized for item in result.records) if result else 0,
                error=error.code if error else None,
            ))

    def _fetch(
        self, request: FetchRequest, source: Source, path: str, step_id: str, attempt: Attempt,
    ) -> FetchResponse:
        reviewed_origin = origin_for(request, self.discussion_allowlist)
        if request.operation in {"github_issue", "hn_comment"} and reviewed_origin is None:
            raise SourceFailure("destination_denied")
        self.store.reserve_step(request)
        policy = POLICIES[source]
        cache_key = "1:" + request.model_dump_json(exclude={"scope", "parent_step", "tier"})
        if reviewed_origin is not None:
            cache_key += ":origin:" + reviewed_origin
        cached = self.store.cached(cache_key)
        now = self.clock()
        if cached and now - cached[1] < policy.ttl:
            return FetchResponse(
                **cached[0].model_dump(), scope=request.scope, step_id=step_id, status="fresh", cache_hit=True,
            )
        try:
            if source == "hackernews":
                self._check_robots(request, path, attempt)
            response = self._get(request, source, path, attempt)
            if "json" not in response.headers.get("content-type", "").lower():
                raise SourceFailure("invalid_upstream")
            try:
                body = json.loads(response.body)
            except (UnicodeError, ValueError, RecursionError) as exc:
                raise SourceFailure("invalid_upstream") from exc
            fetched_at = self.clock()
            batch = normalize(request, body, datetime.fromtimestamp(fetched_at, UTC), reviewed_origin=reviewed_origin)
        except SourceFailure as exc:
            if (
                cached and exc.error.code in STALE_ERRORS
                and self.clock() - cached[1] < policy.ttl + policy.stale_for
            ):
                return FetchResponse(
                    **cached[0].model_dump(), scope=request.scope, step_id=step_id, status="stale",
                    cache_hit=True, warning=exc.error,
                )
            raise
        self.store.save(cache_key, batch, fetched_at)
        return FetchResponse(
            **batch.model_dump(), scope=request.scope, step_id=step_id, status="fresh", cache_hit=False,
        )
