from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from contracts.challenge import CheckClaim, ClaimReview, LiveClaimReview
from contracts.verdict import Contract, Dimension, NonEmpty, ScoredDimension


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


def review_live_claim(body: LiveClaimReview) -> ClaimReview:
    score = body.claim.score
    checked = sorted(item.evidence_id for item in body.claim.evidence)
    reproduced = body.reproduced
    fields = {"dimension": score.dimension, "reviewer_version": "live-rubric-audit@1", "checked_evidence_ids": checked}
    if reproduced is None or (
        reproduced.dimension != score.dimension or reproduced.rubric_version != score.rubric_version
    ) or set(checked) != set(score.evidence_ids):
        return ClaimReview.model_validate({
            **fields, "outcome": "unreviewed",
            "reason": "The original rubric claim could not be checked on the same indexed evidence.",
        })
    if isinstance(reproduced, ScoredDimension) and reproduced.score == score.score and (
        reproduced.reason == score.reason and set(reproduced.evidence_ids) == set(checked)
    ):
        return ClaimReview.model_validate({
            **fields, "outcome": "supported", "supporting_evidence_ids": checked,
            "reason": "The deterministic rubric reproduced the score and its citations on the original evidence.",
        })
    return ClaimReview.model_validate({
        **fields, "outcome": "unsupported",
        "reason": "The same deterministic rubric and evidence did not reproduce this score and claim.",
    })
