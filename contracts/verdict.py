"""Version-one data exchanged by the orchestration, scoring and verdict services."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, JsonValue, model_validator

NonEmpty = Annotated[str, Field(min_length=1)]
PositiveVersion = Annotated[int, Field(gt=0)]
Hours = Annotated[float, Field(ge=0)]
Score = Annotated[float, Field(ge=0, le=5)]
Confidence = Annotated[float, Field(ge=0, le=1)]
WeightedScore = Annotated[float, Field(ge=0, le=100)]
GateName = Literal["evidence", "feasibility", "risk", "duplicate"]


class Contract(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )


class Dimension(StrEnum):
    DEMAND = "demand_pain"
    COMPETITION = "competition"
    DIFFERENTIATION = "differentiation"
    FEASIBILITY = "feasibility"
    RISK = "risk"
    LEARNING = "learning"


class Goal(StrEnum):
    STARTUP = "startup"
    PORTFOLIO = "portfolio"
    COURSE = "course_project"


class Decision(StrEnum):
    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT = "INSUFFICIENT_EVIDENCE"


class ProfileDetails(Contract):
    skills: list[NonEmpty]
    hours_per_week: Hours
    weeks_available: PositiveVersion
    team_size: PositiveVersion
    compute: Literal["laptop", "free_gpu", "paid"]
    goal: Goal
    interests: list[NonEmpty] = Field(default_factory=list)


class StudentProfile(ProfileDetails):
    user_id: NonEmpty
    version: PositiveVersion


class EvidenceItem(Contract):
    evidence_id: NonEmpty
    card_id: NonEmpty
    quote: NonEmpty
    source: NonEmpty
    independent_source_id: NonEmpty
    url: HttpUrl


class Provenance(Contract):
    evidence_ids: Annotated[list[NonEmpty], Field(min_length=1)]


class ScoredDimension(Provenance):
    status: Literal["scored"]
    dimension: Dimension
    score: Score
    confidence: Confidence
    reason: NonEmpty
    rubric_version: NonEmpty
    model: NonEmpty
    features: dict[str, JsonValue] = Field(default_factory=dict)


class Abstention(Contract):
    status: Literal["abstained"]
    dimension: Dimension
    reason: NonEmpty
    rubric_version: NonEmpty


DimensionResult = Annotated[ScoredDimension | Abstention, Field(discriminator="status")]


class EffortEstimate(Provenance):
    hours: Hours


class RiskBlocker(Provenance):
    reason: NonEmpty


class DuplicateProduct(Provenance):
    name: NonEmpty


class AcceptedObjection(Provenance):
    claim_id: NonEmpty
    dimension: Dimension


class VerdictRequest(Contract):
    schema_version: Literal["1"] = "1"
    run_id: NonEmpty
    idea_id: NonEmpty
    version: PositiveVersion
    idea_fingerprint: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    profile: StudentProfile
    evidence: list[EvidenceItem]
    scores: Annotated[list[DimensionResult], Field(min_length=6, max_length=6)]
    estimated_effort: EffortEstimate | None = None
    risk_blockers: list[RiskBlocker] = Field(default_factory=list)
    same_user_duplicates: list[DuplicateProduct] = Field(default_factory=list)
    accepted_objections: list[AcceptedObjection] = Field(default_factory=list)

    @model_validator(mode="after")
    def verify_references(self) -> "VerdictRequest":
        if {score.dimension for score in self.scores} != set(Dimension):
            raise ValueError("Provide exactly one result for each dimension.")
        evidence_ids = {item.evidence_id for item in self.evidence}
        if len(evidence_ids) != len(self.evidence):
            raise ValueError("Evidence IDs must be unique.")
        claims = {objection.claim_id for objection in self.accepted_objections}
        if len(claims) != len(self.accepted_objections):
            raise ValueError("An accepted objection can be counted only once.")
        cited: list[Provenance] = [
            score for score in self.scores if isinstance(score, ScoredDimension)
        ]
        if self.estimated_effort is not None:
            cited.append(self.estimated_effort)
        cited.extend(self.risk_blockers)
        cited.extend(self.same_user_duplicates)
        cited.extend(self.accepted_objections)
        for item in cited:
            if set(item.evidence_ids) - evidence_ids:
                raise ValueError(
                    "Citations must reference evidence supplied in the request."
                )
        return self


class GateResult(Contract):
    gate: GateName
    status: Literal["pass", "fail", "unknown", "not_checked"]
    reason: NonEmpty


class SensitivityFlip(Contract):
    change: NonEmpty
    verdict: Decision
    score: WeightedScore | None


class Sensitivity(Contract):
    runs: Annotated[int, Field(ge=0)]
    flips: list[SensitivityFlip]


class WhatIfOption(Contract):
    dimension: Dimension
    current_score: Score
    target_score: Score
    increase: Score
    projected_score: WeightedScore
    change: NonEmpty


class VerdictResponse(Contract):
    schema_version: Literal["1"] = "1"
    run_id: NonEmpty
    idea_id: NonEmpty
    version: PositiveVersion
    profile_version: PositiveVersion
    engine_version: NonEmpty
    rules_version: NonEmpty
    verdict: Decision
    reason: NonEmpty
    gates: list[GateResult]
    scores: list[DimensionResult]
    evidence: list[EvidenceItem]
    score: WeightedScore | None
    confidence: Confidence | None
    weights: dict[Dimension, WeightedScore]
    t_go: WeightedScore
    t_no: WeightedScore
    floor: Score
    weakest_dimension: Dimension | None
    stability: Literal["STABLE", "BORDERLINE"] | None
    sensitivity: Sensitivity
    what_would_make_go: list[WhatIfOption]


class WhatIfResponse(Contract):
    idea_id: NonEmpty
    version: PositiveVersion
    verdict: Decision
    options: list[WhatIfOption]
