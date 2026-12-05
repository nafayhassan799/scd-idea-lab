"""Bounded canonical source-membership export for M7."""

import hashlib
import json
from datetime import UTC

from psycopg import Connection
from psycopg.rows import DictRow

from contracts.trends import (
    AnalyticsManifest,
    AnalyticsPage,
    AnalyticsQuery,
    AnalyticsRecord,
    AnalyticsState,
    SourceCoverage,
)
from services.kb.database import connect, revision


class RevisionConflict(Exception):
    """The caller must restart its export on the new index revision."""


PAGE = """
WITH selected AS (
    SELECT r.* FROM source_record r
    WHERE r.id > %s
    ORDER BY r.id
    LIMIT %s
)
SELECT r.card_id, r.id AS record_id, r.platform AS source, r.name,
    r.article->>'summary' AS summary, r.tags, r.url, r.independent_id AS independent_source_id,
    r.published_at, r.updated_at, r.fetched_at,
    ck.embedding, coalesce(ck.evidence, '[]'::jsonb) AS evidence,
    coalesce(ds.discussions, '[]'::jsonb) AS discussions
FROM selected r
LEFT JOIN LATERAL (
    SELECT avg(embedding)::text AS embedding,
        jsonb_agg(jsonb_build_object(
            'evidence_id', c.id, 'card_id', r.card_id, 'quote', c.quote, 'source', r.platform,
            'url', r.url, 'independent_source_id', r.independent_id
        ) ORDER BY c.id) AS evidence
    FROM chunk c WHERE c.record_id = r.id
) ck ON true
LEFT JOIN LATERAL (
    SELECT jsonb_agg(jsonb_build_object(
        'record_id', d.record_id, 'published_at', d.published_at, 'updated_at', d.updated_at,
        'evidence', jsonb_build_object('evidence_id', d.id, 'card_id', d.card_id,
            'quote', d.quote, 'source', d.platform, 'url', d.url, 'independent_source_id', d.independent_id)
    ) ORDER BY d.id) AS discussions
    FROM discussion_evidence d
    WHERE d.card_id = r.card_id
      AND r.id = (SELECT min(r2.id) FROM source_record r2 WHERE r2.card_id = r.card_id)
) ds ON true
ORDER BY r.id
"""
SOURCE_HEALTH = """
SELECT platform,
    CASE WHEN status='fresh' AND collected_at < now()-interval '1 day'
        THEN 'stale' ELSE status END AS status,
    last_success
FROM source_health
ORDER BY platform
"""
COVERAGE = f"""
WITH health AS ({SOURCE_HEALTH})
SELECT r.platform AS source, count(*) AS records,
    coalesce(h.status,'unknown') AS status,
    h.last_success, max(r.fetched_at) AS last_fetched,
    min(r.published_at) AS first_publication, max(r.published_at) AS last_publication,
    min(r.updated_at) AS first_update, max(r.updated_at) AS last_update
FROM source_record r
LEFT JOIN health h ON h.platform=r.platform
GROUP BY r.platform,h.status,h.last_success
UNION ALL
SELECT h.platform, 0, h.status, h.last_success,NULL,NULL,NULL,NULL,NULL
FROM health h WHERE NOT EXISTS (SELECT 1 FROM source_record r WHERE r.platform=h.platform)
ORDER BY source
"""


def read_state(db: Connection[DictRow], model: str) -> AnalyticsState:
    rows = [
        (row["platform"], row["status"], row["last_success"].astimezone(UTC).isoformat()
         if row["last_success"] is not None else None)
        for row in db.execute(SOURCE_HEALTH)
    ]
    coverage_revision = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
    return AnalyticsState(
        index_revision=revision(db, model), model_revision=model, coverage_revision=coverage_revision,
    )


def get_state(dsn: str | None, model: str) -> AnalyticsState:
    with connect(dsn) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return read_state(db, model)


def export_page(dsn: str | None, model: str, query: AnalyticsQuery) -> AnalyticsPage:
    with connect(dsn) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        current = read_state(db, model)
        if query.revision is not None and query.revision != current.index_revision:
            raise RevisionConflict
        rows = db.execute(PAGE, (query.after or "", query.limit + 1)).fetchall()
        manifest = None
        if query.after is None:
            counts = db.execute(
                "SELECT count(*) AS records,count(DISTINCT card_id) AS cards FROM source_record",
            ).fetchone()
            assert counts is not None
            coverage = [SourceCoverage.model_validate(row) for row in db.execute(COVERAGE)]
            manifest = AnalyticsManifest(cards=counts["cards"], records=counts["records"], coverage=coverage)
    records = [as_record(row) for row in rows[:query.limit]]
    return AnalyticsPage(
        index_revision=current.index_revision, model_revision=model, coverage_revision=current.coverage_revision,
        manifest=manifest,
        next_cursor=records[-1].record_id if len(rows) > query.limit else None, records=records,
    )


def as_record(row: DictRow) -> AnalyticsRecord:
    return AnalyticsRecord.model_validate({
        **row, "embedding": json.loads(row["embedding"]) if row["embedding"] is not None else None,
    })
