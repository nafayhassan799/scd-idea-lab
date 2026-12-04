from pathlib import Path

from fastapi import FastAPI
from pydantic import TypeAdapter

from contracts.discovery import DiscoverInput, Proposal, ProposalPlan, RecordedCandidate

catalog = TypeAdapter(list[RecordedCandidate]).validate_json(
    Path(__file__).with_name("catalog.json").read_text(encoding="utf-8")
)
app = FastAPI(title="Idea Generator Ideation")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "mode": "recorded"}


@app.post("/propose")
def propose(draft: DiscoverInput) -> ProposalPlan:
    niche = draft.niche.casefold()
    profile = draft.profile
    available = profile.hours_per_week * profile.weeks_available
    skills = {skill.casefold() for skill in profile.skills}
    interests = {interest.casefold() for interest in profile.interests}
    eligible = [
        candidate
        for candidate in catalog
        if not niche
        or any(
            niche in label.casefold() for label in [candidate.niche, *candidate.tags]
        )
    ]
    if not eligible:
        return ProposalPlan(proposals=[], summary="No recorded ideas match this niche.")

    ordered = []
    for candidate in eligible:
        if candidate.effort > available:
            continue
        matched = [skill for skill in candidate.skills if skill.casefold() in skills]
        interest_match = len(interests & {tag.casefold() for tag in candidate.tags})
        fit = (
            f"Your profile lists {', '.join(matched)}. {candidate.fit}"
            if matched
            else f"{candidate.fit} Your profile does not list those skills yet."
        )
        proposal = Proposal.model_validate(
            {
                **candidate.model_dump(exclude={"tags", "skills", "effort"}),
                "fit": f"{fit} Your profile allows {available:g} hours.",
            }
        )
        ordered.append((len(matched), interest_match, proposal))
    ordered.sort(key=lambda entry: (-entry[0], -entry[1], entry[2].key))
    if not ordered:
        return ProposalPlan(
            proposals=[],
            summary="The recorded matches exceed the hours in your profile.",
        )
    return ProposalPlan(
        proposals=[proposal for _, _, proposal in ordered[:4]],
        summary="Proposals were matched to your recorded niche, skills, interests, and build hours.",
    )
