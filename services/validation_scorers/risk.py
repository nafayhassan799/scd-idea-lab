"""Dependency, delivery and data risk with a narrow blocker rule."""

import re
from datetime import date

from pydantic import JsonValue

from contracts.knowledge import SearchHit
from contracts.validation_scoring import ValidationRequest
from contracts.verdict import Dimension, RiskBlocker
from services.validation_scorers.features import (
    ids,
    passages,
    reported_terms,
    terms,
    unique_origins,
)
from services.validation_scorers.model import Assessment, Plan

DOCUMENTED_CONCERN = re.compile(
    r"\b(?:external api|requires (?:an? )?(?:api key|network|internet)|stores personal data|"
    r"telemetry|experimental|unsupported|rate limit\w*|third[ -]party|unmaintained|deprecated|"
    r"non[ -]commercial use only|commercial use is prohibited)\b", re.IGNORECASE,
)
COMMERCIAL_LIMIT = re.compile(
    r"\b(?:licen[cs]ed for non[ -]commercial use only|commercial use is prohibited under (?:this|the) licen[cs]e)\b",
    re.IGNORECASE,
)


def assess(request: ValidationRequest, evidence: list[SearchHit], _: date) -> Assessment:
    idea = request.idea
    findings = []
    blockers = []
    for dependency in idea.dependencies:
        relevant = [hit for hit in evidence if terms(hit.name) == terms(dependency)]
        for hit in unique_origins(relevant):
            lines = passages(hit.evidence.quote)
            if any(DOCUMENTED_CONCERN.search(line) for line in lines):
                findings.append(hit)
            if idea.commercial_use and hit.evidence.source in {"github", "npm"} and any(
                COMMERCIAL_LIMIT.search(line) for line in lines
            ):
                blockers.append(RiskBlocker(
                    reason=f"The indexed {dependency} dependency documentation explicitly restricts commercial use.",
                    evidence_ids=[hit.evidence.evidence_id],
                ))
                break
    verified = ids(findings)
    features: dict[str, JsonValue] = {
        "declared_sensitive_data": idea.sensitive_data, "declared_hosted_or_public": idea.delivery != "local",
        "declared_dependencies": reported_terms(idea.dependencies), "documented_dependency_concerns": len(verified),
        "documented_blockers": len(blockers), "commercial_use": idea.commercial_use,
    }
    if blockers:
        linked = tuple(dict.fromkeys([*verified, *(item for gate in blockers for item in gate.evidence_ids)]))
        result = Plan(
            Dimension.RISK, "An explicit dependency-use restriction conflicts with the proposed commercial use.",
            linked, features, 0, 0.65,
        )
    elif verified:
        score = max(1, 4 - min(2, len(verified)) - int(idea.sensitive_data))
        result = Plan(
            Dimension.RISK, "A required dependency documents operational, technical or privacy concerns.",
            verified, features, score, 0.60,
        )
    else:
        result = Plan(
            Dimension.RISK, "The indexed evidence does not establish material dependency risks or support a safety rating.",
            features=features,
        )
    return Assessment((result,), blockers=blockers)
