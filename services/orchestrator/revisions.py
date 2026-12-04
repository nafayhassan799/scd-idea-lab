from typing import Literal
from uuid import UUID

from contracts.validation import RunStatus, RunWhatIfContext, WhatIfChoice
from contracts.verdict import Contract, EvidenceItem, ScoredDimension, VerdictRequest

NARROW_CAMPUS = WhatIfChoice(
    change_id="narrow-campus-segment",
    description="Focus on student clubs that need a read-only CSV importer with header checks.",
)


class RecordedRevision(Contract):
    evidence: EvidenceItem
    score: ScoredDimension


def available_changes(
    base: RunWhatIfContext, revision: RecordedRevision
) -> list[WhatIfChoice]:
    result = base.result
    if (
        base.status != RunStatus.COMPLETED
        or base.fixture != "portfolio"
        or result is None
    ):
        return []
    for option in result.what_would_make_go:
        if (
            option.dimension == revision.score.dimension
            and option.target_score <= revision.score.score
        ):
            return [NARROW_CAMPUS]
    return []


def apply_recorded_change(
    base: RunWhatIfContext, revision: RecordedRevision, run_id: UUID
) -> tuple[str, VerdictRequest, Literal["portfolio-narrowed"]]:
    original = base.request
    revised = VerdictRequest.model_validate(
        {
            **original.model_dump(),
            "run_id": run_id.hex,
            "version": original.version + 1,
            "evidence": [*original.evidence, revision.evidence],
            "scores": [
                revision.score
                if result.dimension == revision.score.dimension
                else result
                for result in original.scores
            ],
        }
    )
    return f"{base.idea}\n\n{NARROW_CAMPUS.description}", revised, "portfolio-narrowed"
