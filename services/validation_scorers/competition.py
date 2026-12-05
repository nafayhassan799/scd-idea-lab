"""Documented competition and feature gaps for the same proposed audience."""

import re
from datetime import date

from contracts.knowledge import SearchHit
from contracts.validation_scoring import ValidationRequest
from contracts.verdict import Dimension, DuplicateProduct
from services.validation_scorers.features import (
    ids,
    mentions,
    scoped_passages,
    terms,
    unique_origins,
)
from services.validation_scorers.model import Assessment, Plan

LIMIT = ("does not support", "doesn't support", "lacks support for", "no support for", "cannot provide")
OFFER = ("supports", "provides", "offers", "includes", "built in")
NEGATIVE = re.compile(r"\b(?:no|not|never|cannot|doesn|lacks|missing|unsupported)\b")


def claims(line: str, action: str, feature: str) -> bool:
    return mentions(line, f"{action} {feature}") or mentions(line, f"{action} the {feature}")


def offers(line: str, feature: str) -> bool:
    return not NEGATIVE.search(terms(line)) and any(claims(line, action, feature) for action in OFFER)


def assess(request: ValidationRequest, evidence: list[SearchHit], _: date) -> Assessment:
    idea = request.idea
    by_card: dict[str, list[tuple[SearchHit, set[str], list[str]]]] = {}
    for hit in evidence:
        passages = scoped_passages(hit, idea)
        if not any(
            any(mentions(line, f"{signal} {idea.audience}") for signal in ("for", "used by", "serves"))
            and not NEGATIVE.search(terms(line)) for line in passages
        ):
            continue
        offered = {key for key in idea.core_features if any(offers(line, key) for line in passages)}
        if offered:
            by_card.setdefault(hit.evidence.card_id, []).append((hit, offered, passages))
    competition = []
    duplicates = []
    missing: list[SearchHit] = []
    counter: list[SearchHit] = []
    for candidates in by_card.values():
        first = candidates[0][0]
        known = set().union(*(entry[1] for entry in candidates))
        competition.append(first)
        if known == set(idea.core_features):
            duplicates.append(DuplicateProduct(name=first.name, evidence_ids=list(ids(item[0] for item in candidates))))
        for hit, _offered, lines in candidates:
            for feature in idea.differentiators:
                if any(claims(line, action, feature) for line in lines for action in LIMIT):
                    missing.append(hit)
                if any(offers(line, feature) for line in lines):
                    counter.append(hit)
    count = len(competition)
    comp_features = {"documented_direct_products": count, "confirmed_same_audience_feature_matches": len(duplicates)}
    comp = Plan(
        Dimension.COMPETITION,
        "Comparable products explicitly offer one or more proposed features to the same audience."
        if count else "M6 did not establish audience and feature overlap. Search coverage alone cannot establish room to enter.",
        ids(competition), comp_features, max(0, 3 - count - bool(duplicates)) if count else None,
        min(0.72, 0.5 + 0.04 * count) if count else None,
    )
    negative = unique_origins(missing)
    positive = unique_origins(counter)
    diff_features = {"explicit_limit_origins": len(negative), "feature_available_origins": len(positive)}
    if positive:
        diff = Plan(
            Dimension.DIFFERENTIATION, "A comparable product explicitly offers a proposed differentiator.",
            ids([*positive, *negative]), diff_features, 1 if negative else 0, 0.65,
        )
    elif len(negative) >= 2 and len({item.evidence.card_id for item in negative}) >= 2:
        diff = Plan(
            Dimension.DIFFERENTIATION, "Two or more independent products explicitly document the feature limit.",
            ids(negative), diff_features, 3, 0.62,
        )
    else:
        diff = Plan(
            Dimension.DIFFERENTIATION, "There is no repeated explicit support for a proposed competitive distinction.",
            ids(negative), diff_features,
        )
    return Assessment((comp, diff), duplicates=duplicates)
