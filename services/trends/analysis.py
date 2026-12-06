"""Build an analysis snapshot and project it into M7 responses."""

import hashlib
import json
import time
from collections import Counter
from datetime import UTC, date, datetime
from typing import Any

from contracts.scouting import Scope
from contracts.trends import (
    AnalysisContext,
    AnalysisReport,
    AnalyticsManifest,
    AnalyticsRecord,
    AnalyticsState,
    Classification,
    GapQuery,
    GapResponse,
    NicheDetail,
    NicheList,
    NicheListQuery,
    NicheSummary,
    Representative,
    TrendResponse,
    TrendsQuery,
)
from services.trends.activity import (
    LIMITATIONS,
    compare,
    events,
    filter_cards,
    monthly,
    publication,
    scoped_records,
)
from services.trends.clustering import cluster, tokens
from services.trends.gaps import build_groups, results
from services.trends.models import (
    ANALYSIS_VERSION,
    TAXONOMY_VERSION,
    Niche,
    Settings,
    Snapshot,
)


def build(
    state: AnalyticsState, manifest: AnalyticsManifest, records: list[AnalyticsRecord],
    as_of: date, settings: Settings, started: float,
) -> Snapshot:
    cards, niches, vectors = cluster(records, settings)
    signals = build_groups(cards, vectors)
    snapshot = Snapshot(
        index_revision=state.index_revision, model_revision=state.model_revision, analysis_id="",
        coverage_revision=state.coverage_revision,
        analysis_version=ANALYSIS_VERSION, taxonomy_version=TAXONOMY_VERSION, analyzed_at=datetime.now(UTC),
        as_of=as_of, settings=settings, manifest=manifest, cards=cards, niches=niches,
        signals=signals, elapsed_ms=round((time.monotonic() - started) * 1000),
    )
    content = snapshot.model_dump(mode="json", exclude={"analyzed_at", "elapsed_ms", "analysis_id"})
    digest = hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    snapshot.analysis_id = f"analysis_{digest.hexdigest()[:32]}"
    return snapshot


class View:
    def __init__(self, snapshot: Snapshot, scope: Scope, parent_step: str | None):
        self.snapshot = snapshot
        self.cards = {item.card_id: item for item in snapshot.cards}
        self.niches = {item.niche_id: item for item in snapshot.niches}
        self.context: dict[str, Any] = AnalysisContext(
            scope=scope, parent_step=parent_step, analysis_id=snapshot.analysis_id,
            index_revision=snapshot.index_revision, model_revision=snapshot.model_revision,
            analysis_version=snapshot.analysis_version, taxonomy_version=snapshot.taxonomy_version,
            as_of=snapshot.as_of, analyzed_at=snapshot.analyzed_at,
        ).model_dump()

    def summary(self, niche: Niche, query: TrendsQuery) -> NicheSummary:
        filtered = filter_cards([self.cards[key] for key in niche.card_ids], query, self.snapshot.as_of)
        return NicheSummary(
            niche_id=niche.niche_id, label=niche.label, description=niche.description,
            cards=len(filtered), source_records=sum(len(records) for _, records in filtered),
            overlap_cards=sum(card.membership.status == "overlap" for card, _ in filtered),
            representative_terms=niche.representative_terms,
        )

    def list(self, query: NicheListQuery) -> NicheList:
        summaries = []
        for niche in self.snapshot.niches:
            item = self.summary(niche, query)
            if item.cards == 0:
                continue
            vocabulary = set(tokens(" ".join([item.label, *item.representative_terms])))
            item.profile_matches = sorted({
                phrase.casefold() for phrase in [*query.skills, *query.interests]
                if tokens(phrase) and set(tokens(phrase)) <= vocabulary
            })
            summaries.append(item)
        summaries.sort(key=lambda item: (-len(item.profile_matches), -item.cards, item.niche_id))
        end = query.offset + query.limit
        return NicheList(
            **self.context, niches=summaries[query.offset:end], next_offset=end if end < len(summaries) else None,
        )

    def detail(self, niche_id: str, query: TrendsQuery) -> NicheDetail:
        niche = self.niches[niche_id]
        filtered = filter_cards([self.cards[key] for key in niche.card_ids], query, self.snapshot.as_of)
        return NicheDetail(**self.context, niche=self.summary(niche, query), examples=[
            Representative(
                card_id=card.card_id, name=card.name, similarity=card.membership.similarity,
                assignment=card.membership.status, secondary_niches=card.membership.secondary_niches,
                citation=next((item for record in records for item in record.evidence), None),
            ) for card, records in filtered[:5]
        ])

    def trend(self, niche_id: str, query: TrendsQuery) -> TrendResponse:
        niche = self.niches[niche_id]
        records = scoped_records([self.cards[key] for key in niche.card_ids], query)
        coverage = [item for item in self.snapshot.manifest.coverage if not query.sources or item.source in query.sources]
        dated_cards = {record.card_id for record in records if events(record, self.snapshot.as_of)}
        return TrendResponse(
            **self.context, niche_id=niche_id,
            months=monthly(records, coverage, query, self.snapshot.as_of),
            comparison=compare(records, coverage, query, self.snapshot.settings, self.snapshot.as_of),
            coverage=coverage, unknown_publication_records=sum(publication(record) is None for record in records),
            unknown_update_records=sum(record.updated_at is None for record in records),
            undated_cards=len({record.card_id for record in records} - dated_cards),
            limitations=LIMITATIONS,
        )

    def gaps(self, niche_id: str, query: GapQuery) -> GapResponse:
        if niche_id not in self.niches:
            raise KeyError(niche_id)
        found = results(
            [item for item in self.snapshot.signals if item.niche_id == niche_id],
            query, self.snapshot.as_of, self.snapshot.settings,
        )
        end = query.offset + query.limit
        return GapResponse(
            **self.context, niche_id=niche_id, status="supported" if found else "insufficient_evidence",
            from_month=query.from_month, until_month=query.until_month, gaps=found[query.offset:end],
            next_offset=end if end < len(found) else None,
            reason="Independent source statements support the displayed groups." if found else (
                "Under these filters, the indexed material lacks repeated explicit pain or feature-limit statements "
                "from independent origins on distinct products."
            ),
        )

    def report(self) -> AnalysisReport:
        status: Counter[Classification] = Counter({key: 0 for key in (
            "rising", "flat", "saturated", "insufficient_evidence",
        )})
        for niche_id in self.niches:
            status[self.trend(niche_id, TrendsQuery()).comparison.classification] += 1
        found = results(self.snapshot.signals, TrendsQuery(), self.snapshot.as_of, self.snapshot.settings)
        assigned = sum(card.membership.niche_id is not None for card in self.snapshot.cards)
        return AnalysisReport(
            **self.context, cards=len(self.cards), source_records=self.snapshot.manifest.records,
            assigned=assigned, unassigned=len(self.cards) - assigned,
            ambiguous=sum(card.membership.status == "ambiguous" for card in self.snapshot.cards),
            overlap=sum(card.membership.status == "overlap" for card in self.snapshot.cards),
            niches={item.niche_id: len(item.card_ids) for item in self.snapshot.niches},
            classifications=dict(status), supported_pains=sum(item.kind == "reported_pain" for item in found),
            candidate_gaps=sum(item.kind == "candidate_feature_gap" for item in found),
            elapsed_ms=self.snapshot.elapsed_ms,
        )
