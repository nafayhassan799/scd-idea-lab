from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from contracts.verdict import (
    Decision,
    Dimension,
    DimensionResult,
    GateName,
    GateResult,
    ScoredDimension,
    Sensitivity,
    SensitivityFlip,
    VerdictRequest,
    VerdictResponse,
    WhatIfOption,
)
from services.verdict.rules import VerdictRules

ENGINE_VERSION = "m11@1"
CORE_DIMENSIONS = tuple(dimension for dimension in Dimension if dimension != Dimension.LEARNING)
GATES: tuple[GateName, ...] = ("evidence", "feasibility", "risk", "duplicate")
Weights = dict[Dimension, Fraction]


@dataclass(frozen=True)
class Outcome:
    verdict: Decision
    reason: str
    gates: list[GateResult]
    score: Fraction | None = None
    confidence: Fraction | None = None
    weakest: Dimension | None = None


def number(value: float) -> Fraction:
    return Fraction(str(value))


def adjusted_results(request: VerdictRequest) -> dict[Dimension, DimensionResult]:
    objection_counts = Counter(objection.dimension for objection in request.accepted_objections)
    by_dimension = {result.dimension: result for result in request.scores}
    for dimension in Dimension:
        result = by_dimension[dimension]
        count = objection_counts[dimension]
        if isinstance(result, ScoredDimension) and count:
            by_dimension[dimension] = result.model_copy(update={
                "score": float(max(Fraction(0), number(result.score) - Fraction(min(count, 2), 2))),
                "confidence": float(max(Fraction(0), number(result.confidence) - Fraction(count, 10))),
            })
    return by_dimension


def evidence_counts(request: VerdictRequest) -> tuple[int, int]:
    return (
        len({item.independent_source_id for item in request.evidence}),
        len({item.source.casefold() for item in request.evidence}),
    )


def hard_gates(
    request: VerdictRequest,
    scores: dict[Dimension, ScoredDimension],
    counts: tuple[int, int],
) -> list[GateResult]:
    gates: list[GateResult] = []

    def add(status: Literal["pass", "fail", "unknown"], reason: str) -> None:
        gates.append(GateResult(gate=GATES[len(gates)], status=status, reason=reason))

    sources, platforms = counts
    if sources < 3 or platforms < 2:
        add("fail", f"Found {sources} independent sources across {platforms} platforms. "
                    "At least 3 sources and 2 platforms are required.")
        return gates
    add("pass", f"Found {sources} independent sources across {platforms} platforms.")

    effort = request.estimated_effort
    if effort is None:
        add("unknown", "An evidence-backed build effort estimate is missing.")
        return gates
    available = number(request.profile.hours_per_week) * request.profile.weeks_available
    estimated = number(effort.hours)
    if estimated > available:
        gap = float(estimated - available)
        add("fail", f"Build effort exceeds the available time by {gap:g} hours.")
        return gates
    add("pass", f"Estimated {effort.hours:g} hours within the available {float(available):g} hours.")

    if request.risk_blockers:
        add("fail", "Legal or safety blocker: " + ", ".join(
            blocker.reason for blocker in request.risk_blockers
        ))
        return gates
    add("pass", "No legal or safety blocker was reported.")

    if request.same_user_duplicates:
        differentiation = scores.get(Dimension.DIFFERENTIATION)
        if differentiation is None:
            add("unknown", "Differentiation must be scored to assess the same-user duplicate.")
            return gates
        if differentiation.score < 3:
            names = ", ".join(product.name for product in request.same_user_duplicates)
            add("fail", f"Same-user duplicate with differentiation below 3: {names}.")
            return gates
    add("pass", "No same-user duplicate below the differentiation threshold.")
    return gates


def classify(
    request: VerdictRequest,
    scores: dict[Dimension, ScoredDimension],
    weights: Weights,
    rules: VerdictRules,
    counts: tuple[int, int],
) -> Outcome:
    gates = hard_gates(request, scores, counts)
    if (gate := gates[-1]).status != "pass":
        verdict = (
            Decision.INSUFFICIENT
            if gate.gate == "evidence" or gate.status == "unknown"
            else Decision.NO_GO
        )
        for name in GATES[len(gates):]:
            gates.append(GateResult(
                gate=name, status="not_checked", reason="An earlier gate ended evaluation."
            ))
        return Outcome(verdict, gate.reason, gates)

    missing = [dimension.value for dimension in Dimension if dimension not in scores]
    if missing:
        return Outcome(
            Decision.INSUFFICIENT, "Missing evidence-backed scores for " + ", ".join(missing) + ".",
            gates,
        )

    mean_confidence = sum((number(scores[d].confidence) for d in Dimension), Fraction(0)) / 6
    confidence = Fraction(7, 10) * mean_confidence + Fraction(3, 10) * min(
        Fraction(1), Fraction(counts[0], 5)
    )
    score = sum((weights[d] * number(scores[d].score) for d in Dimension), Fraction(0)) / 5
    weakest = min(Dimension, key=lambda dimension: scores[dimension].score)
    below_floor = [d for d in CORE_DIMENSIONS if number(scores[d].score) < number(rules.floor)]
    if confidence < number(rules.confidence_minimum):
        return Outcome(
            Decision.INSUFFICIENT, "Overall confidence is below the required minimum.",
            gates, score, confidence, weakest,
        )
    if score < number(rules.t_no):
        verdict, reason = Decision.NO_GO, "Weighted score is below the NO-GO threshold."
    elif below_floor:
        weakest = min(below_floor, key=lambda dimension: scores[dimension].score)
        verdict, reason = Decision.PIVOT, "A core dimension is below the minimum score."
    elif score < number(rules.t_go):
        verdict, reason = Decision.PIVOT, "Weighted score is below the GO threshold."
    else:
        verdict, reason = Decision.GO, "All gates and decision thresholds pass."
    return Outcome(verdict, reason, gates, score, confidence, weakest)


