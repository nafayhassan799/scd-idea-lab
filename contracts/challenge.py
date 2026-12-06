"""Requests and results for reviewing a claim on a verdict."""

from typing import Annotated, Literal

from pydantic import Field

from contracts.validation import RunStarted
from contracts.verdict import (
    Contract,
    Dimension,
    DimensionResult,
    EvidenceItem,
    Hours,
    NonEmpty,
    PositiveVersion,
    ScoredDimension,
)


class ChallengeDraft(Contract):
    base_version: PositiveVersion
    dimension: Dimension


class CheckClaim(Contract):
    score: ScoredDimension
    evidence: list[EvidenceItem]
    estimated_hours: Hours | None = None
    available_hours: Hours | None = None


class LiveClaimReview(Contract):
    claim: CheckClaim
    reproduced: DimensionResult | None = None


class ClaimReview(Contract):
    dimension: Dimension
    outcome: Literal["supported", "unsupported", "unreviewed"]
    reason: NonEmpty
    reviewer_version: NonEmpty
    checked_evidence_ids: list[NonEmpty] = Field(default_factory=list)
    supporting_evidence_ids: list[NonEmpty] = Field(default_factory=list)


class CompletedChallenge(Contract):
    run_id: NonEmpty
    claim: NonEmpty
    review: ClaimReview
    new_run: RunStarted | None = None
    duration_ms: Annotated[float, Field(ge=0)] | None = None


class ChallengeHistory(Contract):
    items: list[CompletedChallenge]
