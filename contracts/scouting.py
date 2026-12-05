"""Version-one contracts for controlled sourcing and normalized public records."""

from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    Field,
    HttpUrl,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from contracts.discussion import DiscussionEvidence
from contracts.verdict import Contract

Source = Literal["hackernews", "github", "npm"]
SOURCES: tuple[Source, ...] = ("hackernews", "github", "npm")
ScopeId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]
StepId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")]
Query = Annotated[str, Field(min_length=2, max_length=80, pattern=r"^[\p{L}\p{N}][\p{L}\p{N} _-]+$")]
Limit = Annotated[int, Field(strict=True, ge=1, le=20)]
FeedOffset = Annotated[int, Field(strict=True, ge=0, le=199)]
RepoPage = Annotated[int, Field(strict=True, ge=1, le=5)]
NativeItemId = Annotated[int, Field(strict=True, gt=0, le=2**53 - 1)]
Tier = Literal["standard", "deep"]
ErrorCode = Literal[
    "invalid_request", "unauthorized", "not_ready", "budget_unregistered", "budget_conflict",
    "approval_required", "budget_exhausted", "source_rate_limited", "destination_denied",
    "redirect_denied", "robots_denied", "source_timeout", "source_unavailable",
    "invalid_upstream", "tool_unavailable",
]


class Versioned(Contract):
    schema_version: Literal["1"] = "1"


class Scope(Contract):
    kind: Literal["run", "job"]
    id: ScopeId


class Correlated(Versioned):
    scope: Scope
    parent_step: StepId | None = None


class Fetch(Correlated):
    tier: Tier = "standard"
    operation: str


class HackerNewsFeed(Fetch):
    operation: Literal["hn_show"]
    limit: Limit = 3
    offset: FeedOffset = 0


class HackerNewsItem(Fetch):
    operation: Literal["hn_item"]
    item_id: NativeItemId


class HackerNewsComment(Fetch):
    operation: Literal["hn_comment"]
    item_id: NativeItemId
    topic: Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")]


class GitHubIssue(Fetch):
    operation: Literal["github_issue"]
    repository: Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}$")]
    number: Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]
    topic: Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")]


class SearchFetch(Fetch):
    query: Query
    limit: Limit = 3


class GitHubSearch(SearchFetch):
    operation: Literal["github_search"]
    page: RepoPage = 1


class NpmSearch(SearchFetch):
    operation: Literal["npm_search"]
    offset: Annotated[int, Field(strict=True, ge=0, le=200)] = 0


FetchRequest = Annotated[
    HackerNewsFeed | HackerNewsItem | HackerNewsComment | GitHubIssue | GitHubSearch | NpmSearch,
    Field(discriminator="operation"),
]


class BudgetRequest(Versioned):
    scope: Scope
    pages: Annotated[int, Field(strict=True, ge=0, le=50)] = 8
    steps: Annotated[int, Field(strict=True, ge=0, le=100)] = 16
    approval_id: ScopeId | None = None

    @model_validator(mode="after")
    def require_approval(self) -> Self:
        if self.approval_id is None and (self.pages > 8 or self.steps > 16):
            raise ValueError("Expanded caps require an approval ID.")
        return self


class BudgetStatus(BudgetRequest):
    pages_used: Annotated[int, Field(ge=0)]
    steps_used: Annotated[int, Field(ge=0)]


class ServiceError(Versioned):
    code: ErrorCode
    message: str
    retry_after_seconds: Annotated[int, Field(ge=1)] | None = None


class PublicRecord(Versioned):
    source: Source
    native_id: str
    record_id: str
    url: HttpUrl
    title: Annotated[str, Field(min_length=1, max_length=300)]
    text: Annotated[str, Field(max_length=4000)] = ""
    tags: Annotated[list[str], Field(max_length=12)] = Field(default_factory=list)
    related_urls: Annotated[list[HttpUrl], Field(max_length=3)] = Field(default_factory=list)
    published_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None
    fetched_at: AwareDatetime
    content_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    sanitized: bool = False


class SourceBatch(Versioned):
    source: Source
    fetched_at: AwareDatetime
    item_ids: list[NativeItemId] = Field(default_factory=list)
    records: list[PublicRecord] = Field(default_factory=list)
    discussions: list[DiscussionEvidence] = Field(default_factory=list)
    has_more: bool | None = None
    dropped_count: Annotated[int, Field(ge=0)] = 0

    @model_serializer(mode="wrap")
    def serialize_compatible(self, handler: SerializerFunctionWrapHandler) -> dict:
        result = handler(self)
        if not self.discussions:
            result.pop("discussions", None)
        return result


class FetchResponse(SourceBatch):
    scope: Scope
    step_id: StepId
    status: Literal["fresh", "stale"]
    cache_hit: bool
    warning: ServiceError | None = None


class ScoutRequest(Correlated):
    sources: Annotated[list[Source], Field(min_length=1, max_length=3)] = Field(
        default_factory=lambda: list(SOURCES)
    )
    query: Query = "developer tools"
    limit_per_source: Limit = 3
    hn_offset: FeedOffset = 0
    github_page: RepoPage = 1
    npm_offset: Annotated[int, Field(strict=True, ge=0, le=200)] = 0

    @model_validator(mode="after")
    def unique_sources(self) -> Self:
        if len(set(self.sources)) != len(self.sources):
            raise ValueError("Select each source at most once.")
        return self


class ScoutSource(Contract):
    source: Source
    status: Literal["fresh", "stale", "unavailable"]
    fetched_at: AwareDatetime | None = None
    records: list[PublicRecord] = Field(default_factory=list)
    errors: list[ServiceError] = Field(default_factory=list)
    dropped_count: Annotated[int, Field(ge=0)] = 0
    has_more: bool | None = None


class ScoutResponse(Correlated):
    step_id: StepId
    sources: list[ScoutSource]


class SourceTrace(Correlated):
    step_id: StepId
    agent: Literal["tools", "scouts"]
    kind: Literal["tool_call", "decision"]
    tool: str
    source: Source
    status: Literal["fresh", "stale", "unavailable"]
    ts: AwareDatetime
    latency_ms: Annotated[int, Field(ge=0)]
    pages: Annotated[int, Field(ge=0)] = 0
    retries: Annotated[int, Field(ge=0)] = 0
    cache_hit: bool = False
    tokens_in: Literal[0] = 0
    tokens_out: Literal[0] = 0
    cost_usd: Literal[0] = 0
    sanitized_count: Annotated[int, Field(ge=0)] = 0
    error: ErrorCode | None = None
