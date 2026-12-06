"""Transactional indexing, product merges and evidence identity."""

import time
from collections import Counter
from collections.abc import Iterable, Sequence
from typing import Any
from uuid import uuid4

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from contracts.scouting import PublicRecord, Source
from jobs.ingestion.normalize import (
    Normalized,
    chunks,
    normalize,
    similar,
    stable_id,
    words,
)
from services.kb.database import Embedder, connect, migrate, revision, vector

Connection = psycopg.Connection[DictRow]
WRITER_LOCK = 6606


def merge_cards(db: Connection, cards: set[str], seed: str) -> tuple[str, int]:
    if not cards:
        db.execute("INSERT INTO card(id) VALUES (%s) ON CONFLICT DO NOTHING", (seed,))
        return seed, 1
    ordered = db.execute("SELECT id FROM card WHERE id=ANY(%s) ORDER BY birth", (list(cards),)).fetchall()
    winner, *others = [row["id"] for row in ordered]
    if others:
        discussion_count = db.execute(
            "SELECT count(*) AS n FROM discussion_evidence WHERE card_id=ANY(%s)", ([winner, *others],),
        ).fetchone()
        if discussion_count is None or discussion_count["n"] > 128:
            raise ValueError("Merged product family exceeds the discussion evidence limit.")
        db.execute("UPDATE source_record SET card_id=%s WHERE card_id=ANY(%s)", (winner, others))
        db.execute("UPDATE discussion_evidence SET card_id=%s WHERE card_id=ANY(%s)", (winner, others))
        db.execute("UPDATE card_alias SET current_id=%s WHERE current_id=ANY(%s)", (winner, others))
        with db.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO card_alias(old_id,current_id) VALUES (%s,%s) "
                "ON CONFLICT(old_id) DO UPDATE SET current_id=excluded.current_id",
                [(old, winner) for old in others],
            )
    return winner, 0


def candidates(db: Connection, record: Normalized) -> list[DictRow]:
    return db.execute(
        """
        SELECT r.id, card_id, name_key, statement, origin, independent_id,
               r.article->>'text' AS text,
               EXISTS(SELECT 1 FROM product_link l WHERE l.record_id = r.id AND l.url = ANY(%s)) AS linked
        FROM source_record r
        WHERE r.name_key = %s OR r.statement = %s OR r.origin = %s OR r.id IN (
            SELECT record_id FROM product_link WHERE url = ANY(%s)
        )
        """,
        (list(record.links), record.name_key, record.statement, record.origin, list(record.links)),
    ).fetchall()


def identify(
    db: Connection, record: Normalized, previous: DictRow | None,
) -> tuple[str, str, int]:
    records = candidates(db, record)
    product_ids = {previous["card_id"]} if previous else set()
    groups: set[str] = set()
    discussions = db.execute(
        "SELECT independent_id FROM discussion_evidence WHERE statement=%s", (record.statement,),
    ).fetchall()
    groups.update(row["independent_id"] for row in discussions)
    for other in records:
        same_statement = record.statement == other["statement"]
        close = similar(record.card.text, other["text"])
        same_name = record.name_key == other["name_key"] and len(record.name_key) >= 3
        same_product = other["linked"] or (same_name and close) or (
            same_statement and len(set(words(record.card.text))) >= 10
        )
        if same_product:
            product_ids.add(other["card_id"])
        if same_statement or (record.origin is not None and record.origin == other["origin"]) or (
            same_product and close
        ):
            groups.add(other["independent_id"])
    card_id, created = merge_cards(db, product_ids, record.card.id)
    evidence_origin = stable_id("origin", record.origin or record.statement)
    independent_id = min(groups) if groups else evidence_origin
    if len(groups) > 1:
        db.execute(
            "UPDATE source_record SET independent_id=%s WHERE independent_id=ANY(%s)",
            (independent_id, list(groups - {independent_id})),
        )
        db.execute(
            "UPDATE discussion_evidence SET independent_id=%s WHERE independent_id=ANY(%s)",
            (independent_id, list(groups - {independent_id})),
        )
    return card_id, independent_id, created


def write_record(
    db: Connection, item: Normalized, card_id: str, independent_id: str, previous: DictRow | None,
) -> list[tuple[str, str, str, str]]:
    card = item.card
    db.execute(
        """
        INSERT INTO source_record
            (id,card_id,platform,name,name_key,statement,origin,independent_id,fingerprint,
             url,published_at,updated_at,fetched_at,tags,article)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(id) DO UPDATE SET card_id=excluded.card_id, name=excluded.name,
            name_key=excluded.name_key, statement=excluded.statement, origin=excluded.origin,
            independent_id=excluded.independent_id, fingerprint=excluded.fingerprint,
            url=excluded.url, published_at=excluded.published_at, updated_at=excluded.updated_at,
            fetched_at=excluded.fetched_at,
            tags=excluded.tags, article=excluded.article
        """,
        (item.record_id, card_id, card.source, card.name, item.name_key, item.statement, item.origin,
         independent_id, item.fingerprint, str(card.url), card.published_at, item.updated_at, card.fetched_at,
         card.niche_tags, Jsonb(card.model_dump(mode="json", exclude={"id"}))),
    )
    db.execute("DELETE FROM product_link WHERE record_id=%s", (item.record_id,))
    with db.cursor() as cursor:
        cursor.executemany("INSERT INTO product_link VALUES (%s,%s)", [(item.record_id, url) for url in item.links])
    if previous and previous["name"] == card.name and previous["article"]["text"] == card.text:
        return []
    db.execute("DELETE FROM chunk WHERE record_id=%s", (item.record_id,))
    return [(chunk_id, item.record_id, quote, card.name) for chunk_id, quote in chunks(item)]


