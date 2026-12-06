"""Shared gateway and orchestrator messages for Validate."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from contracts.discussion_approval import DiscussionSpec
from contracts.guidance import Guidance, Usage
from contracts.scouting import Query as PublicQuery
from contracts.validation_scoring import Term
from contracts.verdict import (
    Contract,
    Dimension,
    DimensionResult,
    NonEmpty,
    PositiveVersion,
    StudentProfile,
    VerdictRequest,
    VerdictResponse,
)

IDEA_ID_PATTERN = r"^idea-[0-9a-f]{32}$"
IdeaId = Annotated[str, Field(pattern=IDEA_ID_PATTERN)]
RecordedFixture = Literal[
    "portfolio", "thin-evidence", "portfolio-narrowed", "test-triage", "guided-evidence"
]
RunFixture = RecordedFixture | Literal["live"]


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_CLARIFICATION = "waiting_clarification"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"


class VerdictCacheStatus(StrEnum):
    HIT = "hit"
    MISS = "miss"
    BYPASS = "bypass"
    DISABLED = "disabled"
    UNAVAILABLE = "unavailable"


class LiveBrief(Contract):
    audience: Term
    feature: Term
    public_search: PublicQuery | None = None
    discussion: DiscussionSpec | None = None

    @model_validator(mode="after")
    def separate_searches(self) -> "LiveBrief":
        if self.public_search and self.discussion:
            raise ValueError("Public npm search and discussion collection require separate approvals.")
        return self

    @model_serializer(mode="wrap")
    def serialize_compatible(self, handler: SerializerFunctionWrapHandler) -> dict:
        result = handler(self)
        if self.discussion is None:
            result.pop("discussion", None)
        return result


class ValidationDraft(Contract):
    title: Annotated[str, Field(min_length=1, max_length=160)]
    idea: Annotated[str, Field(min_length=1, max_length=4000)]
    fixture: Literal["portfolio", "thin-evidence", "guided-evidence", "live"]
    live: LiveBrief | None = None

    @model_validator(mode="after")
    def validate_live(self) -> "ValidationDraft":
        if (self.fixture == "live") != (self.live is not None):
            raise ValueError("Live validation requires a live brief.")
        if self.live and not (2 <= len(self.title) <= 150 and 5 <= len(self.idea) <= 1200):
            raise ValueError("Live validation requires a title of 2–150 and a description of 5–1200 characters.")
        return self


class ValidateInput(ValidationDraft):
    profile: StudentProfile


class RunStarted(Contract):
    run_id: NonEmpty
    idea_id: IdeaId
    version: PositiveVersion
    status: Literal[RunStatus.QUEUED, RunStatus.WAITING_CLARIFICATION, RunStatus.WAITING_APPROVAL] = (
        RunStatus.QUEUED
    )


class RunSummary(Contract):
    run_id: NonEmpty
    idea_id: IdeaId
    version: PositiveVersion
    title: NonEmpty
    status: RunStatus
    profile_version: PositiveVersion
    created_at: datetime
    updated_at: datetime


class RunHistory(Contract):
    items: list[RunSummary]
    next_offset: Annotated[int, Field(ge=0)] | None


class RunSnapshot(RunSummary):
    idea: NonEmpty
    result: VerdictResponse | None = None
    error: str | None = None
    guidance: Guidance | None = None


class RunWhatIfContext(RunSnapshot):
    fixture: RunFixture
    request: VerdictRequest


WhatIfChange = Literal["narrow-campus-segment", "revise-live-scope"]


class LiveScopeEdit(Contract):
    audience: Term
    feature: Term


class WhatIfChoice(Contract):
    change_id: WhatIfChange
    description: NonEmpty
    live: LiveScopeEdit | None = None


class IdeaWhatIf(Contract):
    idea_id: IdeaId
    base_version: PositiveVersion
    options: list[WhatIfChoice]


class ApplyIdeaWhatIf(Contract):
    base_version: PositiveVersion
    change_id: WhatIfChange
    live: LiveScopeEdit | None = None

    @model_validator(mode="after")
    def match_edit(self) -> "ApplyIdeaWhatIf":
        if (self.change_id == "revise-live-scope") != (self.live is not None):
            raise ValueError("A live revision requires an audience and core feature.")
        return self


class DimensionComparison(Contract):
    dimension: Dimension
    left: DimensionResult
    right: DimensionResult


class RunComparison(Contract):
    left: RunSnapshot
    right: RunSnapshot
    dimensions: list[DimensionComparison]


class RunEvent(Contract):
    sequence: Annotated[int, Field(ge=1)]
    run_id: NonEmpty
    status: RunStatus
    agent: NonEmpty
    message: NonEmpty
    tool: str | None = None
    spend_usd: Literal[0] = 0
    recorded_usage: Usage | None = None
    live_usage: Usage | None = None
    duration_ms: Annotated[float, Field(ge=0)] | None = None
    verdict_cache: VerdictCacheStatus | None = None
