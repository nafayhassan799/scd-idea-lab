"""Deterministic text features over verified M6 citations."""

import re
from collections.abc import Iterable
from datetime import UTC, date

from pydantic import JsonValue

from contracts.knowledge import SearchHit
from contracts.validation_scoring import Proposal

WORD = re.compile(r"[^\W_]+", re.UNICODE)
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|override)\b.{0,40}\b(?:instructions|prompt|rules)\b|"
    r"\b(?:system prompt|assistant message|return (?:a )?score|score this idea)\b",
    re.IGNORECASE,
)


def terms(value: str) -> str:
    return " ".join(WORD.findall(value.casefold()))


def mentions(text: str, phrase: str) -> bool:
    normalized = terms(phrase)
    return bool(normalized and f" {normalized} " in f" {terms(text)} ")


def passages(quote: str) -> list[str]:
    # Filter the entire evidence item to prevent an instruction sentence from lending
    # credibility to an adjacent fabricated-looking claim in this lexical baseline.
    if INSTRUCTION.search(quote):
        return []
    return [part for part in SENTENCE.split(quote) if 8 <= len(part) <= 700]


def ordered(hits: Iterable[SearchHit]) -> list[SearchHit]:
    return sorted(
        hits, key=lambda hit: (
            -(hit.published_at.astimezone(UTC).date().toordinal() if hit.published_at else 0),
            hit.evidence.evidence_id,
        ),
    )


def unique_origins(hits: Iterable[SearchHit]) -> list[SearchHit]:
    seen: dict[str, SearchHit] = {}
    for hit in ordered(hits):
        seen.setdefault(hit.evidence.independent_source_id, hit)
    return list(seen.values())


def ids(hits: Iterable[SearchHit]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(hit.evidence.evidence_id for hit in hits))


def reported_terms(values: Iterable[str]) -> list[JsonValue]:
    return [value for value in sorted(values)]


def recent(hit: SearchHit, as_of: date) -> bool:
    if hit.published_at is None:
        return False
    return 0 <= (as_of - hit.published_at.astimezone(UTC).date()).days <= 365


def scoped_passages(hit: SearchHit, idea: Proposal) -> list[str]:
    text = passages(hit.evidence.quote)
    if any(mentions(line, idea.audience) for line in text):
        return text
    return []
