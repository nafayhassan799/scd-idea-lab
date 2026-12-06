"""Versioned M6 and M6i data and search responses."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from contracts.scouting import Correlated, Source, Versioned
from contracts.verdict import Contract, EvidenceItem

SearchMode = Literal["keyword", "vector", "hybrid"]


class IdeaCard(Versioned):
    id: str
    name: str
    summary: str
    problem: str | None = None
    customer: str | None = None
    niche_tags: list[str]
    stage: Literal["unknown"] = "unknown"
    funding_usd: int | None = None
    source: Source
    url: HttpUrl
    published_at: AwareDatetime | None
    fetched_at: AwareDatetime
    text: str


class SearchFilters(Contract):
    published_from: AwareDatetime | None = None
    published_until: AwareDatetime | None = None
    sources: Annotated[list[Source], Field(max_length=3)] = Field(default_factory=list)
    niches: Annotated[list[Annotated[str, Field(min_length=1, max_length=64)]], Field(max_length=8)] = Field(
        default_factory=list,
    )

    @model_validator(mode="after")
    def valid_interval(self) -> Self:
        if self.published_from and self.published_until and self.published_from >= self.published_until:
            raise ValueError("End of the published interval must follow its start.")
        return self


class SearchRequest(Correlated):
    query: Annotated[str, Field(min_length=2, max_length=500)]
    filters: SearchFilters = Field(default_factory=SearchFilters)
    limit: Annotated[int, Field(strict=True, ge=1, le=30)] = 10
    mode: SearchMode = "hybrid"


class SearchHit(Contract):
    evidence: EvidenceItem
    chunk_id: str
    record_id: str
    name: str
    niche_tags: list[str]
    published_at: AwareDatetime | None
    fetched_at: AwareDatetime
    score: float


class SearchResponse(Correlated):
    index_revision: str
    model_revision: str
    retrieval_version: str
    mode: SearchMode
    hits: list[SearchHit]
    retrieved_at: AwareDatetime
    latency_ms: int
    cache_hit: bool


class SourceHealth(Contract):
    status: Literal["fresh", "stale", "unavailable"]
    collected_at: AwareDatetime | None
    reason: str | None = None
