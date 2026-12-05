"""Score-coverage gate for preliminary validation checkpoint selection."""

from typing import Any


def check(summary: dict) -> dict[str, bool]:
    n = summary["examples"]
    scored, abstained = summary["reference_scored"], summary["reference_abstained"]
    return {
        "minimum_observations": scored >= 6 and abstained >= 6,
        "numeric_coverage": scored > 0 and summary["matched_score_pairs"] / scored >= 0.50,
        "within_one": scored > 0 and summary["within_one_count_on_all_reference_scored"] / scored >= 0.35,
        "contract_validity": n > 0 and summary["schema_and_citation_valid"] / n >= 0.85,
        "correct_abstentions": abstained > 0 and summary["correct_abstentions"] / abstained >= 0.80,
        "invalid_citations": summary["invalid_citation_outputs"] == 0,
    }


def rank(summary: dict) -> tuple[Any, ...]:
    checks = check(summary)
    mae = summary["mae_on_matched_score_pairs"]
    return (
        all(checks.values()), summary["within_one_count_on_all_reference_scored"],
        summary["correct_abstentions"], summary["matched_score_pairs"],
        summary["schema_and_citation_valid"], -mae if mae is not None else float("-inf"),
    )
