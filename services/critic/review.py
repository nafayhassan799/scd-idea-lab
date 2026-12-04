from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from contracts.challenge import CheckClaim, ClaimReview
from contracts.verdict import Contract, Dimension, NonEmpty


class RecordedRule(Contract):
    dimension: Dimension
    claim: NonEmpty
    passages: Annotated[list[NonEmpty], Field(min_length=1)]
    supported: NonEmpty
    unsupported: NonEmpty
    check_effort: bool = False


class Rules(Contract):
    version: NonEmpty
    rubric_version: NonEmpty
    model: NonEmpty
    rules: list[RecordedRule]

    @model_validator(mode="after")
    def unique_claims(self) -> "Rules":
        if len({(rule.dimension, rule.claim) for rule in self.rules}) != len(
            self.rules
        ):
            raise ValueError("A claim can have only one recorded review rule.")
        return self


def load_rules() -> Rules:
    return Rules.model_validate_json(
        Path(__file__).with_name("rules.json").read_text(encoding="utf-8")
    )


def review_claim(body: CheckClaim, rules: Rules) -> ClaimReview:
    score = body.score
    cited = {
        item.evidence_id: item.quote.casefold()
        for item in body.evidence
        if item.evidence_id in score.evidence_ids
    }
    fields = {
        "dimension": score.dimension,
        "reviewer_version": rules.version,
        "checked_evidence_ids": sorted(cited),
    }
    rule = next(
        (
            item
            for item in rules.rules
            if (item.dimension, item.claim) == (score.dimension, score.reason)
        ),
        None,
    )
    if (
        rule is None
        or score.rubric_version != rules.rubric_version
        or score.model != rules.model
    ):
        return ClaimReview.model_validate(
            {
                **fields,
                "outcome": "unreviewed",
                "reason": "There is no recorded review rule for this claim.",
            }
        )
    matches = [
        {
            evidence_id
            for evidence_id, quote in cited.items()
            if passage.casefold() in quote
        }
        for passage in rule.passages
    ]
    effort_fits = True
    if rule.check_effort:
        estimate = body.estimated_hours
        capacity = body.available_hours
        claimed_time = None if estimate is None else f"took {estimate:g} hours"
        effort_fits = (
            estimate is not None
            and capacity is not None
            and estimate <= capacity
            and claimed_time is not None
            and any(claimed_time in quote for quote in cited.values())
        )
    if not all(matches) or not effort_fits or set(score.evidence_ids) - cited.keys():
        return ClaimReview.model_validate(
            {**fields, "outcome": "unsupported", "reason": rule.unsupported}
        )
    return ClaimReview.model_validate(
        {
            **fields,
            "outcome": "supported",
            "reason": rule.supported,
            "supporting_evidence_ids": sorted(set().union(*matches)),
        }
    )
