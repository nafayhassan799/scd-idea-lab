"""Version-one M9 and M10 contracts and the M11 adapter."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, JsonValue, model_validator

from contracts.scouting import Correlated, Scope
from contracts.trends import Revision
from contracts.verdict import (
    Abstention,
    Confidence,
    Contract,
    Dimension,
    DimensionResult,
    DuplicateProduct,
    EffortEstimate,
    EvidenceItem,
    PositiveVersion,
    RiskBlocker,
    Score,
    ScoredDimension,
    StudentProfile,
    VerdictRequest,
)

Worker = Literal["demand", "competition", "feasibility", "risk"]
DETERMINISTIC_SCORER = "deterministic-evidence-rubric-v1"
WORKER_DIMENSIONS: dict[Worker, tuple[Dimension, ...]] = {
    "demand": (Dimension.DEMAND,),
    "competition": (Dimension.COMPETITION, Dimension.DIFFERENTIATION),
    "feasibility": (Dimension.FEASIBILITY, Dimension.LEARNING),
    "risk": (Dimension.RISK,),
}
Term = Annotated[str, Field(min_length=2, max_length=96)]
Identity = Annotated[str, Field(min_length=1, max_length=128)]
Query = Annotated[str, Field(min_length=2, max_length=500)]
Terms = Annotated[list[Term], Field(max_length=8)]
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Proposal(Contract):
    idea_id: Identity
    version: Annotated[int, Field(strict=True, gt=0)]
    title: Annotated[str, Field(min_length=2, max_length=150)]
    summary: Annotated[str, Field(min_length=5, max_length=1200)]
    audience: Term
    core_features: Annotated[list[Term], Field(min_length=1, max_length=8)]
    differentiators: Terms = Field(default_factory=list)
    required_skills: Terms = Field(default_factory=list)
    learning_targets: Terms = Field(default_factory=list)
    dependencies: Terms = Field(default_factory=list)
    complexity: Literal["small", "moderate", "large"] | None = None
    compute: Literal["laptop", "free_gpu", "paid"] = "laptop"
    delivery: Literal["local", "hosted", "public"] = "local"
    sensitive_data: bool = False
    commercial_use: bool = False

    @model_validator(mode="after")
    def unique_terms(self) -> Self:
        for values in (self.core_features, self.differentiators, self.required_skills,
                       self.learning_targets, self.dependencies):
            if len({value.casefold() for value in values}) != len(values):
                raise ValueError("Proposal term lists must contain distinct entries.")
        return self


class EvidenceRequest(Contract):
    citations: Annotated[list[EvidenceItem], Field(max_length=16)] = Field(default_factory=list)
    retrieval_queries: Annotated[list[Query], Field(max_length=2)] = Field(default_factory=list)
    retrieval_limit: Annotated[int, Field(strict=True, ge=1, le=8)] = 6
    niche_id: Annotated[str, Field(pattern=r"^niche_[a-z0-9_]{1,64}_v[0-9]{1,3}$")] | None = None
    index_revision: Revision | None = None

    @model_validator(mode="after")
    def validate_citations(self) -> Self:
        ids = {citation.evidence_id for citation in self.citations}
        if len(ids) != len(self.citations):
            raise ValueError("Provide each citation ID at most once.")
        if any(
            len(item.evidence_id) > 128 or len(item.card_id) > 128 or len(item.quote) > 1800
            or len(item.source) > 48 or len(item.independent_source_id) > 128 or len(str(item.url)) > 2048
            for item in self.citations
        ):
            raise ValueError("Citation fields exceed the request bounds.")
        return self


class RunContext(Correlated):
    idea: Proposal
    profile: StudentProfile

    @model_validator(mode="after")
    def bounded_profile(self) -> Self:
        if (
            len(self.profile.user_id) > 128 or len(self.profile.skills) > 40 or len(self.profile.interests) > 40
            or any(len(value) > 96 for value in self.profile.skills + self.profile.interests)
            or self.profile.hours_per_week > 168 or self.profile.weeks_available > 104
            or self.profile.team_size > 50 or self.profile.version > 2**31 - 1
        ):
            raise ValueError("The saved profile exceeds M9 bounds.")
        return self


class ValidationRequest(RunContext):
    evidence: EvidenceRequest = Field(default_factory=EvidenceRequest)


class DemandRequest(ValidationRequest):
    worker: Literal["demand"] = "demand"


class CompetitionRequest(ValidationRequest):
    worker: Literal["competition"] = "competition"


class FeasibilityRequest(ValidationRequest):
    worker: Literal["feasibility"] = "feasibility"


class RiskRequest(ValidationRequest):
    worker: Literal["risk"] = "risk"


class ScoringContext(Correlated):
    idea_id: Identity
    idea_version: PositiveVersion
    profile_version: PositiveVersion
    index_revision: Revision | None = None
    as_of: date
    evidence_model_revision: Identity | None = None
    rubric_version: Identity
    backend: Identity


class RubricTask(ScoringContext):
    """M10 POST /score candidate request. Evidence strings are untrusted data."""

    dimension: Dimension
    idea: Proposal
    profile: StudentProfile
    evidence: Annotated[list[EvidenceItem], Field(max_length=38)]
    qualifying_ids: Annotated[list[Identity], Field(max_length=38)]
    features: Annotated[dict[str, JsonValue], Field(max_length=24)]
    suggested_score: Score | None = None
    suggested_confidence: Confidence | None = None
    rationale: Annotated[str, Field(min_length=1, max_length=1000)]


class BackendDecision(Contract):
    """M10 returns this exact decision shape for one dimension."""

    schema_version: Literal["1"] = "1"
    dimension: Dimension
    rubric_version: Identity
    model: Identity
    score: Score | None = None
    confidence: Confidence | None = None
    reason: Annotated[str, Field(min_length=1, max_length=1000)]
    evidence_ids: Annotated[list[Identity], Field(max_length=38)] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_decision(self) -> Self:
        if self.score is None:
            if self.confidence is not None or self.evidence_ids:
                raise ValueError("An abstention has no confidence or score citations.")
        elif self.confidence is None or not self.evidence_ids or len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("A score requires confidence and distinct supporting citations.")
        return self


class WorkerResult(Contract):
    worker: Worker
    basis: Fingerprint
    status: Literal["completed", "timeout", "unavailable"]
    latency_ms: Annotated[int, Field(ge=0)]
    scores: Annotated[list[DimensionResult], Field(min_length=1, max_length=2)]
    effort: EffortEstimate | None = None
    blockers: list[RiskBlocker] = Field(default_factory=list)
    duplicates: list[DuplicateProduct] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_worker(self) -> Self:
        if tuple(score.dimension for score in self.scores) != WORKER_DIMENSIONS[self.worker]:
            raise ValueError("The worker must return its own dimensions in order.")
        if self.status == "timeout" and not isinstance(self.scores[-1], Abstention):
            raise ValueError("A timed-out worker must abstain on its unfinished dimensions.")
        if self.status == "unavailable" and (
            any(isinstance(score, ScoredDimension) for score in self.scores)
            or self.effort is not None or self.blockers or self.duplicates
        ):
            raise ValueError("An unavailable worker can only return abstentions.")
        if (
            (self.effort is not None and self.worker != "feasibility")
            or (self.blockers and self.worker != "risk")
            or (self.duplicates and self.worker != "competition")
        ):
            raise ValueError("The worker returned gate facts outside its scope.")
        return self


class RevisionScoring(Contract):
    request: ValidationRequest
    previous_workers: Annotated[list[WorkerResult], Field(max_length=4)] = Field(default_factory=list)
    previous_model_revision: Identity | None = None


class ClaimAudit(Contract):
    request: ValidationRequest
    dimension: Dimension
    as_of: date


class DemandResult(WorkerResult):
    worker: Literal["demand"]


class CompetitionResult(WorkerResult):
    worker: Literal["competition"]


class FeasibilityResult(WorkerResult):
    worker: Literal["feasibility"]


class RiskResult(WorkerResult):
    worker: Literal["risk"]


class EvidenceSummary(Contract):
    status: Literal["verified", "partial", "unavailable"]
    independent_sources: Annotated[int, Field(ge=0)]
    platforms: Annotated[int, Field(ge=0)]
    retrieval_calls: Annotated[int, Field(ge=0, le=2)]
    citation_checks: Annotated[int, Field(ge=0, le=38)]
    retries: Annotated[int, Field(ge=0)]
    trends_status: Literal["not_requested", "available", "unavailable"]
    trends_analysis_id: Identity | None = None
    trend_classification: Literal["rising", "flat", "saturated", "insufficient_evidence"] | None = None
    gap_status: Literal["supported", "insufficient_evidence"] | None = None


class WorkerResponse(ScoringContext):
    observed_at: AwareDatetime
    evidence: list[EvidenceItem]
    coverage: EvidenceSummary
    result: Annotated[DemandResult | CompetitionResult | FeasibilityResult | RiskResult, Field(discriminator="worker")]


class ValidationResponse(ScoringContext):
    observed_at: AwareDatetime
    workers: Annotated[list[WorkerResult], Field(min_length=4, max_length=4)]
    coverage: EvidenceSummary
    additional_evidence: list[Dimension]
    verdict_request: VerdictRequest

    @model_validator(mode="after")
    def consistent_versions(self) -> Self:
        if self.verdict_request.run_id != self.scope.id or (
            self.verdict_request.idea_id, self.verdict_request.version, self.verdict_request.profile.version
        ) != (self.idea_id, self.idea_version, self.profile_version):
            raise ValueError("Verdict payload must use the same run, idea and profile versions.")
        if tuple(worker.worker for worker in self.workers) != tuple(WORKER_DIMENSIONS):
            raise ValueError("The aggregate must include every worker in order.")
        return self


def verdict_payload(scope: Scope, idea: Proposal, profile: StudentProfile, evidence: list[EvidenceItem],
                    results: list[WorkerResult]) -> VerdictRequest:
    scores = {result.dimension: result for worker in results for result in worker.scores}
    return VerdictRequest(
        run_id=scope.id,
        idea_id=idea.idea_id,
        version=idea.version,
        profile=profile,
        evidence=evidence,
        scores=[scores[dimension] for dimension in Dimension],
        estimated_effort=next((worker.effort for worker in results if worker.effort is not None), None),
        risk_blockers=[item for worker in results for item in worker.blockers],
        same_user_duplicates=[item for worker in results for item in worker.duplicates],
    )
