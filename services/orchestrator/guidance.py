from pathlib import Path

from contracts.guidance import GuidedBudget
from contracts.verdict import VerdictRequest


def recorded_budget() -> GuidedBudget:
    return GuidedBudget.model_validate_json(
        Path(__file__).with_name("guided_budget.json").read_text(encoding="utf-8")
    )


def recorded_search(base: VerdictRequest, recorded: VerdictRequest) -> VerdictRequest:
    return VerdictRequest.model_validate(
        {
            **recorded.model_dump(),
            "run_id": base.run_id,
            "idea_id": base.idea_id,
            "version": base.version,
            "profile": base.profile,
            "idea_fingerprint": base.idea_fingerprint,
        }
    )
