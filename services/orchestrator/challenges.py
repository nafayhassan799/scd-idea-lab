from uuid import uuid4

import httpx2

from contracts.challenge import (
    CheckClaim,
    ClaimReview,
    CompletedChallenge,
    LiveClaimReview,
)
from contracts.scouting import Scope
from contracts.validation import RunStarted, RunWhatIfContext
from contracts.validation_scoring import ValidationRequest, ValidationResponse
from contracts.verdict import (
    Abstention,
    Dimension,
    DimensionResult,
    ScoredDimension,
    VerdictRequest,
)


def check_input(base: RunWhatIfContext, dimension: Dimension) -> CheckClaim | None:
    if base.result is None:
        return None
    score = next(
        (
            slot
            for slot in base.result.scores
            if isinstance(slot, ScoredDimension) and slot.dimension == dimension
        ),
        None,
    )
    if score is None:
        return None
    profile = base.request.profile
    effort = base.request.estimated_effort
    return CheckClaim(
        score=score,
        evidence=[
            item
            for item in base.result.evidence
            if item.evidence_id in score.evidence_ids
        ],
        estimated_hours=effort.hours if effort else None,
        available_hours=profile.hours_per_week * profile.weeks_available,
    )


async def review(client: httpx2.AsyncClient, payload: CheckClaim, *,
                 live: bool = False, reproduced: DimensionResult | None = None) -> ClaimReview:
    path = "/check/live" if live else "/check"
    body = LiveClaimReview(claim=payload, reproduced=reproduced) if live else payload
    response = await client.post(path, json=body.model_dump(mode="json"))
    response.raise_for_status()
    result = ClaimReview.model_validate_json(response.content)
    checked = {item.evidence_id for item in payload.evidence}
    supporting = set(result.supporting_evidence_ids)
    if (
        result.dimension != payload.score.dimension
        or set(result.checked_evidence_ids) != checked
        or not supporting <= checked
        or bool(supporting) != (result.outcome == "supported")
    ):
        raise ValueError(
            "Critic response does not match the evidence submitted for review."
        )
    return result


def complete(
    base: RunWhatIfContext, score: ScoredDimension, review: ClaimReview
) -> tuple[CompletedChallenge, VerdictRequest | None]:
    record = CompletedChallenge(run_id=base.run_id, claim=score.reason, review=review)
    if review.outcome != "unsupported":
        return record, None

    run_id = uuid4().hex
    version = base.version + 1
    abstention = Abstention(
        status="abstained",
        dimension=score.dimension,
        reason=f"The critic removed this claim. {review.reason}",
        rubric_version=score.rubric_version,
    )
    revision = VerdictRequest.model_validate(
        {
            **base.request.model_dump(),
            "run_id": run_id,
            "version": version,
            "scores": [
                abstention if candidate.dimension == score.dimension else candidate
                for candidate in base.request.scores
            ],
        }
    )
    record.new_run = RunStarted(run_id=run_id, idea_id=base.idea_id, version=version)
    return record, revision


def revise_live(
    scoring: ValidationRequest, scored: ValidationResponse, revision: VerdictRequest, dimension: Dimension,
) -> tuple[ValidationRequest, ValidationResponse]:
    scope = Scope(kind="run", id=revision.run_id)
    next_request = scoring.model_copy(update={
        "scope": scope, "parent_step": "live-challenge",
        "idea": scoring.idea.model_copy(update={"version": revision.version}),
    })
    replaced = next(slot for slot in revision.scores if slot.dimension == dimension)
    workers = [
        worker.model_copy(update={
            "basis": "0" * 64,
            "scores": [replaced if slot.dimension == dimension else slot for slot in worker.scores],
        }) if any(slot.dimension == dimension for slot in worker.scores) else worker
        for worker in scored.workers
    ]
    next_result = ValidationResponse.model_validate({
        **scored.model_dump(), "scope": scope, "parent_step": next_request.parent_step,
        "idea_version": revision.version, "verdict_request": revision, "workers": workers,
        "additional_evidence": [slot.dimension for slot in revision.scores if isinstance(slot, Abstention)],
    })
    return next_request, next_result
