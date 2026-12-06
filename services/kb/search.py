"""Parameterized Postgres keyword/vector retrieval and deterministic reranking."""

import hashlib
import json
import re
from datetime import UTC
from typing import Any, cast

from psycopg.rows import DictRow

from contracts.knowledge import SearchFilters, SearchHit, SearchRequest
from contracts.verdict import EvidenceItem
from services.kb.database import Embedder, connect, revision, vector

RETRIEVAL_VERSION = "fts-cosine-rrf-v1"
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
STOP = frozenset(["a", "an", "and", "are", "as", "at", "by", "for", "from", "how", "i", "in", "is", "it", "of", "on", "or", "that", "the", "to", "with"])
FIELDS = """
    SELECT c.id AS chunk_id, c.quote, c.title, r.id AS record_id, r.card_id,
        r.platform, r.url, r.independent_id, r.name, r.tags, r.published_at, r.fetched_at
    FROM search_chunk c JOIN search_record r ON r.id=c.record_id
"""


def normalized_query(query: str) -> str:
    return " ".join(query.casefold().split())


def structured_tokens(text: str) -> set[str]:
    return {token for token in TOKEN.findall(text.casefold()) if token not in STOP and len(token) > 1}


def cache_key(request: SearchRequest, state: str, version: str) -> str:
    filters = request.filters
    key = (
        state, version, RETRIEVAL_VERSION, normalized_query(request.query), request.mode, request.limit,
        filters.published_from.astimezone(UTC).isoformat() if filters.published_from else None,
        filters.published_until.astimezone(UTC).isoformat() if filters.published_until else None,
        sorted(set(filters.sources)), sorted({tag.casefold() for tag in filters.niches}),
    )
    return "scd-kb:" + hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()


def where(filters: SearchFilters) -> tuple[str, tuple[Any, ...]]:
    terms = ["true"]
    values: list[Any] = []
    if filters.published_from is not None:
        terms.append("r.published_at >= %s")
        values.append(filters.published_from)
    if filters.published_until is not None:
        terms.append("r.published_at < %s")
        values.append(filters.published_until)
    if filters.sources:
        terms.append("r.platform = ANY(%s)")
        values.append(filters.sources)
    if filters.niches:
        terms.append("r.tags && %s")
        values.append([tag.casefold() for tag in filters.niches])
    return " AND ".join(terms), tuple(values)


def as_hit(row: DictRow, score: float) -> SearchHit:
    evidence = EvidenceItem.model_validate({
        "evidence_id": row["chunk_id"], "card_id": row["card_id"],
        "quote": row["quote"], "source": row["platform"], "url": row["url"],
        "independent_source_id": row["independent_id"],
    })
    return SearchHit(
        evidence=evidence, chunk_id=row["chunk_id"], record_id=row["record_id"], name=row["name"],
        niche_tags=row["tags"], published_at=row["published_at"], fetched_at=row["fetched_at"], score=score,
    )


def fuse(
    keywords: list[DictRow], vectors: list[DictRow], tokens: set[str], limit: int,
) -> list[tuple[DictRow, float]]:
    scores: dict[str, float] = {}
    rows: dict[str, DictRow] = {}
    for weighted, results in ((1.0, keywords), (0.9, vectors)):
        for rank, row in enumerate(results, start=1):
            key = row["chunk_id"]
            scores[key] = scores.get(key, 0.0) + weighted / (20 + rank)
            rows[key] = row
    # Rerank after fusion using full-token coverage and the source title's coverage.
    for key, row in rows.items():
        quote = structured_tokens(row["quote"])
        title = structured_tokens(row["title"])
        total = len(tokens) or 1
        scores[key] += 0.018 * len(tokens & quote) / total + 0.008 * len(tokens & title) / total
    ordered = sorted(rows, key=lambda key: (-scores[key], key))
    return diverse([(rows[key], scores[key]) for key in ordered], limit)


def diverse(rows: list[tuple[DictRow, float]], limit: int) -> list[tuple[DictRow, float]]:
    occupied: set[tuple[str, str]] = set()
    selected = []
    for row, score in rows:
        identity = (row["card_id"], row["independent_id"])
        if identity in occupied:
            continue
        occupied.add(identity)
        selected.append((row, score))
        if len(selected) == limit:
            break
    return selected


