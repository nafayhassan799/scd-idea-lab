"""M5 hosted model adapter with durable, idempotent budget accounting."""

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from math import ceil
from uuid import uuid4

from pydantic import ValidationError

from contracts.inference import (
    GROQ_MODEL,
    HOSTED_MODEL,
    HostedBudget,
    HostedBudgetStatus,
    HostedInference,
    HostedResponse,
)
from services.source_api import SourceFailure
from services.tools.state import Store
from services.tools.transport import PublicTransport

HOST = "api.groq.com"
ENDPOINT = f"https://{HOST}/openai/v1/chat/completions"
SCHEMA = """
CREATE TABLE IF NOT EXISTS inference_budget (
    kind TEXT, id TEXT, approval TEXT, requests INTEGER, tokens INTEGER, micros INTEGER, PRIMARY KEY(kind,id)
);
CREATE TABLE IF NOT EXISTS inference_attempt (
    kind TEXT, id TEXT, request TEXT, fingerprint TEXT, tokens INTEGER, micros INTEGER,
    created REAL, state TEXT, result TEXT, PRIMARY KEY(kind,id,request)
);
CREATE INDEX IF NOT EXISTS inference_attempt_time ON inference_attempt(created);
"""


@dataclass(frozen=True)
class PriceCeilings:
    input_micros_per_million: int
    output_micros_per_million: int

    def maximum(self, input_tokens: int, output_tokens: int) -> int:
        numerator = input_tokens * self.input_micros_per_million + output_tokens * self.output_micros_per_million
        return (numerator + 999_999) // 1_000_000


class HostedLedger:
    def __init__(self, store: Store):
        self.store = store
        with store.transaction() as db:
            db.executescript(SCHEMA)

    def budget(self, request: HostedBudget) -> HostedBudgetStatus:
        key = (request.scope.kind, request.scope.id)
        terms = (request.approval_id, request.requests, request.tokens, request.usd_micros)
        with self.store.transaction(write=True) as db:
            admission = db.execute("SELECT approval_id FROM budgets WHERE kind=? AND id=?", key).fetchone()
            if admission is None or admission["approval_id"] != request.approval_id:
                raise SourceFailure("approval_required")
            previous = db.execute("SELECT approval,requests,tokens,micros FROM inference_budget WHERE kind=? AND id=?", key).fetchone()
            if previous is None:
                db.execute("INSERT INTO inference_budget VALUES (?,?,?,?,?,?)", (*key, *terms))
            elif tuple(previous) != terms:
                raise SourceFailure("budget_conflict")
            used = db.execute(
                "SELECT count(*),coalesce(sum(tokens),0),coalesce(sum(micros),0) FROM inference_attempt WHERE kind=? AND id=?", key,
            ).fetchone()
            assert used is not None
        return HostedBudgetStatus(**request.model_dump(), requests_used=used[0], tokens_reserved_or_used=used[1],
                                  usd_micros_reserved_or_used=used[2])

    def reserve(self, request: HostedInference, tokens: int, micros: int, now: float) -> HostedResponse | None:
        scope = (request.scope.kind, request.scope.id)
        key = (*scope, request.request_id)
        # The same logical request can be retried after a transport failure. The caller's parent
        # step can change without admitting a second provider invocation.
        material = request.model_dump_json(exclude={"parent_step"})
        fingerprint = hashlib.sha256(material.encode("utf-8")).hexdigest()
        with self.store.transaction(write=True) as db:
            budget = db.execute("SELECT * FROM inference_budget WHERE kind=? AND id=?", scope).fetchone()
            if budget is None:
                raise SourceFailure("approval_required")
            attempt = db.execute(
                "SELECT * FROM inference_attempt WHERE kind=? AND id=? AND request=?", key,
            ).fetchone()
            if attempt is not None:
                if attempt["fingerprint"] != fingerprint:
                    raise SourceFailure("budget_conflict")
                if attempt["state"] != "succeeded":
                    raise SourceFailure("source_unavailable")
                return HostedResponse.model_validate_json(attempt["result"])
            usage = db.execute(
                "SELECT count(*),coalesce(sum(tokens),0),coalesce(sum(micros),0) FROM inference_attempt WHERE kind=? AND id=?",
                scope,
            ).fetchone()
            assert usage is not None
            if usage[0] + 1 > budget["requests"] or usage[1] + tokens > budget["tokens"] or usage[2] + micros > budget["micros"]:
                raise SourceFailure("budget_exhausted")
            recent = db.execute(
                "SELECT count(*),min(created) FROM inference_attempt WHERE created>?", (now - 60,),
            ).fetchone()
            if recent is not None and recent[0] >= 4:
                raise SourceFailure("source_rate_limited", max(1, ceil(recent[1] + 60 - now)))
            db.execute("INSERT INTO inference_attempt VALUES (?,?,?,?,?,?,?,'pending',NULL)",
                       (*key, fingerprint, tokens, micros, now))
        return None

    def finish(self, request: HostedInference, reply: HostedResponse | None) -> None:
        key = (request.scope.kind, request.scope.id, request.request_id)
        with self.store.transaction(write=True) as db:
            if reply is None:
                db.execute("UPDATE inference_attempt SET state='failed' WHERE kind=? AND id=? AND request=?", key)
            else:
                measured = (reply.input_tokens + reply.output_tokens
                            if reply.input_tokens is not None and reply.output_tokens is not None else None)
                db.execute(
                    "UPDATE inference_attempt SET state='succeeded',result=?,tokens=coalesce(?,tokens),micros=? "
                    "WHERE kind=? AND id=? AND request=?",
                    (reply.model_dump_json(), measured, reply.accounted_usd_micros, *key),
                )


