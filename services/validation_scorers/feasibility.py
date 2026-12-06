"""Feasibility and learning from documented technical analogues and the saved profile."""

from datetime import date

from pydantic import JsonValue

from contracts.knowledge import SearchHit
from contracts.validation_scoring import ValidationRequest
from contracts.verdict import Dimension, EffortEstimate
from services.validation_scorers.features import (
    mentions,
    passages,
    reported_terms,
    terms,
)
from services.validation_scorers.model import Assessment, Plan

COMPUTE = {"laptop": 0, "free_gpu": 1, "paid": 2}
BANDS = {"small": 10, "moderate": 25, "large": 50}
DELIVERY = {"local": 0, "hosted": 10, "public": 20}


def assess(request: ValidationRequest, evidence: list[SearchHit], _: date) -> Assessment:
    idea, profile = request.idea, request.profile
    capabilities = [*idea.core_features, *idea.required_skills, *idea.dependencies]
    matched = {}
    for hit in evidence:
        text = " ".join(passages(hit.evidence.quote))
        matches = {value for value in capabilities if mentions(text, value)}
        if matches:
            matched[hit.evidence.evidence_id] = matches
    verified = set().union(*matched.values())
    feature_matches = verified.intersection(idea.core_features)
    skill_matches = verified.intersection(idea.required_skills)
    missing = [skill for skill in idea.required_skills if terms(skill) not in {terms(s) for s in profile.skills}]
    available = profile.hours_per_week * profile.weeks_available
    compute_ok = COMPUTE[profile.compute] >= COMPUTE[idea.compute]
    features: dict[str, JsonValue] = {
        "available_hours": available, "team_size": profile.team_size, "compute_matches": compute_ok,
        "documented_features": reported_terms(feature_matches), "documented_skills": reported_terms(skill_matches),
        "skills_to_learn": reported_terms(missing), "delivery": idea.delivery, "complexity": idea.complexity,
        "unverified_dependencies": reported_terms(set(idea.dependencies) - verified),
    }
    references = tuple(matched)
    effort = None
    if feature_matches and len(feature_matches) == len(idea.core_features) and idea.complexity:
        estimate = BANDS[idea.complexity] + 5 * len(idea.core_features) + 5 * len(missing) + DELIVERY[idea.delivery]
        estimate += 5 * len(idea.dependencies)
        effort = EffortEstimate(hours=estimate, evidence_ids=list(references))
        features["estimated_hours"] = estimate
        ratio = available / estimate
        score = 0 if not compute_ok else (1 if ratio < 1 else 3 if ratio < 1.25 else 4 if ratio < 1.75 else 5)
        if not compute_ok:
            reason = "The declared compute requirement exceeds the saved profile. Analogues document the planned scope."
        else:
            reason = "A coarse scope estimate uses documented analogues and declared skills, complexity and delivery."
        feasibility = Plan(Dimension.FEASIBILITY, reason, references, features, score, 0.56)
    else:
        feasibility = Plan(
            Dimension.FEASIBILITY, "Documented analogues and declared complexity do not cover the whole implementation scope.",
            references, features,
        )

    interests = {terms(item) for item in profile.interests}
    goals = {terms(item) for item in idea.learning_targets}
    new_skills = {terms(item) for item in missing}
    overlap = interests & (goals | new_skills | {terms(item) for item in idea.core_features})
    learning_features: dict[str, JsonValue] = {
        "goal": profile.goal.value, "interests_matched": reported_terms(overlap),
        "new_target_skills": reported_terms(goals & new_skills),
        "documented_practice": reported_terms(skill_matches | feature_matches),
    }
    if references and (skill_matches or feature_matches) and (goals or idea.required_skills):
        score = 1 + min(2, len(overlap)) + bool(goals & new_skills)
        score += int(bool(overlap) and profile.goal.value == "portfolio" and idea.delivery != "local")
        learning = Plan(
            Dimension.LEARNING, "Documented practice areas are compared with profile interests, skill gaps and goal.",
            references, learning_features, score, 0.58,
        )
    else:
        learning = Plan(Dimension.LEARNING, "No sufficiently grounded learning objective was supplied.",
                        references, learning_features)
    return Assessment((feasibility, learning), effort=effort)