class SearchIndex:
    def __init__(self, dsn: str | None, embedder: Embedder):
        self.dsn = dsn
        self.embedder = embedder

    def state(self) -> str:
        with connect(self.dsn) as db:
            return revision(db, self.embedder.version)

    def query(self, request: SearchRequest) -> tuple[str, list[SearchHit]]:
        query = normalized_query(request.query)
        tokens = structured_tokens(query)
        if not tokens:
            return self.state(), []
        candidates = min(150, max(60, request.limit * 5))
        predicate, values = where(request.filters)
        choice = self.embedder.encode([query])[0] if request.mode != "keyword" else None
        with connect(self.dsn) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            state = revision(db, self.embedder.version)
            keywords: list[DictRow] = []
            if request.mode != "vector":
                terms = " OR ".join(sorted(tokens))
                keywords = db.execute(
                    f"""
                    WITH query AS (SELECT websearch_to_tsquery('english', %s) AS q)
                    {FIELDS} CROSS JOIN query
                    WHERE {predicate} AND c.document @@ query.q
                    ORDER BY ts_rank_cd(c.document,query.q) DESC, c.id LIMIT %s
                    """,
                    (terms, *values, candidates),
                ).fetchall()
            vectors: list[DictRow] = []
            if choice is not None:
                vectors = db.execute(
                    f"""
                    WITH query AS (SELECT %s::vector AS embedding), neighbors AS (
                        SELECT matches.*, 1 - (chunk.embedding <=> query.embedding) AS similarity
                        FROM ({FIELDS} WHERE {predicate}) matches
                        JOIN search_chunk chunk ON chunk.id=matches.chunk_id CROSS JOIN query
                        ORDER BY chunk.embedding <=> query.embedding, matches.chunk_id LIMIT %s
                    )
                    SELECT * FROM neighbors WHERE similarity >= 0.17
                    ORDER BY similarity DESC, chunk_id
                    """,
                    (vector(choice), *values, candidates),
                ).fetchall()
        if request.mode == "keyword":
            ranked = diverse([(row, 1 / rank) for rank, row in enumerate(keywords, 1)], request.limit)
        elif request.mode == "vector":
            ranked = diverse([(row, float(row["similarity"])) for row in vectors], request.limit)
        else:
            ranked = fuse(keywords, vectors, tokens, request.limit)
        return state, [as_hit(row, round(score, 8)) for row, score in ranked]

    def evidence(self, evidence_id: str) -> SearchHit | None:
        with connect(self.dsn) as db:
            row = db.execute(f"{FIELDS} WHERE c.id=%s", (evidence_id,)).fetchone()
        return as_hit(row, 0) if row else None

    def card(self, card_id: str) -> list[DictRow]:
        with connect(self.dsn) as db:
            return db.execute(
                """
                SELECT card_id, id, url, article, independent_id FROM source_record
                WHERE card_id=coalesce((SELECT current_id FROM card_alias WHERE old_id=%s),%s)
                ORDER BY length(article->>'text') DESC,id
                """, (card_id, card_id),
            ).fetchall()

    def coverage(self) -> dict[str, Any]:
        with connect(self.dsn) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            state = revision(db, self.embedder.version)
            sources = db.execute(
                """
                SELECT platform, count(*) AS records, count(DISTINCT card_id) AS cards,
                    max(fetched_at) AS freshest
                FROM source_record GROUP BY platform ORDER BY platform
                """,
            ).fetchall()
            niches = db.execute(
                """
                SELECT tag,count(DISTINCT card_id) AS cards FROM source_record
                CROSS JOIN unnest(tags) AS tag GROUP BY tag ORDER BY cards DESC,tag
                """,
            ).fetchall()
            health = db.execute(
                """
                SELECT platform, CASE WHEN status='fresh' AND collected_at < now()-interval '1 day'
                    THEN 'stale' ELSE status END AS status,
                    collected_at,last_success,observed_at,reason FROM source_health ORDER BY platform
                """,
            ).fetchall()
            counts = db.execute(
                """
                SELECT count(DISTINCT card_id) AS cards, count(*) AS records,
                    (SELECT count(*) FROM chunk) AS chunks, max(fetched_at) AS last_fetched_at,
                    (SELECT max(finished_at) FROM ingestion_run WHERE status='completed') AS last_ingestion
                FROM source_record
                """,
            ).fetchone()
        return {
            "index_revision": state, "model_revision": self.embedder.version,
            "counts": cast(dict[str, Any], counts), "source_coverage": sources,
            "niche_coverage": niches, "source_health": health,
        }
