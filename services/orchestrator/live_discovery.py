"""Find supported M7 gaps and queue their surviving proposals for live Validate."""

import asyncio
from urllib.parse import quote
from uuid import uuid4

import httpx2

from contracts.discovery import (
    DebateStep,
    DiscoverInput,
    DiscoveryRecord,
    LiveObjection,
    LiveObjectionReview,
    Proposal,
)
from contracts.scouting import Scope
from contracts.trends import Gap, GapResponse, NicheList, NicheSummary
from contracts.validation import LiveBrief, ValidateInput
from contracts.validation_scoring import EvidenceRequest
from contracts.verdict import EvidenceItem
from services.orchestrator.discovery import ValidationCandidate
from services.orchestrator.live import requests

PROTOTYPES = {
    "setup and configuration": "a guided setup checker with a reusable configuration template",
    "repeated manual work": "a batch runner for one repeatable task, with a preview and undo log",
    "accessibility support": "a keyboard and screen-reader audit for one common workflow",
    "offline operation": "an offline workspace for one core workflow, with a local save and recovery screen",
    "data export and portability": "a CSV export and re-import checker that flags lost fields",
    "collaboration and sharing": "a shared review queue with comments and a clear handoff state",
    "synchronization": "a two-source sync preview that shows conflicts before applying changes",
    "privacy and local control": "a local workspace with an explicit export and delete workflow",
    "discovery and search": "a searchable index with filters and a saved-query view",
    "performance and responsiveness": "a response-time dashboard and a targeted slow-path diagnostic",
}


def draft_proposal(niche: NicheSummary, gap: Gap, body: DiscoverInput) -> tuple[Proposal, LiveBrief] | None:
    topic = gap.topic
    if topic is None or topic not in PROTOTYPES:
        return None
    evidence: list[EvidenceItem] = []
    origins, cards = set(), set()
    for citation in gap.evidence:
        item = citation.evidence
        if (
            not citation.claim_excerpt.strip()
            or citation.claim_excerpt not in item.quote
            or item.independent_source_id in origins
            or item.card_id in cards
        ):
            continue
        evidence.append(item)
        origins.add(item.independent_source_id)
        cards.add(item.card_id)
    if len(evidence) < 2:
        return None
    audience = f"{niche.label[:89].strip()} users"
    title = f"{niche.label} · {topic.capitalize()}"[:150]
    hours = body.profile.hours_per_week * body.profile.weeks_available
    matches = ", ".join(niche.profile_matches)
    fit = f"Profile matches in this niche include {matches}. " if matches else "This niche has indexed evidence. "
    fit += f"The prototype focuses on one workflow within your {hours:g} available hours. Validate estimates the effort."
    return Proposal(
        key=gap.gap_id,
        title=title,
        idea=f"Build {PROTOTYPES[topic]} for {audience}.",
        niche=niche.label,
        fit=fit,
        gap=gap.description,
        evidence=evidence,
        fixture="live",
    ), LiveBrief(audience=audience, feature=topic)


async def debate(
    proposal: Proposal, brief: LiveBrief, gap: Gap, critic: httpx2.AsyncClient,
) -> tuple[list[DebateStep], bool]:
    steps = [
        DebateStep(agent="ideator", idea=proposal.title, message=proposal.idea),
        DebateStep(agent="gap_analyst", idea=proposal.title, message=proposal.gap, evidence=proposal.evidence),
    ]
    counters = gap.counterevidence[:4]
    if not counters:
        steps.append(DebateStep(
            agent="skeptic", idea=proposal.title, message="The gap analysis supplied no counterevidence.",
        ))
        return steps, False
    steps.append(DebateStep(
        agent="skeptic", idea=proposal.title, message="Indexed products report related capabilities.",
        evidence=[item.evidence for item in counters],
    ))
    payload = LiveObjection(audience=brief.audience, feature=brief.feature, candidates=counters)
    reply = await critic.post("/check/live-objection", json=payload.model_dump(mode="json"))
    reply.raise_for_status()
    result = LiveObjectionReview.model_validate_json(reply.content)
    cited = {item.evidence.evidence_id: item.evidence for item in counters}
    if not set(result.supporting_evidence_ids) <= cited.keys():
        raise ValueError("Critic returned evidence outside the objection.")
    dropped = bool(result.supporting_evidence_ids)
    steps.append(DebateStep(
        agent="critic", idea=proposal.title,
        message=f"{result.reason} {'The proposal was removed.' if dropped else 'The proposal is queued for Validate.'}",
        evidence=[cited[item] for item in dict.fromkeys(result.supporting_evidence_ids)],
    ))
    return steps, dropped


