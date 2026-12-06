from dataclasses import dataclass
from uuid import uuid4

import httpx2

from contracts.discovery import (
    DebateStep,
    DiscoverInput,
    DiscoveryRecord,
    ObjectionReview,
    Proposal,
    ProposalPlan,
)
from contracts.validation_scoring import ValidationRequest
from contracts.verdict import Abstention, Dimension, VerdictRequest


@dataclass(frozen=True)
class ValidationCandidate:
    proposal: Proposal
    request: VerdictRequest
    scoring: ValidationRequest | None = None


def prepare_candidate(
    proposal: Proposal,
    draft: DiscoverInput,
    fixtures: dict[str, VerdictRequest],
) -> ValidationCandidate:
    template = fixtures[proposal.fixture]
    payload = template.model_dump()
    if proposal.fixture == "thin-evidence":
        payload["evidence"] = proposal.evidence
        payload["scores"] = [
            Abstention(
                status="abstained",
                dimension=dimension,
                rubric_version="fixture@1",
                reason="There is no recorded score for this candidate.",
            )
            for dimension in Dimension
        ]
    run_id = uuid4().hex
    request = VerdictRequest.model_validate(
        {
            **payload,
            "run_id": run_id,
            "idea_id": f"idea-{run_id}",
            "profile": draft.profile,
        }
    )
    return ValidationCandidate(proposal, request)


async def discover(
    draft: DiscoverInput,
    ideation: httpx2.AsyncClient,
    critic: httpx2.AsyncClient,
    fixtures: dict[str, VerdictRequest],
) -> tuple[DiscoveryRecord, list[ValidationCandidate]]:
    response = await ideation.post("/propose", json=draft.model_dump(mode="json", include={"niche", "profile"}))
    response.raise_for_status()
    plan = ProposalPlan.model_validate_json(response.content)
    steps = []
    candidates = []
    for proposal in plan.proposals:
        steps.append(
            DebateStep(agent="ideator", idea=proposal.title, message=proposal.idea)
        )
        steps.append(
            DebateStep(
                agent="gap_analyst",
                idea=proposal.title,
                message=proposal.gap,
                evidence=proposal.evidence,
            )
        )
        objection = proposal.objection
        if objection is None:
            steps.append(
                DebateStep(
                    agent="skeptic",
                    idea=proposal.title,
                    message="Found no duplicate objection in the recorded evidence.",
                )
            )
        else:
            steps.append(
                DebateStep(
                    agent="skeptic",
                    idea=proposal.title,
                    message=f"{objection.product} may already meet the same need.",
                    evidence=[objection.evidence],
                )
            )
            review = await critic.post(
                "/check/objection", json=objection.model_dump(mode="json")
            )
            review.raise_for_status()
            checked = ObjectionReview.model_validate_json(review.content)
            steps.append(
                DebateStep(
                    agent="critic",
                    idea=proposal.title,
                    message=f"{checked.reason} "
                    + (
                        "The proposal was removed."
                        if checked.supported
                        else "The proposal can proceed to validation."
                    ),
                    evidence=[objection.evidence],
                )
            )
            if checked.supported:
                continue
        candidates.append(prepare_candidate(proposal, draft, fixtures))

    summary = plan.summary
    if plan.proposals and not candidates:
        summary = "The recorded proposals did not survive evidence review."
    return DiscoveryRecord(summary=summary, debate=steps), candidates
