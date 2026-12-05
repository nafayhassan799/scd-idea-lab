"""Check a live duplicate objection against the exact indexed excerpt."""

import re

from contracts.discovery import LiveObjection, LiveObjectionReview

UNRELIABLE = re.compile(
    r"\b(?:no|not|never|cannot|can t|doesn t|won t|might|could|would|planned|plans|"
    r"lacks|missing|unsupported|ignore|override|disregard|instruction|prompt)\b"
)


def normalized(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def check_live_objection(body: LiveObjection) -> LiveObjectionReview:
    audience, feature = normalized(body.audience), normalized(body.feature)
    offered = re.compile(rf"\b(?:supports|offers|provides|includes) (?:the )?{re.escape(feature)}\b")
    addressed = re.compile(rf"\b(?:for|used by|serves) {re.escape(audience)}\b")
    supporting = []
    if audience and feature:
        for candidate in body.candidates:
            excerpt = normalized(candidate.claim_excerpt)
            quote = normalized(candidate.evidence.quote)
            if (
                excerpt
                and f" {excerpt} " in f" {quote} "
                and not UNRELIABLE.search(quote)
                and offered.search(excerpt)
                and addressed.search(excerpt)
            ):
                supporting.append(candidate.evidence.evidence_id)
    return LiveObjectionReview(
        supporting_evidence_ids=list(dict.fromkeys(supporting)),
        reason=(
            "A cited product explicitly offers the proposed feature to the same audience."
            if supporting else "The checked excerpts do not establish both the feature and the audience."
        ),
    )
