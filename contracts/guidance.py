"""Clarification and budget data for a paused validation run."""

from typing import Annotated, Literal

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from contracts.discussion_approval import DiscussionPlan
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
    discussion_plan: DiscussionPlan | None = None
    discussion_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None

    @model_serializer(mode="wrap")
    def serialize_compatible(self, handler: SerializerFunctionWrapHandler) -> dict:
        result = handler(self)
        if self.discussion_plan is None:
            result.pop("discussion_plan", None)
            result.pop("discussion_hash", None)
        return result


class ClarificationAnswer(Contract):
    audience: Audience


class BudgetDecision(Contract):
    decision: Approval
    scope_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None

    @model_serializer(mode="wrap")
    def serialize_compatible(self, handler: SerializerFunctionWrapHandler) -> dict:
        result = handler(self)
        if self.scope_hash is None:
            result.pop("scope_hash", None)
        return result
