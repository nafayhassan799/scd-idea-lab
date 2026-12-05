"""Conservative clustering of directly expressed pains and feature limitations."""

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Literal

from contracts.scouting import SOURCES
from contracts.trends import Gap, GapCitation, GapKind, TrendsQuery
from services.trends.activity import utc_date
from services.trends.clustering import Vector
from services.trends.models import Card, Settings, Signals

TOPICS: dict[str, tuple[str, ...]] = {
    "setup and configuration": (r"set[ -]?up", r"configur\w*", r"install\w*", r"onboarding"),
    "repeated manual work": (r"manual(?:ly)?", r"repetitive", r"copy[ -]past\w*", r"spreadsheet\w*"),
    "accessibility support": (r"screen reader\w*", r"keyboard navigation", r"low contrast", r"accessible"),
    "offline operation": (r"offline", r"without (?:an? |the )?internet", r"no internet", r"local[ -]first"),
    "data export and portability": (r"export\w*", r"import\w*", r"csv", r"data portability"),
    "collaboration and sharing": (r"collaborat\w*", r"sharing", r"team access", r"multiplayer"),
    "synchronization": (r"synchroniz\w*", r"sync(?:ing|ed)?", r"webhook\w*"),
    "privacy and local control": (r"self[ -]host\w*", r"privacy", r"tracking", r"local storage"),
    "discovery and search": (r"search\w*", r"find(?:ing)?", r"filter\w*", r"discover\w*"),
    "performance and responsiveness": (r"latency", r"slow", r"lag\w*", r"time[ -]out\w*"),
}
TOPIC_PATTERNS = {key: re.compile(r"\b(?:" + "|".join(words) + r")\b", re.IGNORECASE)
                  for key, words in TOPICS.items()}
PAIN = re.compile(
    r"\b(?:i|we|our (?:users|team)) (?:have |had |often |still |was |were )?"
    r"(?:struggl\w*|frustrat\w*|tired of|fed up with|spend (?:hours|too much time)|"
    r"spent (?:hours|too much time)|keep having to|had to manually|couldn't|could not)\b"
    r"|\busers (?:report(?:ed)?) (?:difficulty|frustration|that they (?:cannot|can't|struggle))\b",
    re.IGNORECASE,
)
FEATURE = re.compile(
    r"\b(?:there (?:is|was) no way to|i wish (?:it|this|there)|we wish (?:it|this|there)|"
    r"(?:does not|doesn't|did not|didn't|cannot|can't) (?:currently )?support|"
    r"lack(?:s|ed) (?:support for|the ability to)|would be useful (?:if|to))\b",
    re.IGNORECASE,
)
OFFER = re.compile(r"\b(?:supports|provides|offers|works|runs|includes|built[ -]in)\b", re.IGNORECASE)
SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")
MIN_PAIR_SIMILARITY = 0.53
MIN_COUNTER_SIMILARITY = 0.57
MAX_CITATIONS = 8


@dataclass(frozen=True)
class Signal:
    citation: GapCitation
    vector: Vector
    niche_id: str
    topic: str
    kind: GapKind | Literal["counter"]


def collect_signals(cards: list[Card], vectors: dict[str, Vector]) -> list[Signal]:
    collected: dict[tuple[str, str, str], Signal] = {}
    for card in cards:
        niche_id = card.membership.niche_id
        if niche_id is None or card.card_id not in vectors:
            continue
        for record in card.records:
            observations = [
                (record.record_id, evidence, record.published_at if record.source == "hackernews" else None)
                for evidence in record.evidence
            ]
            observations.extend((item.record_id, item.evidence, item.published_at) for item in record.discussions)
            for record_id, evidence, reported_at in observations:
                for sentence in SENTENCES.split(evidence.quote):
                    if len(sentence) < 25 or len(sentence) > 380:
                        continue
                    kind: GapKind | Literal["counter"]
                    anchor = FEATURE.search(sentence)
                    if anchor:
                        kind = "candidate_feature_gap"
                    elif PAIN.search(sentence):
                        kind = "reported_pain"
                    elif OFFER.search(sentence) and not re.search(r"\b(?:no|not|never)\b", sentence, re.IGNORECASE):
                        kind = "counter"
                    else:
                        continue
                    for topic, pattern in TOPIC_PATTERNS.items():
                        if pattern.search(sentence) is None:
                            continue
                        citation = GapCitation(
                            record_id=record_id, evidence=evidence, claim_excerpt=sentence, reported_at=reported_at,
                        )
                        collected.setdefault(
                            (evidence.evidence_id, topic, kind),
                            Signal(citation, vectors[card.card_id], niche_id, topic, kind),
                        )
    return sorted(collected.values(), key=lambda item: (
        item.niche_id, item.topic, item.kind, item.citation.evidence.evidence_id,
    ))


