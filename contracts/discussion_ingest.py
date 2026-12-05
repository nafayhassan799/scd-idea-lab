"""Bounded M3-to-M6 discussion ingestion request and result."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from contracts.discussion import DiscussionEvidence
from contracts.discussion_approval import DiscussionPlan
from contracts.verdict import Contract


class DiscussionIngest(Contract):
    plan: DiscussionPlan
    approval_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    evidence: Annotated[list[DiscussionEvidence], Field(min_length=1, max_length=5)]

    @model_validator(mode="after")
    def matching_scope(self) -> Self:
        if self.approval_hash != self.plan.fingerprint():
            raise ValueError("The discussion approval does not match the submitted scope.")
        return self


class DiscussionIngestResult(Contract):
    index_revision: str
    changed: Annotated[int, Field(ge=0, le=5)]
