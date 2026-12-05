"""Separately typed public problem evidence; never a product or an IdeaCard."""

from typing import Literal, Self

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from contracts.verdict import Contract


class DiscussionEvidence(Contract):
    schema_version: Literal["1"] = "1"
    kind: Literal["github_issue", "hackernews_comment"]
    source: Literal["github", "hackernews"]
    native_id: str = Field(min_length=1, max_length=160)
    record_id: str = Field(min_length=1, max_length=200)
    url: HttpUrl
    topic: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1, max_length=300)
    quote: str = Field(min_length=1, max_length=4000)
    reviewed_origin: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    independent_source_id: str = Field(pattern=r"^discussion_[a-f0-9]{64}$")
    published_at: AwareDatetime
    updated_at: AwareDatetime | None = None
    fetched_at: AwareDatetime

    @model_validator(mode="after")
    def consistent_source(self) -> Self:
        if (self.kind, self.source) not in {
            ("github_issue", "github"), ("hackernews_comment", "hackernews"),
        }:
            raise ValueError("Discussion kind and source disagree.")
        if (self.published_at > self.fetched_at or
                (self.updated_at is not None and not self.published_at <= self.updated_at <= self.fetched_at)):
            raise ValueError("Discussion timestamps are inconsistent.")
        return self
