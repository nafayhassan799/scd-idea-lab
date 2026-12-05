"""Clarification and budget data for a paused validation run."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from contracts.verdict import Contract, NonEmpty

Audience = Literal["student-clubs", "other"]
Approval = Literal["approve", "decline"]
Count = Annotated[int, Field(ge=0)]


class Usage(Contract):
    pages: Count
    tokens: Count
    steps: Count
    cost_cents: Count


class GuidedBudget(Contract):
    version: NonEmpty
    limit: Usage
    search: Usage

    def exceeded_fields(self) -> list[str]:
        limit = self.limit.model_dump()
        return [
            key
            for key, amount in self.search.model_dump().items()
            if amount > limit[key]
        ]

    @model_validator(mode="after")
    def approval_needed(self) -> "GuidedBudget":
        if not self.exceeded_fields():
            raise ValueError(
                "The proposed search must cross a configured budget limit."
            )
        return self


class Guidance(Contract):
    mode: Literal["recorded", "live"] = "recorded"
    budget: GuidedBudget
    audience: Audience | None = None
    approval: Approval | None = None


class ClarificationAnswer(Contract):
    audience: Audience


class BudgetDecision(Contract):
    decision: Approval