def write_embeddings(
    db: Connection, embedder: Embedder, pending: Sequence[tuple[str, str, str, str]],
) -> None:
    if not pending:
        return
    embeddings = embedder.encode([f"{title}\n{quote}" for _, _, quote, title in pending])
    rows = [(*entry, vector(values)) for entry, values in zip(pending, embeddings, strict=True)]
    with db.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO chunk(id,record_id,quote,title,embedding) VALUES (%s,%s,%s,%s,%s::vector)", rows,
        )


def record_health(db: Connection, health: Iterable[tuple[Source, str, Any, str | None]]) -> None:
    with db.cursor() as cursor:
        for source, status, observed_at, reason in health:
            cursor.execute(
                """
                INSERT INTO source_health VALUES (%s,%s,%s,%s,CASE WHEN %s='fresh' THEN %s END,%s)
                ON CONFLICT(platform) DO UPDATE SET status=excluded.status,
                    collected_at=coalesce(excluded.collected_at,source_health.collected_at),
                    observed_at=excluded.observed_at,
                    last_success=coalesce(excluded.last_success,source_health.last_success),
                    reason=excluded.reason
                WHERE source_health.observed_at<=excluded.observed_at
                """,
                (source, status, observed_at if status != "unavailable" else None,
                 observed_at, status, observed_at, reason),
            )


def totals(db: Connection) -> dict[str, Any]:
    counts = db.execute(
        """
        SELECT count(*) AS records, count(DISTINCT card_id) AS cards,
            (SELECT count(*) FROM chunk) AS chunks,
            (SELECT count(*) FROM card_alias) AS aliases FROM source_record
        """,
    ).fetchone()
    distribution = db.execute(
        "SELECT platform,count(*) AS records,count(DISTINCT card_id) AS cards FROM source_record GROUP BY platform",
    ).fetchall()
    return {**(counts or {}), "sources": {row["platform"]: {
        "records": row["records"], "cards": row["cards"],
    } for row in distribution}}


def ingest(
    dsn: str | None, embedder: Embedder, records: Iterable[PublicRecord],
    input_digest: str, health: Iterable[tuple[Source, str, Any, str | None]] = (),
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    migrate(dsn, embedder.version)
    run_id = uuid4().hex
    started = time.monotonic()
    with connect(dsn) as db:
        db.execute("INSERT INTO ingestion_run(id,status,input_digest) VALUES (%s,'running',%s)", (run_id, input_digest))
    try:
        stats = Counter({
            "fetched": 0, "accepted": 0, "rejected": 0, "duplicates": 0,
            "added_cards": 0, "updated": 0, "backfilled_update_dates": 0,
        })
        per_source: dict[Source, Counter[str]] = {}
        with connect(dsn) as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)", (WRITER_LOCK,))
            state = revision(db, embedder.version)
            pending: dict[str, list[tuple[str, str, str, str]]] = {}
            changed = False
            for raw in records:
                by_source = per_source.setdefault(raw.source, Counter())
                stats["fetched"] += 1
                by_source["fetched"] += 1
                item = normalize(raw)
                if item is None:
                    stats["rejected"] += 1
                    by_source["rejected"] += 1
                    continue
                previous = db.execute("SELECT * FROM source_record WHERE id=%s", (item.record_id,)).fetchone()
                if previous and (
                    previous["fetched_at"] > item.card.fetched_at or (
                        previous["fingerprint"] == item.fingerprint and previous["fetched_at"] == item.card.fetched_at
                    )
                ):
                    # Earlier releases hashed update dates without storing the column.
                    # Backfill only when this snapshot proves it describes the same record.
                    if (
                        previous["fingerprint"] == item.fingerprint
                        and previous["updated_at"] is None and item.updated_at is not None
                    ):
                        db.execute("UPDATE source_record SET updated_at=%s WHERE id=%s", (item.updated_at, item.record_id))
                        stats["backfilled_update_dates"] += 1
                        by_source["backfilled_update_dates"] += 1
                        changed = True
                    stats["duplicates"] += 1
                    by_source["duplicates"] += 1
                    continue
                card_id, origin, created = identify(db, item, previous)
                queued = write_record(db, item, card_id, origin, previous)
                if queued:
                    pending[item.record_id] = queued
                # Commit all candidate rows and embeddings together, even when processing in batches.
                if len(pending) >= 128:
                    write_embeddings(db, embedder, [row for batch in pending.values() for row in batch])
                    pending.clear()
                changed = True
                stats["added_cards"] += created
                if previous is None:
                    stats["accepted"] += 1
                    by_source["accepted"] += 1
                    if not created:
                        stats["duplicates"] += 1
                        by_source["duplicates"] += 1
                else:
                    stats["updated"] += 1
                    by_source["updated"] += 1
            write_embeddings(db, embedder, [row for batch in pending.values() for row in batch])
            record_health(db, health)
            if changed:
                db.execute("UPDATE index_state SET revision=revision+1")
                state = revision(db, embedder.version)
            report = {
                **stats, "run_id": run_id, "index_revision": state, "corpus": totals(db),
                "per_source": {source: dict(value) for source, value in per_source.items()},
                "latency_ms": round((time.monotonic() - started) * 1000),
                **(diagnostics or {}),
            }
            db.execute(
                "UPDATE ingestion_run SET status='completed',finished_at=now(),outcome=%s WHERE id=%s",
                (Jsonb(report), run_id),
            )
            return report
    except BaseException:
        with connect(dsn) as db:
            db.execute("UPDATE ingestion_run SET status='failed',finished_at=now() WHERE id=%s", (run_id,))
        raise
