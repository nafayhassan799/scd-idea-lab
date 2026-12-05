"""Explicit synthetic evidence patterns for each rubric anchor."""

from dataclasses import dataclass

from contracts.verdict import Dimension


@dataclass(frozen=True)
class Case:
    reason: str
    quotes: tuple[str, ...]
    features: dict


def case(dimension: Dimension, value: int, audience: str, feature: str, extra: str, skill: str) -> Case:
    if dimension == Dimension.DEMAND:
        demand_examples = (
            ("Direct reports contradict the proposed need.", (
                f"My group of {audience} completes {feature} reliably, with no weekly delays.",
                f"Another team of {audience} reported that the current {feature} process meets its needs.",
            )),
            ("An old anecdote supports a weak demand rating.", (f"One member of {audience} recalled a problem with {feature} three years ago.",)),
            ("A recent report identifies a problem with unverified recurrence.", (
                f"I work with {audience}. Last month I lost an afternoon correcting {feature}.",
            )),
            ("Two independent reports describe weekly recurring pain.", (
                f"We represent {audience} and have to redo {feature} weekly.",
                f"Our separate group of {audience} reports repeated manual re-entry during {feature}.",
            )),
            ("Four independent recent reports document sustained recurring pain.", (
                f"Our {audience} still manually redo {feature} every Friday.",
                f"A separate office of {audience} reported weekly re-entry in {feature}.",
                f"We logged ten missed {feature} handoffs this term among {audience}.",
                f"Another volunteer group of {audience} reports three months of frequent {feature} failures.",
            )),
            ("Five recent reports across platforms document recurrence and increasing frequency.", (
                f"We support {audience}. Errors in {feature} doubled compared with the previous term.",
                f"Our separate group of {audience} has to redo {feature} every week.",
                f"I interviewed {audience} and recorded recurring handoff delays in {feature}.",
                f"We tracked ten missed handoffs while doing {feature} with {audience} in the past eight weeks.",
                f"Our independent group of {audience} reports weekly delays during {feature}, up from last term.",
            )),
        )
        reason, excerpts = demand_examples[value]
        return Case(reason, excerpts, {
            "support_origins": len(excerpts) if value else 0, "opposing_origins": 0 if value else 2,
            "recent_reports": len(excerpts) if value >= 2 else 0, "support_platforms": int(value > 0) + int(value == 5),
        })
    if dimension == Dimension.COMPETITION:
        reasons = (
            "Four strong direct competitors crowd the same workflow.",
            "Two established direct alternatives cover most of the workflow.",
            "One direct competitor explicitly covers the core workflow.",
            "A documented segment review shows only partial direct coverage.",
            "Independently reviewed alternatives offer weak coverage.",
            "Two dated catalogs and an independent test found one ineffective direct alternative.",
        )
        competition_examples = (
            f"An independent review found four well-supported products selling {feature} to {audience}.",
            f"Two actively maintained tools offer {feature} to {audience}, with supported migration.",
            f"One product covers {feature} for {audience}; adjacent products target other groups.",
            f"A segment review for {audience} confirms broad alternatives only support part of {feature}.",
            f"Two independent surveys found alternatives for {feature} poorly maintained and rarely supporting {audience}.",
            f"Two independent catalogs identified one direct alternative for {audience}. A field trial confirms it cannot deliver {feature}.",
        )
        return Case(reasons[value], (competition_examples[value],), {"direct_competitors_observed": (4, 2, 1, 1, 2, 1)[value]})
    if dimension == Dimension.DIFFERENTIATION:
        support = f"A same-audience tool provides {extra} to {audience}."
        limit = f"A product for {audience} explicitly lacks {extra} during {feature}."
        other = f"A different vendor serving {audience} documents that it does not offer {extra}."
        need = f"Independent interviews with {audience} document why {extra} is needed during {feature}."
        pilot = f"A user pilot with {audience} demonstrates a working {extra} flow unavailable in the two products."
        differentiation_examples = (
            ("A direct comparator has the proposed distinction.", (support,)),
            ("One product offers the feature despite another documented limitation.", (support, limit)),
            ("One explicit limit supports a tentative distinction.", (limit,)),
            ("Two independent products document the same limitation.", (limit, other)),
            ("Comparator limits and a direct user report support meaningful differentiation.", (limit, other, need)),
            ("Comparator limits, user evidence and a verified pilot support a distinctive solution.", (limit, other, need, pilot)),
        )
        reason, quotations = differentiation_examples[value]
        return Case(reason, quotations, {"documented_comparisons": min(2, len(quotations)), "direct_user_evidence": value >= 4})
    if dimension == Dimension.FEASIBILITY:
        reasons = (
            "Required paid compute exceeds the laptop profile.", "The estimate exceeds the budget.",
            "The work barely fits and a deployment dependency remains untested.", "The estimate fits with limited margin.",
            "The profile has a meaningful time margin.", "Verified analogues and available time support ample margin.",
        )
        deployment = (
            "requires a paid GPU for the core job" if value == 0
            else "runs on a laptop; the reference scope took about 40 hours"
        )
        notes = " The target hardware has not been tested." if value == 2 else ""
        return Case(reasons[value], (
            f"A comparable {feature} implementation for {audience} uses {skill} and {deployment}.{notes}",
        ), {"estimated_hours": 40, "available_hours": (30, 20, 41, 45, 60, 85)[value], "compute_ok": value != 0})
    if dimension == Dimension.LEARNING:
        reasons = (
            "The documented tasks repeat existing skills with little portfolio value.",
            "The technical example offers basic practice with little alignment.",
            "One practiced skill aligns with a declared interest.",
            "A new target skill and reviewable exercise align with the profile.",
            "Two aligned interests and a new skill support an achievable demo.",
            "The verified scope has aligned new skills and a credible hosted portfolio artifact.",
        )
        learning_examples = (
            f"The {feature} example applies a {skill} template already used in the student's previous work.",
            f"A {feature} sample offers a short introduction to {skill}.",
            f"The {feature} analogue has a basic {skill} exercise for {extra}.",
            f"A verified {feature} workflow requires {skill} and includes a reviewable {extra} exercise.",
            f"The analogue combines {skill} and {extra} and produces a working demo for {audience}.",
            f"The complete {skill} walkthrough combines testing {feature} and a hosted {extra} portfolio showcase.",
        )
        return Case(reasons[value], (learning_examples[value],), {"aligned_goals": (0, 0, 1, 1, 2, 2)[value], "new_skill": value >= 3})
    reasons = (
        "An express dependency restriction conflicts with declared commercial use.",
        "The named dependency has a severe privacy constraint.",
        "The proposed delivery path retains material dependency risk.",
        "The documented dependency concern is ordinary and manageable.",
        "Verified mitigations support a low-risk assessment in the stated scope.",
        "The reviewed narrow scope documents no material concern.",
    )
    risk_examples = (
        f"The required Scenario toolkit license prohibits commercial use of its {feature} SDK.",
        f"Scenario toolkit sends personal data from {feature} and provides no supported restriction or deletion path.",
        f"Scenario toolkit limits availability and sends sensitive {feature} records to an upstream service.",
        f"Scenario toolkit needs an API key and documents local credential isolation for {feature}.",
        f"Scenario toolkit documents offline {feature}, local deletion and permissive use.",
        f"A dependency audit verified local-only {feature}, no personal data, and permissive use for bundled parts.",
    )
    return Case(reasons[value], (risk_examples[value],), {
        "sensitive_data": value in (1, 2), "commercial_use": value == 0, "documented_blockers": int(value == 0),
    })
