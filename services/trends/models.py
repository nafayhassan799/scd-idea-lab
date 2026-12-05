"""Persisted analysis and validated policy settings for M7."""

from datetime import date
from typing import Annotated, Self

from pydantic import AwareDatetime, Field, model_validator

from contracts.scouting import Versioned
from contracts.trends import (
    AnalyticsManifest,
    Assignment,
    CoverageRevision,
    GapCitation,
    GapKind,
    Revision,
    SourceMembership,
)
from contracts.verdict import Contract

TAXONOMY_VERSION = "idea-lab-niches-v1"
ANALYSIS_VERSION = "seeded-niches-and-observed-activity-v2"


class Settings(Contract):
    anchor_minimum: Annotated[int, Field(ge=2, le=20)] = 3
    similarity_floor: Annotated[float, Field(ge=0.15, le=0.90)] = 0.33
    semantic_only_floor: Annotated[float, Field(ge=0.25, le=0.95)] = 0.50
    ambiguity_margin: Annotated[float, Field(ge=0.01, le=0.15)] = 0.04
    window_months: Annotated[int, Field(ge=1, le=6)] = 3
    minimum_window_cards: Annotated[int, Field(ge=2, le=100)] = 8
    growth_ratio: Annotated[float, Field(gt=1, le=5)] = 1.35
    minimum_growth: Annotated[int, Field(ge=1, le=100)] = 3
    saturation_cards: Annotated[int, Field(ge=4, le=250)] = 24
    gap_minimum_origins: Annotated[int, Field(ge=2, le=10)] = 2

    @model_validator(mode="after")
    def coherent_thresholds(self) -> Self:
        if self.semantic_only_floor < self.similarity_floor:
            raise ValueError("Semantic-only evidence needs at least the general similarity floor.")
        if self.saturation_cards < self.minimum_window_cards:
            raise ValueError("Saturation requires at least the minimum sample size.")
        return self


class Membership(Contract):
    niche_id: str | None = None
    status: Assignment
    similarity: float
    secondary_niches: list[str] = Field(default_factory=list)
    matched_terms: list[str] = Field(default_factory=list)


class Card(Contract):
    card_id: str
    name: str
    tags: list[str]
    records: list[SourceMembership]
    membership: Membership


class Niche(Contract):
    niche_id: str
    label: str
    description: str
    representative_terms: list[str]
    card_ids: list[str]


class Signals(Contract):
    niche_id: str
    kind: GapKind
    topic: str
    supports: list[GapCitation]
    counters: list[GapCitation]


class Snapshot(Versioned):
    index_revision: Revision
    model_revision: str
    coverage_revision: CoverageRevision | None = None
    analysis_id: str
    analysis_version: str
    taxonomy_version: str
    as_of: date
    analyzed_at: AwareDatetime
    settings: Settings
    manifest: AnalyticsManifest
    cards: list[Card]
    niches: list[Niche]
    signals: list[Signals]
    elapsed_ms: int
