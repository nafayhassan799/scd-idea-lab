"""Collect public launch, repository and package records via M5."""

import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from contracts.producer_trace import ProducerTrace
from contracts.scouting import (
    FetchRequest,
    FetchResponse,
    GitHubSearch,
    HackerNewsFeed,
    HackerNewsItem,
    NpmSearch,
    PublicRecord,
    ScoutRequest,
    ScoutResponse,
    ScoutSource,
    ServiceError,
    Source,
    SourceTrace,
    Tier,
)
from services.source_api import SourceFailure, emit_trace

SCOUT_SECONDS = 45.0
TOOL_SECONDS = 12.0
STOP_ERRORS = {"approval_required", "budget_exhausted", "budget_unregistered", "source_rate_limited"}


class Tools(Protocol):
    def fetch(self, request: FetchRequest, timeout: float) -> FetchResponse: ...


class Scouts:
    def __init__(self, tools: Tools, trace: Callable[[SourceTrace], None] = emit_trace):
        self.tools = tools
        self.trace = trace

    def collect(self, request: ScoutRequest) -> ScoutResponse:
        started = time.monotonic()
        step_id = uuid4().hex
        with ThreadPoolExecutor(max_workers=len(request.sources), thread_name_prefix="m4-source") as executor:
            tasks = [executor.submit(self._source, request, source, step_id) for source in request.sources]
            sources = [task.result() for task in tasks]
        event = ProducerTrace(
            scope=request.scope, parent_step=request.parent_step, step_id=step_id, agent="scouts",
            kind="decision", tool="scout_batch", ts=datetime.now(UTC),
            latency_ms=round((time.monotonic() - started) * 1000),
            status="partial" if any(source.status != "fresh" for source in sources) else "completed",
            evidence_count=sum(len(source.records) for source in sources),
        )
        print(event.model_dump_json(exclude_none=True), file=sys.stderr, flush=True)
        return ScoutResponse(scope=request.scope, parent_step=request.parent_step, step_id=step_id, sources=sources)

    def _source(self, request: ScoutRequest, source: Source, parent: str) -> ScoutSource:
        started = time.monotonic()
        deadline = started + SCOUT_SECONDS
        step_id = uuid4().hex
        limit = request.limit_per_source
        paged = {
            "hackernews": request.hn_offset > 0,
            "github": request.github_page > 1,
            "npm": request.npm_offset > 0,
        }
        tier: Tier = "deep" if limit > 5 or paged[source] else "standard"

        def fetch(operation: FetchRequest) -> FetchResponse:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SourceFailure("source_timeout")
            result = self.tools.fetch(operation, min(TOOL_SECONDS, remaining))
            if result.source != source or any(record.source != source for record in result.records):
                raise SourceFailure("tool_unavailable")
            return result

        try:
            if source == "hackernews":
                result = self._hackernews(request, tier, step_id, deadline, fetch)
            else:
                search: FetchRequest
                if source == "github":
                    search = GitHubSearch(
                        operation="github_search", scope=request.scope, parent_step=step_id,
                        tier=tier, query=request.query, limit=limit, page=request.github_page,
                    )
                else:
                    search = NpmSearch(
                        operation="npm_search", scope=request.scope, parent_step=step_id, tier=tier,
                        query=request.query, limit=limit, offset=request.npm_offset,
                    )
                batch = fetch(search)
                result = ScoutSource(
                    source=source, status=batch.status, records=batch.records, fetched_at=batch.fetched_at,
                    errors=[batch.warning] if batch.warning else [],
                    dropped_count=batch.dropped_count, has_more=batch.has_more,
                )
        except SourceFailure as exc:
            result = ScoutSource(source=source, status="unavailable", errors=[exc.error])
        self.trace(SourceTrace(
            scope=request.scope, parent_step=parent, step_id=step_id, agent="scouts",
            kind="decision", tool="collect", source=source, status=result.status,
            ts=datetime.now(UTC), latency_ms=round((time.monotonic() - started) * 1000),
            sanitized_count=sum(item.sanitized for item in result.records),
            error=result.errors[0].code if result.errors else None,
        ))
        return result

    @staticmethod
    def _hackernews(
        request: ScoutRequest, tier: Tier, step_id: str, deadline: float,
        fetch: Callable[[FetchRequest], FetchResponse],
    ) -> ScoutSource:
        feed = fetch(HackerNewsFeed(
            operation="hn_show", scope=request.scope, parent_step=step_id,
            tier=tier, limit=request.limit_per_source, offset=request.hn_offset,
        ))
        records: list[PublicRecord] = []
        errors: list[ServiceError] = [feed.warning] if feed.warning else []
        status = feed.status
        oldest = feed.fetched_at
        dropped = 0
        observed = 0
        for item_id in feed.item_ids:
            try:
                batch = fetch(HackerNewsItem(
                    operation="hn_item", scope=request.scope, parent_step=step_id, tier=tier, item_id=item_id,
                ))
            except SourceFailure as exc:
                errors.append(exc.error)
                if exc.error.code in STOP_ERRORS or time.monotonic() >= deadline:
                    break
                continue
            observed += 1
            oldest = min(oldest, batch.fetched_at)
            records.extend(batch.records)
            dropped += int(not batch.records)
            if batch.status == "stale":
                status = "stale"
            if batch.warning:
                errors.append(batch.warning)
        if feed.item_ids and not observed:
            return ScoutSource(source="hackernews", status="unavailable", errors=errors)
        return ScoutSource(
            source="hackernews", status=status, fetched_at=oldest, records=records,
            errors=errors, dropped_count=dropped, has_more=feed.has_more or observed < len(feed.item_ids),
        )
