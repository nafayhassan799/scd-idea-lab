"""UTC monthly observations and comparable-window classifications."""

from collections import Counter
from datetime import UTC, date, datetime
from typing import Literal

from contracts.scouting import Source
from contracts.trends import (
    Comparison,
    MonthlyActivity,
    MonthlySource,
    PublicationEvent,
    SourceCoverage,
    SourceMembership,
    TrendsQuery,
    UpdateEvent,
)
from services.trends.models import Card, Settings

Metric = Literal["publication", "update"]
PUBLICATION: dict[Source, PublicationEvent] = {
    "hackernews": "hn_submission", "github": "repository_creation", "npm": "unavailable",
}
UPDATE: dict[Source, UpdateEvent] = {
    "hackernews": "unavailable", "github": "repository_push", "npm": "npm_version_update",
}
LIMITATIONS = [
    "The query-selected corpus measures observed activity, not market-wide volume.",
    "Hacker News submission, GitHub repository creation and npm version update are separate source events.",
    "Zero observed records do not establish absence of market activity, even inside an observed date span.",
    "Saturation is a plateau in observed publication or creation activity, used as a supply proxy.",
]


def utc_date(value: datetime) -> date:
    return value.astimezone(UTC).date()


def month_start(value: date) -> date:
    return value.replace(day=1)


def shift(month: date, count: int) -> date:
    index = month.year * 12 + month.month - 1 + count
    year, remainder = divmod(index, 12)
    return date(year, remainder + 1, 1)


def publication(record: SourceMembership) -> date | None:
    if record.source == "npm" or record.published_at is None:
        return None
    return utc_date(record.published_at)


def events(record: SourceMembership, as_of: date) -> list[tuple[Metric, date]]:
    published = publication(record)
    dates: list[tuple[Metric, date]] = []
    if published is not None and published <= as_of:
        dates.append(("publication", published))
    if record.updated_at is not None:
        updated = utc_date(record.updated_at)
        if updated <= as_of:
            dates.append(("update", updated))
    return dates


def interval(query: TrendsQuery, as_of: date) -> tuple[date, date]:
    current = month_start(as_of)
    end = query.until_month or shift(current, 1)
    start = query.from_month or shift(end, -13)
    if end > shift(current, 1) or not start < end <= shift(start, 36):
        raise ValueError("Select up to 36 observation months ending no later than the current UTC month.")
    return start, end


def scoped_records(cards: list[Card], query: TrendsQuery) -> list[SourceMembership]:
    sources = set(query.sources)
    return [record for card in cards for record in card.records if not sources or record.source in sources]


def filter_cards(
    cards: list[Card], query: TrendsQuery, as_of: date,
) -> list[tuple[Card, list[SourceMembership]]]:
    start, end = interval(query, as_of)
    result = []
    for card in cards:
        records = scoped_records([card], query)
        if query.from_month is not None or query.until_month is not None:
            records = [record for record in records if any(
                start <= day < end for _, day in events(record, as_of)
            )]
        if records:
            result.append((card, records))
    return result


def inside(span_start: datetime | None, span_end: datetime | None, start: date, end: date) -> bool:
    return bool(span_start and span_end and utc_date(span_start) < end and utc_date(span_end) >= start)


def monthly(
    records: list[SourceMembership], coverage: list[SourceCoverage], query: TrendsQuery, as_of: date,
) -> list[MonthlyActivity]:
    start, end = interval(query, as_of)
    sources = {item.source: item for item in coverage}
    buckets: dict[date, list[tuple[Metric, SourceMembership]]] = {}
    for record in records:
        for kind, stamp in events(record, as_of):
            buckets.setdefault(month_start(stamp), []).append((kind, record))
    output = []
    while start < end:
        observed = buckets.get(start, [])
        month_end = shift(start, 1)
        source_rows = []
        for source, bounds in sources.items():
            items = [(kind, record) for kind, record in observed if record.source == source]
            counts = Counter(kind for kind, _ in items)
            source_rows.append(MonthlySource(
                source=source, cards=len({record.card_id for _, record in items}),
                source_records=len({record.record_id for _, record in items}),
                publications=counts["publication"], updates=counts["update"],
                publication_event=PUBLICATION[source],
                update_event=UPDATE[source],
                publication_in_observed_span=inside(bounds.first_publication, bounds.last_publication, start, month_end),
                update_in_observed_span=inside(bounds.first_update, bounds.last_update, start, month_end),
            ))
        output.append(MonthlyActivity(
            month=start, incomplete=month_end > as_of,
            cards=len({record.card_id for _, record in observed}),
            source_records=len({record.record_id for _, record in observed}),
            publication_cards=len({record.card_id for kind, record in observed if kind == "publication"}),
            update_cards=len({record.card_id for kind, record in observed if kind == "update"}),
            sources=source_rows,
        ))
        start = month_end
    return output


def compare(
    records: list[SourceMembership], coverage: list[SourceCoverage], query: TrendsQuery,
    settings: Settings, as_of: date,
) -> Comparison:
    start, end = interval(query, as_of)
    end = min(end, month_start(as_of))
    recent = shift(end, -settings.window_months)
    previous = shift(recent, -settings.window_months)
    comparable = sorted({
        item.source for item in coverage
        if item.status == "fresh" and item.first_publication is not None and item.last_publication is not None
        and utc_date(item.first_publication) <= previous and utc_date(item.last_publication) >= shift(end, -1)
    })
    prior: set[str] = set()
    current: set[str] = set()
    active: set[date] = set()
    allowed_sources = set(comparable)
    for record in records:
        day = publication(record)
        if record.source not in allowed_sources or day is None or day < start:
            continue
        if previous <= day < recent:
            prior.add(record.card_id)
        elif recent <= day < end:
            current.add(record.card_id)
            active.add(month_start(day))
    advancement = round(len(current) / len(prior), 4) if prior else None
    status: Literal["rising", "flat", "saturated", "insufficient_evidence"] = "insufficient_evidence"
    if start > previous:
        reason = "The selected dates do not contain two complete comparison windows."
    elif not comparable:
        reason = "No fresh source spans both publication or creation windows."
    elif min(len(current), len(prior)) < 2 or len(prior) + len(current) < settings.minimum_window_cards:
        reason = "Too few distinct products were observed across the two windows."
    else:
        assert advancement is not None
        if advancement >= settings.growth_ratio and len(current) - len(prior) >= settings.minimum_growth:
            status = "rising"
            reason = "Observed publication or creation product counts exceed both growth thresholds."
        elif 0.85 <= advancement <= 1.15 and (
            len(current) >= settings.saturation_cards
            and len(active) >= min(3, settings.window_months)
        ):
            status = "saturated"
            reason = "A sustained, high-volume plateau meets the corpus supply-proxy threshold."
        elif advancement >= 1 / settings.growth_ratio:
            status = "flat"
            reason = "Observed activity is within the steady range or below the absolute growth threshold."
        else:
            reason = "Observed activity declined outside the steady range. The available labels do not establish saturation."
    return Comparison(
        classification=status, reason=reason, comparable_sources=comparable,
        previous_from=previous, recent_from=recent, recent_until=end,
        previous_cards=len(prior), recent_cards=len(current), ratio=advancement, recent_active_months=len(active),
    )
