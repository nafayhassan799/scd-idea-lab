"""Deterministic spherical clustering anchored in the corpus."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from contracts.trends import AnalyticsRecord, SourceMembership
from services.trends.models import Card, Membership, Niche, Settings

Vector = npt.NDArray[np.float64]
WORD = re.compile(r"[^\W_]+", re.UNICODE)
ANCHOR_LIMIT = 36
REFINEMENTS = 3
LEXICAL_WEIGHT = 0.15
KEEP_ANCHOR = 0.42


@dataclass(frozen=True)
class Theme:
    slug: str
    label: str
    description: str
    anchors: tuple[str, ...]

    @property
    def id(self) -> str:
        return f"niche_{self.slug}_v1"


THEMES = (
    Theme("accessibility", "Accessibility and inclusive interfaces", "Checking and improving access to software.",
          ("accessibility", "screen reader", "wcag", "a11y", "accessible", "contrast checker")),
    Theme("analytics", "Analytics and visualization", "Reporting, dashboards and visual exploration of data.",
          ("data visualization", "dashboard", "analytics", "interactive chart", "data analysis", "visualization")),
    Theme("automation", "Workflow automation and developer tools", "Automating workflows, builds and developer tasks.",
          ("workflow automation", "orchestration", "developer tools", "deployment", "automate", "ci cd", "testing")),
    Theme("collaboration", "Collaborative writing and design", "Creating and editing documents or designs together.",
          ("collaborative editing", "document collaboration", "rich text", "design tools", "real time collaboration",
           "multiplayer", "annotation", "co editing")),
    Theme("commerce", "Commerce and inventory", "Tracking inventory, managing catalogs and operating stores.",
          ("inventory", "ecommerce", "warehouse", "catalog management", "stock management", "shopping cart")),
    Theme("education", "Education and language learning", "Learning, teaching and localization workflows.",
          ("language learning", "translation management", "localization", "education", "students", "flashcards",
           "teaching", "vocabulary")),
    Theme("events", "Event and community operations", "Registering attendees and organizing online communities.",
          ("event registration", "community management", "ticketing", "event planning", "attendees", "meetup")),
    Theme("finance", "Budgeting and expense tracking", "Managing spending, financial records and invoices.",
          ("budget planner", "expense tracking", "budget", "expenses", "accounting", "invoice", "personal finance",
           "reimbursement")),
    Theme("feedback", "Forms, surveys and feedback", "Collecting answers, feedback and survey responses.",
          ("form builder", "feedback collection", "surveys", "survey", "questionnaire", "form submission", "polling")),
    Theme("knowledge", "Knowledge and research tools", "Organizing notes, knowledge and research materials.",
          ("knowledge base", "research notebook", "note taking", "document management", "knowledge management",
           "literature", "research notes")),
    Theme("planning", "Scheduling and project planning", "Coordinating appointments, projects and time.",
          ("task scheduling", "calendar", "project management", "meeting scheduler", "time tracking",
           "appointments", "appointment scheduling", "kanban", "scheduler")),
    Theme("search", "Search, indexing and data catalogs", "Finding and organizing searchable information.",
          ("data catalog", "local search", "search engine", "full text search", "indexing", "search", "retrieval")),
    Theme("support", "Customer support and issue tracking", "Managing service requests and software issues.",
          ("customer support", "help desk", "issue tracking", "support desk", "customer service", "ticket management")),
    Theme("monitoring", "Energy and asset monitoring", "Tracking equipment, consumption and physical assets.",
          ("energy monitoring", "asset management", "energy usage", "electricity", "iot", "sensor data")),
)


@dataclass(frozen=True)
class CardVector:
    card: Card
    vector: Vector | None
    matches: tuple[tuple[str, ...], ...]


def tokens(text: str) -> list[str]:
    return WORD.findall(text.casefold())


def unit(values: Vector) -> Vector:
    norm = float(np.linalg.norm(values))
    return values / norm if norm else values


def normalized_average(values: list[Vector]) -> Vector:
    return unit(np.mean(values, axis=0))


def cards_from_records(records: list[AnalyticsRecord]) -> list[CardVector]:
    by_card: dict[str, list[AnalyticsRecord]] = defaultdict(list)
    for record in records:
        by_card[record.card_id].append(record)
    cards = []
    for card_id, members in sorted(by_card.items()):
        members.sort(key=lambda item: item.record_id)
        grouped: dict[str, list[Vector]] = defaultdict(list)
        for source in members:
            if source.embedding is not None:
                value = unit(np.asarray(source.embedding, dtype=np.float64))
                if np.any(value):
                    grouped[source.independent_source_id].append(value)
        card_vector = normalized_average(
            [normalized_average(values) for values in grouped.values()],
        ) if grouped else None
        primary = max(members, key=lambda item: len(item.summary))
        tags = sorted({tag for item in members for tag in item.tags})
        # Treat tags as independent phrases so two adjacent tags cannot create a phrase match.
        fields = tuple(f" {' '.join(tokens(value))} " for value in (primary.name, primary.summary, *tags))
        matches = tuple(tuple(
            anchor for anchor in theme.anchors if any(f" {anchor} " in field for field in fields)
        ) for theme in THEMES)
        cards.append(CardVector(Card(
            card_id=card_id, name=primary.name, tags=tags, membership=Membership(status="outlier", similarity=0),
            records=[SourceMembership.model_validate(item.model_dump(exclude={"embedding"})) for item in members],
        ), card_vector, matches))
    return cards


def assign(
    matrix: Vector, lexical: Vector, centroids: Vector, ids: list[int], settings: Settings,
) -> list[tuple[int | None, Membership]]:
    if not ids:
        return [(None, Membership(status="outlier", similarity=0)) for _ in matrix]
    cosine = np.clip(matrix @ centroids.T, -1, 1)
    scores = cosine + LEXICAL_WEIGHT * np.minimum(lexical[:, ids] / 3, 1.0)
    ranked = np.argsort(-scores, axis=1, kind="stable")
    choices: list[tuple[int | None, Membership]] = []
    for row, ranked_options in enumerate(ranked):
        best, *rest = ranked_options.tolist()
        similarity = float(cosine[row, best])
        primary = ids[best]
        best_score = float(scores[row, best])
        close = [other for other in rest if (
            cosine[row, other] >= settings.similarity_floor
            and best_score - scores[row, other] <= settings.ambiguity_margin
        )]
        alternatives = [THEMES[ids[other]].id for other in close[:2]]
        if similarity < settings.similarity_floor or (
            lexical[row, primary] == 0 and similarity < settings.semantic_only_floor
        ):
            choices.append((None, Membership(status="outlier", similarity=round(similarity, 6))))
        elif close and lexical[row, primary] <= lexical[row, ids[close[0]]]:
            choices.append((None, Membership(
                status="ambiguous", similarity=round(similarity, 6),
                secondary_niches=[THEMES[primary].id, *alternatives][:2],
            )))
        else:
            choices.append((primary, Membership(
                niche_id=THEMES[primary].id, status="overlap" if close else "assigned",
                similarity=round(similarity, 6), secondary_niches=alternatives,
            )))
    return choices


def cluster(records: list[AnalyticsRecord], settings: Settings) -> tuple[list[Card], list[Niche], dict[str, Vector]]:
    entries = cards_from_records(records)
    eligible = [entry for entry in entries if entry.vector is not None and np.any(entry.vector)]
    if not eligible:
        return [entry.card for entry in entries], [], {}
    matrix = np.asarray([entry.vector for entry in eligible], dtype=np.float64)
    lexical = np.asarray([[len(group) for group in entry.matches] for entry in eligible], dtype=np.float64)
    anchors: list[Vector] = []
    ids: list[int] = []
    for index in range(len(THEMES)):
        candidates = [row for row, scores in enumerate(lexical) if scores[index] >= 1]
        if len(candidates) < settings.anchor_minimum:
            continue
        # Entries already have stable card ordering, so ties keep the same anchors.
        ordered = sorted(candidates, key=lambda row: (-lexical[row, index], lexical[row].sum()))
        anchors.append(unit(matrix[ordered[:ANCHOR_LIMIT]].mean(axis=0)))
        ids.append(index)
    if not anchors:
        return [entry.card for entry in entries], [], {}
    centroids = np.asarray(anchors, dtype=np.float64)
    for _ in range(REFINEMENTS):
        choices = assign(matrix, lexical, centroids, ids, settings)
        for position, index in enumerate(ids):
            members = [row for row, (chosen, _) in enumerate(choices) if chosen == index]
            if members:
                centroids[position] = unit(
                    KEEP_ANCHOR * anchors[position] + (1 - KEEP_ANCHOR) * unit(matrix[members].mean(axis=0)),
                )
    choices = assign(matrix, lexical, centroids, ids, settings)
    memberships: dict[int, list[Card]] = defaultdict(list)
    terms: dict[int, Counter[str]] = defaultdict(Counter)
    for entry, (chosen, assignment) in zip(eligible, choices, strict=True):
        if chosen is not None:
            assignment.matched_terms = list(entry.matches[chosen])
            memberships[chosen].append(entry.card)
            terms[chosen].update({*entry.matches[chosen], *entry.card.tags})
        entry.card.membership = assignment
    niches = [Niche(
        niche_id=THEMES[index].id, label=THEMES[index].label, description=THEMES[index].description,
        representative_terms=sorted(terms[index], key=lambda word: (-terms[index][word], word))[:12],
        card_ids=[card.card_id for card in sorted(
            members, key=lambda item: (-item.membership.similarity, item.card_id),
        )],
    ) for index, members in sorted(memberships.items())]
    vectors = {entry.card.card_id: matrix[row] for row, entry in enumerate(eligible)}
    return [entry.card for entry in entries], niches, vectors
