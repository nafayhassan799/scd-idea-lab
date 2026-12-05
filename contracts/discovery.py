"""Messages for idea discovery and its resulting Validate runs."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from contracts.trends import GapCitation, Revision
from contracts.validation import IdeaId, RecordedFixture, RunStatus
from contracts.verdict import (
    Contract,
    Decision,
    EvidenceItem,
    Hours,
    NonEmpty,
    PositiveVersion,
    StudentProfile,
)

DiscoverMode = Literal["recorded", "live"]


class DiscoverDraft(Contract):
    niche: Annotated[str, Field(max_length=100)] = ""
    mode: DiscoverMode = "recorded"


class DiscoverInput(DiscoverDraft):
    profile: StudentProfile


class DuplicateObjection(Contract):
    product: NonEmpty
    audience_term: NonEmpty
    feature_terms: Annotated[list[NonEmpty], Field(min_length=2, max_length=6)]
    evidence: EvidenceItem


class ObjectionReview(Contract):
    supported: bool
    reason: NonEmpty


class LiveObjection(Contract):
    audience: Annotated[str, Field(min_length=2, max_length=96)]
    feature: Annotated[str, Field(min_length=2, max_length=96)]
    candidates: Annotated[list[GapCitation], Field(min_length=1, max_length=4)]


class LiveObjectionReview(Contract):
    supporting_evidence_ids: list[NonEmpty]
    reason: NonEmpty


class Proposal(Contract):
    key: NonEmpty
    title: NonEmpty
    idea: NonEmpty
    niche: NonEmpty
    fit: NonEmpty
    gap: NonEmpty
    evidence: Annotated[list[EvidenceItem], Field(min_length=1)]
    fixture: RecordedFixture | Literal["live"]
    objection: DuplicateObjection | None = None


class RecordedCandidate(Proposal):
    tags: list[NonEmpty]
    skills: list[NonEmpty]
    effort: Hours


class ProposalPlan(Contract):
    proposals: Annotated[list[Proposal], Field(max_length=4)]
    summary: NonEmpty


class DebateStep(Contract):
    agent: Literal["ideator", "gap_analyst", "skeptic", "critic"]
    idea: NonEmpty
    message: NonEmpty
    evidence: list[EvidenceItem] = Field(default_factory=list)


class DiscoveryRecord(Contract):
    summary: NonEmpty
    debate: list[DebateStep]
    mode: DiscoverMode = "recorded"
    analysis_id: str | None = None
    index_revision: Revision | None = None


class DiscoverStarted(Contract):
    run_id: NonEmpty


class DiscoveredIdea(Contract):
    run_id: NonEmpty
    idea_id: IdeaId
    title: NonEmpty
    niche: NonEmpty
    fit: NonEmpty
    gap: NonEmpty
    evidence: list[EvidenceItem]
    status: RunStatus
    decision: Decision | None = None
    score: float | None = None
    reason: str | None = None


class DiscoverResults(DiscoveryRecord):
    run_id: NonEmpty
    niche: str
    profile_version: PositiveVersion
    started_at: datetime
    status: RunStatus
    ideas: list[DiscoveredIdea]
