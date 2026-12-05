"""Demand and pain from independently observed reports for the proposed audience."""

import re
from datetime import date

from contracts.knowledge import SearchHit
from contracts.validation_scoring import ValidationRequest
from contracts.verdict import Dimension
from services.validation_scorers.features import (
    ids,
    mentions,
    recent,
    scoped_passages,
    unique_origins,
)
from services.validation_scorers.model import Assessment, Plan

PAIN = re.compile(
    r"\b(?:(?:i|we|our users) (?:often |still )?(?:struggle\w*|spend hours|keep having to|"
    r"have to manually|had to manually|could not|couldn't|need a way)|"
    r"users (?:reported|report) (?:difficulty|frustration))\b", re.IGNORECASE,
)
COUNTER = re.compile(
    r"\b(?:no longer (?:need|struggle)|not a problem|works well for us|no difficulty|no demand)\b",
    re.IGNORECASE,
)


def assess(request: ValidationRequest, evidence: list[SearchHit], as_of: date) -> Assessment:
    supporting = []
    opposing = []
    for hit in evidence:
        relevant = [
            line for line in scoped_passages(hit, request.idea)
            if any(mentions(line, feature) for feature in request.idea.core_features)
        ]
        # GitHub creation metadata is not a timestamp for a user's complaint.
        if hit.evidence.source == "hackernews" and any(PAIN.search(line) for line in relevant):
            supporting.append(hit)
        if hit.evidence.source == "hackernews" and any(COUNTER.search(line) for line in relevant):
            opposing.append(hit)
    support = unique_origins(supporting)
    counter = unique_origins(opposing)
    fresh = sum(recent(hit, as_of) for hit in support)
    features = {
        "support_origins": len(support), "opposing_origins": len(counter),
        "support_platforms": len({hit.evidence.source for hit in support}), "recent_reports": fresh,
    }
    linked = ids([*support, *counter])
    if not support and not counter:
        return Assessment((Plan(
            Dimension.DEMAND, "The verified material has no audience-specific direct pain or counter-report.",
            features=features,
        ),))
    if len(counter) >= len(support):
        return Assessment((Plan(
            Dimension.DEMAND, "Direct reports dispute the need at least as often as they support it.",
            linked, features, 0 if not support else 1, 0.55,
        ),))
    count = len(support)
    score = min(5, count + 1) if fresh >= 2 else min(3, count)
    score = max(1, score - len(counter))
    return Assessment((Plan(
        Dimension.DEMAND, "Direct reports describe a relevant task or unmet need. Opposing reports reduce the score.",
        linked, features, min(score, 4) if features["support_platforms"] < 2 else score,
        min(0.80, 0.40 + 0.08 * count + 0.04 * fresh),
    ),))
