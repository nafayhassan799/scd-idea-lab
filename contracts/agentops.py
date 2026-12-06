"""Owner-scoped operational metrics, run traces, and replay responses."""

from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, Field

from contracts.challenge import CompletedChallenge
from contracts.producer_trace import ProducerTrace, Tag
from contracts.trends import Revision
from contracts.validation import RunEvent, RunStatus
from contracts.verdict import (
    Contract,
    Decision,
    NonEmpty,
    PositiveVersion,
    WeightedScore,
)

Count = Annotated[int, Field(ge=0)]
Amount = Annotated[float, Field(ge=0)]


class ObservedRun(Contract):
    run_id: NonEmpty
    title: NonEmpty
    version: PositiveVersion
    status: RunStatus
    created_at: datetime


class TraceStep(Contract):
    recorded_at: datetime | None
    event: RunEvent


class VerdictFingerprint(Contract):
    verdict: Decision
    score: WeightedScore | None
    rules_version: NonEmpty
    engine_version: NonEmpty


class RunTrace(Contract):
    run: ObservedRun
    events: list[TraceStep]
    challenges: list[CompletedChallenge]
    verdict: VerdictFingerprint | None
    producer_steps: list[ProducerTrace] = Field(default_factory=list)


class BudgetMetrics(Contract):
    approved: Count
    declined: Count
    waiting: Count


class SpendMetrics(Contract):
    actual_usd: Amount
    recorded_cents: Count


class AgentLatency(Contract):
    agent: NonEmpty
    calls: Count
    average_ms: Amount
    p95_ms: Amount


class CorpusDriftSummary(Contract):
    run_id: Tag
    observed_at: AwareDatetime
    index_revision: Revision
    baseline_index_revision: Revision
    warnings: Count
    critical: Count


class MetricsDashboard(Contract):
    run_counts: dict[RunStatus, Count]
    verdict_counts: dict[Decision, Count]
    budget: BudgetMetrics
    spend: SpendMetrics
    verdict_cache_hits: Count = 0
    verdict_cache_misses: Count = 0
    latency: list[AgentLatency]
    recent_runs: list[ObservedRun]
    corpus_drift: CorpusDriftSummary | None = None


class ReplayResult(Contract):
    run_id: NonEmpty
    original: VerdictFingerprint
    replayed: VerdictFingerprint
    matches: bool
    changed_fields: list[NonEmpty]
    duration_ms: Amount