async def discover(
    body: DiscoverInput, scope: Scope, trends: httpx2.AsyncClient, critic: httpx2.AsyncClient,
) -> tuple[DiscoveryRecord, list[ValidationCandidate]]:
    terms = {
        field: [value.strip()[:64] for value in values[:12] if value.strip()]
        for field, values in (("skills", body.profile.skills), ("interests", body.profile.interests))
    }
    params = {"scope_id": scope.id, "parent_step": "live-discover"}
    response = await trends.get("/niches", params={**params, **terms, "limit": 40})
    response.raise_for_status()
    listing = NicheList.model_validate_json(response.content)
    if listing.scope != scope or listing.parent_step != "live-discover":
        raise ValueError("Trends returned a different Discover scope.")
    needle = " ".join(body.niche.casefold().split())
    niches = [
        niche for niche in listing.niches if not needle or needle == niche.niche_id
        or needle in " ".join([niche.label, *niche.representative_terms]).casefold()
    ][:6]

    async def gaps(niche: NicheSummary) -> list[Gap]:
        response = await trends.get(
            f"/niches/{quote(niche.niche_id, safe='')}/gaps",
            params={**params, "analysis_id": listing.analysis_id, "limit": 4},
        )
        response.raise_for_status()
        result = GapResponse.model_validate_json(response.content)
        if (
            result.scope != scope or result.parent_step != "live-discover" or result.niche_id != niche.niche_id
            or result.analysis_id != listing.analysis_id or result.index_revision != listing.index_revision
            or result.model_revision != listing.model_revision
            or any(gap.niche_id != niche.niche_id for gap in result.gaps)
        ):
            raise ValueError("Trends analysis changed during Discover.")
        return result.gaps if result.status == "supported" else []

    selected: list[tuple[str, Gap, Proposal, LiveBrief]] = []
    seen: set[tuple[str, str]] = set()
    readings = await asyncio.gather(*(gaps(niche) for niche in niches), return_exceptions=True)
    for niche, group in zip(niches, readings, strict=True):
        if isinstance(group, BaseException):
            raise group
        for gap in group:
            drafted = draft_proposal(niche, gap, body)
            if drafted is None:
                continue
            proposal, brief = drafted
            key = niche.niche_id, brief.feature
            if key not in seen:
                seen.add(key)
                selected.append((niche.niche_id, gap, proposal, brief))

    steps: list[DebateStep] = []
    candidates: list[ValidationCandidate] = []
    chosen = selected[:4]
    reviews = await asyncio.gather(*(
        debate(proposal, brief, gap, critic) for _, gap, proposal, brief in chosen
    ), return_exceptions=True)
    for (niche_id, _, proposal, brief), review in zip(chosen, reviews, strict=True):
        if isinstance(review, BaseException):
            raise review
        trail, dropped = review
        steps.extend(trail)
        if dropped:
            continue
        request, scoring = requests(ValidateInput(
            title=proposal.title, idea=proposal.idea, profile=body.profile, fixture="live", live=brief,
        ), uuid4().hex)
        scoring = scoring.model_copy(update={
            "parent_step": "live-discover",
            "evidence": EvidenceRequest(
                citations=proposal.evidence,
                retrieval_queries=[f"{proposal.niche} {brief.feature}"[:500]],
                niche_id=niche_id,
                index_revision=listing.index_revision,
            ),
        })
        candidates.append(ValidationCandidate(proposal, request, scoring))

    if not niches:
        summary = "No indexed niche matched your search."
    elif not chosen:
        summary = "The reviewed niches have insufficient gap evidence for a proposal."
    elif not candidates:
        summary = "The proposals did not survive the duplicate check."
    else:
        summary = "Proposals with indexed gap evidence passed debate and were queued for live validation."
    return DiscoveryRecord(
        summary=summary, debate=steps, mode="live", index_revision=listing.index_revision,
        analysis_id=listing.analysis_id,
    ), candidates
