"""Privacy-bounded projection for producer JSON lines consumed by AgenticOps."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from contracts.scouting import Correlated, StepId

Count = Annotated[int, Field(ge=0)]
Tag = Annotated[str, Field(min_length=1, max_length=180, pattern=r"^[A-Za-z0-9_:.@/-]+$")]


class ProducerTrace(Correlated):
    step_id: StepId
    agent: Tag
    kind: Literal["tool_call", "model_call", "decision"]
    tool: Tag
    ts: AwareDatetime
    latency_ms: Count
    status: Tag | None = None
    source: Tag | None = None
    error: Tag | None = None
    route: Tag | None = None
    model: Tag | None = None
    model_revision: Tag | None = None
    index_revision: Tag | None = None
    prompt_version: Tag | None = None
    rubric_version: Tag | None = None
    budget_status: Tag | None = None
    fallback_status: Tag | None = None
    abstention_code: Tag | None = None
    tokens_in: Count | None = None
    tokens_out: Count | None = None
    local_tokens_in: Count | None = None
    local_tokens_out: Count | None = None
    accounted_usd_micros: Count | None = None
    retries: Count | None = None
    pages: Count | None = None
    cache_hit: bool | None = None
    evidence_count: Count | None = None
    abstentions: Count | None = None

    @classmethod
    def project(cls, producer: dict) -> "ProducerTrace":
        selected = {name: producer[name] for name in cls.model_fields if name in producer}
        if "evidence_count" not in selected and "hits" in producer:
            selected["evidence_count"] = producer["hits"]
        if "accounted_usd_micros" not in selected and producer.get("cost_usd") == 0:
            selected["accounted_usd_micros"] = 0
        if "budget_status" not in selected and producer.get("error") in {
            "approval_required", "budget_unregistered", "budget_exhausted", "budget_conflict",
        }:
            selected["budget_status"] = producer["error"]
        return cls.model_validate(selected)
