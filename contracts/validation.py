"""Shared gateway and orchestrator messages for Validate."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from contracts.guidance import Guidance, Usage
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


class ValidationDraft(Contract):
    title: Annotated[str, Field(min_length=1, max_length=160)]
    idea: Annotated[str, Field(min_length=1, max_length=4000)]
    fixture: Literal["portfolio", "thin-evidence", "guided-evidence"]


class ValidateInput(ValidationDraft):
    profile: StudentProfile


class RunStarted(Contract):
    run_id: NonEmpty
    idea_id: IdeaId
    version: PositiveVersion
    status: Literal[RunStatus.QUEUED, RunStatus.WAITING_CLARIFICATION] = (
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
    fixture: RecordedFixture
    request: VerdictRequest


class WhatIfChoice(Contract):
    change_id: Literal["narrow-campus-segment"]
    description: NonEmpty


class IdeaWhatIf(Contract):
    idea_id: IdeaId
    base_version: PositiveVersion
    options: list[WhatIfChoice]


class ApplyIdeaWhatIf(Contract):
    base_version: PositiveVersion
    change_id: Literal["narrow-campus-segment"]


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
    duration_ms: Annotated[float, Field(ge=0)] | None = None
    verdict_cache: VerdictCacheStatus | None = None