def build_groups(cards: list[Card], vectors: dict[str, Vector]) -> list[Signals]:
    supports: dict[tuple[str, GapKind, str], list[list[Signal]]] = defaultdict(list)
    counters: dict[tuple[str, str], list[Signal]] = defaultdict(list)
    for signal in collect_signals(cards, vectors):
        if signal.kind == "counter":
            counters[signal.niche_id, signal.topic].append(signal)
            continue
        groups = supports[signal.niche_id, signal.kind, signal.topic]
        # Complete-link similarity keeps a bridging card from merging distant reports.
        for group in groups:
            if all(float(signal.vector @ member.vector) >= MIN_PAIR_SIMILARITY for member in group):
                group.append(signal)
                break
        else:
            groups.append([signal])
    return [Signals(
        niche_id=niche, kind=kind, topic=topic, supports=[item.citation for item in group],
        counters=[candidate.citation for candidate in counters[niche, topic] if (
            kind == "candidate_feature_gap"
            and all(float(candidate.vector @ item.vector) >= MIN_COUNTER_SIMILARITY for item in group)
        )],
    ) for (niche, kind, topic), groups in sorted(supports.items()) for group in groups
        if len({item.citation.evidence.card_id for item in group}) >= 2]


def included(citation: GapCitation, query: TrendsQuery, as_of: date) -> bool:
    if query.sources and citation.evidence.source not in query.sources:
        return False
    if citation.reported_at is None:
        return query.from_month is None and query.until_month is None
    stamp = utc_date(citation.reported_at)
    return stamp <= as_of and (query.from_month is None or stamp >= query.from_month) and (
        query.until_month is None or stamp < query.until_month
    )


def distinct_supports(citations: list[GapCitation]) -> list[GapCitation]:
    # An augmenting-path match gives both the card and origin at most one vote.
    # This avoids discarding an independent source merely because it also cited another card.
    by_origin: dict[str, list[GapCitation]] = defaultdict(list)
    for citation in citations:
        by_origin[citation.evidence.independent_source_id].append(citation)
    matching: dict[str, GapCitation] = {}

    def match(origin: str, seen: set[str]) -> bool:
        for citation in by_origin[origin]:
            card = citation.evidence.card_id
            if card in seen:
                continue
            seen.add(card)
            existing = matching.get(card)
            if existing is None or match(existing.evidence.independent_source_id, seen):
                matching[card] = citation
                return True
        return False

    for origin in sorted(by_origin):
        match(origin, set())
    return sorted(matching.values(), key=lambda item: item.evidence.evidence_id)


def results(groups: list[Signals], query: TrendsQuery, as_of: date, settings: Settings) -> list[Gap]:
    gaps = []
    for group in groups:
        support = distinct_supports([citation for citation in group.supports if included(citation, query, as_of)])
        if len(support) < settings.gap_minimum_origins:
            continue
        sources = [source for source in SOURCES if any(item.evidence.source == source for item in support)]
        counter = distinct_supports([item for item in group.counters if included(item, query, as_of)])
        dated = [item.reported_at for item in support if item.reported_at is not None]
        fingerprint = f"{group.niche_id}:{group.kind}:{group.topic}:{group.supports[0].evidence.evidence_id}"
        limitations = ["Source independence is inferred from M6 and distinct canonical products."]
        if group.kind == "reported_pain":
            description = f"Multiple source statements report difficulty with {group.topic}."
        else:
            description = f"Multiple source statements describe missing or desired support for {group.topic}."
            limitations.append("Use as an ideation candidate. Source descriptions alone cannot establish market-wide absence.")
        if counter:
            limitations.append("Other indexed products claim related capabilities.")
        if len(dated) != len(support):
            limitations.append("Some observations lack a defensible report date.")
        gaps.append(Gap(
            gap_id=f"gap_{hashlib.sha256(fingerprint.encode()).hexdigest()[:32]}",
            niche_id=group.niche_id, kind=group.kind, description=description,
            independent_sources=len(support), cards=len(support), sources=sources,
            strength="moderate" if len(support) >= 3 and len(sources) >= 2 else "limited",
            first_reported=min(dated, default=None), last_reported=max(dated, default=None),
            undated_supports=len(support) - len(dated),
            evidence=support[:MAX_CITATIONS], counterevidence=counter[:MAX_CITATIONS],
            limitations=limitations,
        ))
    return sorted(gaps, key=lambda item: (-item.independent_sources, item.kind, item.gap_id))