class HostedProvider:
    def __init__(self, ledger: HostedLedger, transport: PublicTransport, credential: str, prices: PriceCeilings,
                 clock: Callable[[], float] = time.time):
        self.ledger = ledger
        self.transport = transport
        self.credential = credential
        self.prices = prices
        self.clock = clock

    def inference(self, request: HostedInference) -> HostedResponse:
        started = time.monotonic()
        # UTF-8 bytes bound user-token count for this tokenizer. Reserve an additional
        # 128 tokens for the two-message provider template and count of special tokens.
        input_limit = len(request.system.encode("utf-8")) + len(request.context.encode("utf-8")) + 128
        if input_limit > 16_384:
            raise SourceFailure("invalid_request")
        budgeted = self.prices.maximum(input_limit, request.max_output_tokens)
        cached = False
        response = None
        status = "failed"
        budget_status = "not_admitted"
        failure = None
        try:
            response = self.ledger.reserve(request, input_limit + request.max_output_tokens, budgeted, self.clock())
            budget_status = "reserved"
            if response is not None:
                cached, status = True, "succeeded"
                budget_status = "cached"
                return response
            try:
                response = self.dispatch(request, budgeted)
            except SourceFailure:
                self.ledger.finish(request, None)
                raise
            self.ledger.finish(request, response)
            status = "succeeded"
            return response
        except SourceFailure as exc:
            failure = exc.error.code
            raise
        finally:
            print(json.dumps({
                "schema_version": "1", "scope": request.scope.model_dump(), "parent_step": request.parent_step,
                "step_id": uuid4().hex, "request_id": request.request_id, "agent": "tools",
                "kind": "tool_call", "tool": "hosted_inference",
                "model": HOSTED_MODEL, "status": status, "cache_hit": cached,
                "budget_status": budget_status, "error": failure, "ts": datetime.fromtimestamp(self.clock(), UTC).isoformat(),
                "latency_ms": round((time.monotonic() - started) * 1000),
                "tokens_in": response.input_tokens if response and not cached else None,
                "tokens_out": response.output_tokens if response and not cached else None,
                "accounted_usd_micros": 0 if cached else response.accounted_usd_micros if response else None,
            }), flush=True)

    def dispatch(self, request: HostedInference, reservation: int) -> HostedResponse:
        body = json.dumps({
            "model": GROQ_MODEL, "messages": [{"role": "system", "content": request.system},
                                            {"role": "user", "content": request.context}],
            "temperature": 0, "max_completion_tokens": request.max_output_tokens,
            "response_format": {"type": "json_object"}, "stream": False,
        }, ensure_ascii=False).encode("utf-8")
        answer = self.transport.post_json(ENDPOINT, HOST, {
            "Authorization": "Bearer " + self.credential, "Content-Type": "application/json",
            "Accept": "application/json", "Accept-Encoding": "identity",
        }, 10, body)
        if answer.status != 200:
            raise SourceFailure("source_unavailable")
        try:
            data = json.loads(answer.body)
            if data["model"] != GROQ_MODEL:
                raise ValueError("Unexpected provider model.")
            usage = data.get("usage") or {}
            tokens_in, tokens_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
            charge = (self.prices.maximum(tokens_in, tokens_out)
                      if type(tokens_in) is int and type(tokens_out) is int else reservation)
            return HostedResponse(
                text=data["choices"][0]["message"]["content"], input_tokens=tokens_in,
                output_tokens=tokens_out, accounted_usd_micros=charge,
            )
        except (KeyError, TypeError, IndexError, AttributeError, ValueError, ValidationError) as exc:
            raise SourceFailure("invalid_upstream") from exc
