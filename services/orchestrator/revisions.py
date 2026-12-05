from typing import Literal
from uuid import UUID

from contracts.scouting import Scope
from contracts.validation import (
    LiveScopeEdit,
    RunStatus,
    RunWhatIfContext,
    WhatIfChoice,
)
from contracts.validation_scoring import EvidenceRequest, ValidationRequest
from contracts.verdict import (
    Abstention,
    Contract,
    Dimension,
    EvidenceItem,
    ScoredDimension,
    VerdictRequest,
)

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


def live_option(scoring: ValidationRequest) -> WhatIfChoice:
    return WhatIfChoice(
        change_id="revise-live-scope",
        description="Change the target audience or core feature and validate the revised scope.",
        live=LiveScopeEdit(audience=scoring.idea.audience, feature=scoring.idea.core_features[0]),
    )


def apply_live_change(
    scoring: ValidationRequest, edit: LiveScopeEdit, run_id: UUID,
) -> tuple[str, VerdictRequest, ValidationRequest]:
    idea = scoring.idea
    audience, feature = " ".join(edit.audience.split()), " ".join(edit.feature.split())
    before = (" ".join(idea.audience.casefold().split()), " ".join(idea.core_features[0].casefold().split()))
    if (audience.casefold(), feature.casefold()) == before:
        raise ValueError("Change the audience or core feature before applying the revision.")
    description = f"{idea.summary}\n\nRevised audience: {audience}. Revised core feature: {feature}."
    proposal = type(idea).model_validate({
        **idea.model_dump(), "version": idea.version + 1,
        "audience": audience, "core_features": [feature, *(
            value for value in idea.core_features[1:] if value.casefold() != feature.casefold()
        )],
    })
    requested = ValidationRequest(
        scope=Scope(kind="run", id=run_id.hex), parent_step="live-what-if",
        idea=proposal, profile=scoring.profile,
        evidence=EvidenceRequest(retrieval_queries=list(dict.fromkeys([feature, f"{audience} {feature}"]))),
    )
    placeholder = VerdictRequest(
        run_id=run_id.hex, idea_id=idea.idea_id, version=proposal.version, profile=scoring.profile, evidence=[],
        scores=[Abstention(status="abstained", dimension=value, reason="Live scoring is pending.",
                            rubric_version="pending") for value in Dimension],
    )
    return description, placeholder, requested
