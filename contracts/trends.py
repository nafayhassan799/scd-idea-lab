"""Versioned internal contracts shared by knowledge, trends and Discover."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    Field,
    FiniteFloat,
    HttpUrl,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from contracts.scouting import Correlated, ScopeId, Source, StepId, Versioned
from contracts.verdict import Contract, EvidenceItem

Revision = Annotated[str, Field(pattern=r"^[a-f0-9-]{36}:[0-9]{1,20}$")]
CoverageRevision = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
RecordCursor = Annotated[str, Field(min_length=1, max_length=260)]
Health = Literal["fresh", "stale", "unavailable", "unknown"]
Classification = Literal["rising", "flat", "saturated", "insufficient_evidence"]
GapKind = Literal["reported_pain", "candidate_feature_gap"]
GAP_DESCRIPTIONS: dict[GapKind, str] = {
    "reported_pain": "Multiple source statements report difficulty with ",
    "candidate_feature_gap": "Multiple source statements describe missing or desired support for ",
}
Assignment = Literal["assigned", "overlap", "ambiguous", "outlier"]
PublicationEvent = Literal["hn_submission", "repository_creation", "unavailable"]
UpdateEvent = Literal["repository_push", "npm_version_update", "unavailable"]


class AnalyticsQuery(Contract):
    revision: Revision | None = None
    after: RecordCursor | None = None
    limit: Annotated[int, Field(ge=1, le=80)] = 60

    @model_validator(mode="after")
    def require_revision_for_cursor(self) -> Self:
        if self.after and self.revision is None:
            raise ValueError("A continuation requires the first page's index revision.")
        return self


class KnowledgeRevision(Versioned):
    index_revision: Revision
    model_revision: str


class AnalyticsState(KnowledgeRevision):
    coverage_revision: CoverageRevision


class SourceCoverage(Contract):
    source: Source
    records: int
    status: Health
    last_success: AwareDatetime | None
    last_fetched: AwareDatetime | None
    first_publication: AwareDatetime | None
    last_publication: AwareDatetime | None
    first_update: AwareDatetime | None
    last_update: AwareDatetime | None


class AnalyticsManifest(Contract):
    cards: int
    records: int
    coverage: list[SourceCoverage]


class DiscussionObservation(Contract):
    record_id: RecordCursor
    evidence: EvidenceItem
    published_at: AwareDatetime
    updated_at: AwareDatetime | None = None


class SourceMembership(Contract):
    card_id: str
    record_id: RecordCursor
    source: Source
    name: Annotated[str, Field(min_length=1, max_length=300)]
    summary: Annotated[str, Field(max_length=280)]
    tags: Annotated[list[str], Field(max_length=32)]
    url: HttpUrl
    independent_source_id: str
    published_at: AwareDatetime | None
    updated_at: AwareDatetime | None
    fetched_at: AwareDatetime
    evidence: Annotated[list[EvidenceItem], Field(max_length=128)]
    discussions: Annotated[list[DiscussionObservation], Field(max_length=128)] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def serialize_compatible(self, handler: SerializerFunctionWrapHandler) -> dict:
        result = handler(self)
        if not self.discussions:
            result.pop("discussions", None)
        return result

    @model_validator(mode="after")
    def validate_citations(self) -> Self:
        if any(
            (citation.card_id, citation.source, citation.url, citation.independent_source_id)
            != (self.card_id, self.source, self.url, self.independent_source_id)
            for citation in self.evidence
        ):
            raise ValueError("The citation provenance does not match its source membership.")
        if any(
            item.evidence.card_id != self.card_id
            or not item.record_id.startswith(f"{item.evidence.source}:")
            or item.evidence.source not in {"github", "hackernews"}
            for item in self.discussions
        ):
            raise ValueError("Discussion citations must belong to this canonical family.")
        identities = [item.evidence.evidence_id for item in self.discussions]
        if len(identities) != len(set(identities)):
            raise ValueError("Discussion evidence IDs must be unique within the family.")
        return self


class AnalyticsRecord(SourceMembership):
    embedding: Annotated[list[FiniteFloat], Field(min_length=384, max_length=384)] | None


class AnalyticsPage(AnalyticsState):
    manifest: AnalyticsManifest | None = None
    next_cursor: RecordCursor | None = None
    records: Annotated[list[AnalyticsRecord], Field(max_length=80)]


class RefreshRequest(Correlated):
    as_of: date | None = None


class TrendsQuery(Contract):
    scope_id: ScopeId | None = None
    scope_kind: Literal["run", "job"] = "run"
    parent_step: StepId | None = None
    analysis_id: Annotated[str, Field(pattern=r"^analysis_[a-f0-9]{32}$")] | None = None
    sources: Annotated[list[Source], Field(max_length=3)] = Field(default_factory=list)
    from_month: date | None = None
    until_month: date | None = None

    @model_validator(mode="after")
    def validate_months(self) -> Self:
        dates = (self.from_month, self.until_month)
        if any(value is not None and value.day != 1 for value in dates):
            raise ValueError("The start and exclusive end must be the first day of a UTC month.")
        if self.from_month and self.until_month and self.from_month >= self.until_month:
            raise ValueError("The exclusive end must follow the start.")
        return self


ProfileTerm = Annotated[str, Field(min_length=1, max_length=64)]


class NicheListQuery(TrendsQuery):
    offset: Annotated[int, Field(ge=0, le=500)] = 0
    limit: Annotated[int, Field(ge=1, le=40)] = 20
    skills: Annotated[list[ProfileTerm], Field(max_length=12)] = Field(default_factory=list)
    interests: Annotated[list[ProfileTerm], Field(max_length=12)] = Field(default_factory=list)


class GapQuery(TrendsQuery):
    offset: Annotated[int, Field(ge=0, le=500)] = 0
    limit: Annotated[int, Field(ge=1, le=40)] = 20


class AnalysisContext(Correlated):
    analysis_id: str
    index_revision: Revision
    model_revision: str
    analysis_version: str
    taxonomy_version: str
    as_of: date
    analyzed_at: AwareDatetime


class NicheSummary(Contract):
    niche_id: str
    label: str
    description: str
    cards: int
    source_records: int
    overlap_cards: int
    representative_terms: list[str]
    profile_matches: list[str] = Field(default_factory=list)


class NicheList(AnalysisContext):
    niches: list[NicheSummary]
    next_offset: int | None


class Representative(Contract):
    card_id: str
    name: str
    similarity: float
    assignment: Assignment
    secondary_niches: list[str]
    citation: EvidenceItem | None


class NicheDetail(AnalysisContext):
    niche: NicheSummary
    examples: list[Representative]


class MonthlySource(Contract):
    source: Source
    cards: int
    source_records: int
    publications: int
    updates: int
    publication_event: PublicationEvent
    update_event: UpdateEvent
    publication_in_observed_span: bool
    update_in_observed_span: bool


class MonthlyActivity(Contract):
    month: date
    incomplete: bool
    cards: int
    source_records: int
    publication_cards: int
    update_cards: int
    sources: list[MonthlySource]


class Comparison(Contract):
    classification: Classification
    reason: str
    comparable_sources: list[Source]
    previous_from: date
    recent_from: date
    recent_until: date
    previous_cards: int
    recent_cards: int
    ratio: float | None
    recent_active_months: int


class TrendResponse(AnalysisContext):
    niche_id: str
    months: list[MonthlyActivity]
    comparison: Comparison
    coverage: list[SourceCoverage]
    unknown_publication_records: int
    unknown_update_records: int
    undated_cards: int
    limitations: list[str]


class GapCitation(Contract):
    record_id: str
    reported_at: AwareDatetime | None
    claim_excerpt: str
    evidence: EvidenceItem


class Gap(Contract):
    gap_id: str
    niche_id: str
    kind: GapKind
    description: str
    independent_sources: int
    cards: int
    sources: list[Source]
    strength: Literal["limited", "moderate"]
    first_reported: AwareDatetime | None
    last_reported: AwareDatetime | None
    undated_supports: int
    evidence: list[GapCitation]
    counterevidence: list[GapCitation]
    limitations: list[str]

    @property
    def topic(self) -> str | None:
        prefix = GAP_DESCRIPTIONS[self.kind]
        if self.description.startswith(prefix) and self.description.endswith("."):
            return self.description.removeprefix(prefix)[:-1]
        return None


class GapResponse(AnalysisContext):
    niche_id: str
    status: Literal["supported", "insufficient_evidence"]
    from_month: date | None
    until_month: date | None
    gaps: list[Gap]
    next_offset: int | None
    reason: str


class AnalysisReport(AnalysisContext):
    cards: int
    source_records: int
    assigned: int
    unassigned: int
    ambiguous: int
    overlap: int
    niches: dict[str, int]
    classifications: dict[Classification, int]
    supported_pains: int
    candidate_gaps: int
    elapsed_ms: int