def vary_weight(weights: Weights, dimension: Dimension, change: Fraction) -> Weights:
    original = weights[dimension]
    adjusted = original * (1 + change)
    scale = (100 - adjusted) / (100 - original)
    return {
        other: adjusted if other == dimension else weight * scale
        for other, weight in weights.items()
    }


def change_score(
    scores: dict[Dimension, ScoredDimension], dimension: Dimension, value: Fraction
) -> dict[Dimension, ScoredDimension]:
    return {**scores, dimension: scores[dimension].model_copy(update={"score": float(value)})}


def sensitivity_check(
    request: VerdictRequest,
    scores: dict[Dimension, ScoredDimension],
    weights: Weights,
    rules: VerdictRules,
    counts: tuple[int, int],
    baseline: Decision,
) -> Sensitivity:
    flips: list[SensitivityFlip] = []
    runs = 0

    def check(
        label: str, alternative_scores: dict[Dimension, ScoredDimension], alternative_weights: Weights
    ) -> None:
        nonlocal runs
        outcome = classify(request, alternative_scores, alternative_weights, rules, counts)
        runs += 1
        if outcome.verdict != baseline:
            flips.append(SensitivityFlip(
                change=label, verdict=outcome.verdict,
                score=float(outcome.score) if outcome.score is not None else None,
            ))

    for dimension in Dimension:
        for sign in (-1, 1):
            delta = sign * number(rules.weight_change)
            check(
                f"{dimension.value} weight {float(delta):+.0%}", scores,
                vary_weight(weights, dimension, delta),
            )
    least_confident = min(Dimension, key=lambda dimension: scores[dimension].confidence)
    for sign in (-1, 1):
        change = sign * number(rules.score_change)
        original = number(scores[least_confident].score)
        value = min(Fraction(5), max(Fraction(0), original + change))
        check(
            f"{least_confident.value} score {float(value - original):+g}",
            change_score(scores, least_confident, value), weights,
        )
    return Sensitivity(runs=runs, flips=flips)


def what_if_options(
    request: VerdictRequest,
    scores: dict[Dimension, ScoredDimension],
    weights: Weights,
    rules: VerdictRules,
    counts: tuple[int, int],
    baseline: Outcome,
    sensitivity: Sensitivity,
) -> list[WhatIfOption]:
    if baseline.verdict == Decision.INSUFFICIENT:
        return []
    require_stability = baseline.verdict == Decision.GO
    if require_stability and not sensitivity.flips:
        return []

    def succeeds(dimension: Dimension, hundredths: int) -> bool:
        candidate = change_score(scores, dimension, Fraction(hundredths, 100))
        if classify(request, candidate, weights, rules, counts).verdict != Decision.GO:
            return False
        return not require_stability or not sensitivity_check(
            request, candidate, weights, rules, counts, Decision.GO
        ).flips

    options: list[WhatIfOption] = []
    for dimension, result in scores.items():
        original = number(result.score)
        lower, upper = int(original * 100) + 1, 500
        if lower > upper or not succeeds(dimension, upper):
            continue
        while lower < upper:
            probe = (lower + upper) // 2
            if succeeds(dimension, probe):
                upper = probe
            else:
                lower = probe + 1

        target = Fraction(lower, 100)
        projected = classify(request, change_score(scores, dimension, target), weights, rules, counts)
        if projected.score is None:
            continue
        label = dimension.value.replace("_", " ")
        desired = "stable GO" if require_stability else "GO"
        options.append(WhatIfOption(
            dimension=dimension, current_score=result.score, target_score=float(target),
            increase=float(target - original), projected_score=float(projected.score),
            change=f"Improve {label} from {result.score:g} to {float(target):g} to reach {desired}.",
        ))
    return sorted(options, key=lambda option: (option.increase, option.dimension))


def evaluate(request: VerdictRequest, rules: VerdictRules) -> VerdictResponse:
    results = adjusted_results(request)
    scores = {d: result for d, result in results.items() if isinstance(result, ScoredDimension)}
    configured_weights = rules.weights[request.profile.goal]
    weights = {dimension: number(configured_weights[dimension]) for dimension in Dimension}
    counts = evidence_counts(request)
    outcome = classify(request, scores, weights, rules, counts)
    sensitivity = Sensitivity(runs=0, flips=[])
    stability: Literal["STABLE", "BORDERLINE"] | None = None
    if outcome.score is not None and outcome.verdict != Decision.INSUFFICIENT:
        sensitivity = sensitivity_check(request, scores, weights, rules, counts, outcome.verdict)
        stability = "BORDERLINE" if sensitivity.flips else "STABLE"
    return VerdictResponse(
        run_id=request.run_id, idea_id=request.idea_id, version=request.version,
        profile_version=request.profile.version, engine_version=ENGINE_VERSION,
        rules_version=rules.version, verdict=outcome.verdict, reason=outcome.reason,
        gates=outcome.gates, scores=[results[dimension] for dimension in Dimension],
        evidence=request.evidence, score=float(outcome.score) if outcome.score is not None else None,
        confidence=float(outcome.confidence) if outcome.confidence is not None else None,
        weights=configured_weights, t_go=rules.t_go, t_no=rules.t_no, floor=rules.floor,
        weakest_dimension=outcome.weakest, stability=stability, sensitivity=sensitivity,
        what_would_make_go=what_if_options(request, scores, weights, rules, counts, outcome, sensitivity),
    )
