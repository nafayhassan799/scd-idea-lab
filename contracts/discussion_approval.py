"""Bounded, immutable scope for a future M3 discussion approval checkpoint."""

import hashlib
import json
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from contracts.scouting import NativeItemId, Scope
from contracts.verdict import Contract

Topic = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")]
ProductId = Annotated[str, Field(min_length=1, max_length=200)]


class IssueTarget(Contract):
    operation: Literal["github_issue"]
    repository: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,39}/[a-z0-9_.-]{1,100}$")]
    number: Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]

    @model_validator(mode="after")
    def safe_repository(self) -> Self:
        if self.repository.split("/", 1)[1] in {".", ".."}:
            raise ValueError("Invalid repository.")
        return self


class CommentTarget(Contract):
    operation: Literal["hn_comment"]
    item_id: NativeItemId


Target = Annotated[IssueTarget | CommentTarget, Field(discriminator="operation")]


class DiscussionSpec(Contract):
    topic: Topic
    card_id: ProductId
    product_source_id: ProductId
    targets: Annotated[list[Target], Field(min_length=1, max_length=5)]

    @model_validator(mode="after")
    def unique_targets(self) -> Self:
        identities = [item.model_dump_json() for item in self.targets]
        if len(identities) != len(set(identities)):
            raise ValueError("A target may only appear once in the approval scope.")
        return self


class DiscussionPlan(DiscussionSpec):
    scope: Scope

    def fingerprint(self) -> str:
        """Bind the exact displayed destinations, topic, family and run scope."""
        document = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(document.encode("utf-8")).hexdigest()


def require_matching_approval(plan: DiscussionPlan, decision: str | None, approved_hash: str | None) -> None:
    """Check values read from M3's owner-scoped persisted approval, not caller assertions."""
    if decision != "approve" or approved_hash != plan.fingerprint():
        raise ValueError("The exact discussion scope has not been approved.")
