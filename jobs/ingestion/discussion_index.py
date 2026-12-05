"""Index separately typed discussions against existing canonical product families."""

import hashlib
import json
from collections.abc import Sequence
from urllib.parse import urlsplit

from contracts.discussion import DiscussionEvidence
from jobs.ingestion.normalize import stable_id, words
from services.kb.database import Embedder, connect, migrate, revision, vector
from services.tools.discussion_allowlist import GITHUB_KEY
from services.tools.discussions import independent_id
from services.tools.sources import clean


def validate(item: DiscussionEvidence) -> None:
    title, bad_title = clean(item.title, 300)
    quote, bad_quote = clean(item.quote, 4000)
    if (bad_title or bad_quote or title != item.title or quote != item.quote
            or independent_id(item.reviewed_origin) != item.independent_source_id):
        raise ValueError("Discussion text or independence identity failed validation.")
    url = urlsplit(str(item.url))
    if item.kind == "github_issue":
        expected = "https://github.com/" + item.native_id.replace("#", "/issues/")
        valid = (GITHUB_KEY.fullmatch(item.native_id) is not None
                 and item.record_id == "github:issue:" + item.native_id
                 and str(item.url).casefold() == expected.casefold())
    else:
        valid = (item.native_id.isdecimal() and item.record_id == "hackernews:comment:" + item.native_id
                 and url.scheme == "https" and url.netloc == "news.ycombinator.com"
                 and url.path == "/item" and url.query == "id=" + item.native_id and not url.fragment)
    if not valid:
        raise ValueError("Discussion source identity and citation URL disagree.")


def index_discussions(dsn: str | None, embedder: Embedder,
                      records: Sequence[tuple[DiscussionEvidence, str]]) -> tuple[str, int]:
    """Attach observations to existing canonical families; replay is revision-stable."""
    if len(records) > 100 or len({item.record_id for item, _ in records}) != len(records):
        raise ValueError("The discussion batch is too large or contains duplicate identities.")
    for item, _ in records:
        validate(item)
    embeddings = embedder.encode([item.title + "\n" + item.quote for item, _ in records]) if records else []
    if len(embeddings) != len(records) or any(len(values) != 384 for values in embeddings):
        raise ValueError("Embedding batch has an unexpected shape.")
    migrate(dsn, embedder.version)
    changed = 0
    with connect(dsn) as db:
        db.execute("SELECT pg_advisory_xact_lock(6606)")
        revision(db, embedder.version)
        for (item, requested_card), embedding in zip(records, embeddings, strict=True):
            card = db.execute(
                "SELECT coalesce((SELECT current_id FROM card_alias WHERE old_id=%s),%s) AS id",
                (requested_card, requested_card),
            ).fetchone()
            assert card is not None
            card_id = card["id"]
            if not db.execute("SELECT 1 FROM source_record WHERE card_id=%s LIMIT 1", (card_id,)).fetchone():
                raise ValueError("Discussion evidence must attach to an existing canonical product family.")
            count = db.execute(
                "SELECT count(*) AS n FROM discussion_evidence WHERE card_id=%s AND record_id<>%s",
                (card_id, item.record_id),
            ).fetchone()
            if count is None or count["n"] >= 128:
                raise ValueError("The canonical family has reached its discussion evidence limit.")
            statement = stable_id("statement", " ".join(words(item.quote)))
            products = db.execute("SELECT independent_id FROM source_record WHERE statement=%s", (statement,)).fetchall()
            prior = db.execute("SELECT independent_id FROM discussion_evidence WHERE statement=%s", (statement,)).fetchall()
            origin = (min(row["independent_id"] for row in products) if products
                      else min([item.independent_source_id, *(row["independent_id"] for row in prior)]))
            if prior:
                updated = db.execute(
                    "UPDATE discussion_evidence SET independent_id=%s WHERE statement=%s AND independent_id<>%s",
                    (origin, statement, origin),
                )
                changed += updated.rowcount
            evidence_id = stable_id("ev", item.record_id + "\n" + item.quote)
            facts = item.model_dump(mode="json", exclude={"fetched_at", "independent_source_id"})
            fingerprint = hashlib.sha256(json.dumps(facts, sort_keys=True).encode("utf-8")).hexdigest()
            row = db.execute(
                """
                INSERT INTO discussion_evidence
                  (id,record_id,card_id,platform,name,quote,url,topic,independent_id,statement,fingerprint,
                   published_at,updated_at,fetched_at,embedding)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)
                ON CONFLICT(record_id) DO UPDATE SET id=excluded.id,card_id=excluded.card_id,
                  platform=excluded.platform,name=excluded.name,quote=excluded.quote,url=excluded.url,
                  topic=excluded.topic,independent_id=excluded.independent_id,statement=excluded.statement,
                  fingerprint=excluded.fingerprint,published_at=excluded.published_at,updated_at=excluded.updated_at,
                  fetched_at=excluded.fetched_at,embedding=excluded.embedding
                WHERE discussion_evidence.fingerprint IS DISTINCT FROM excluded.fingerprint
                   OR discussion_evidence.independent_id IS DISTINCT FROM excluded.independent_id
                   OR discussion_evidence.card_id IS DISTINCT FROM excluded.card_id
                RETURNING id
                """,
                (evidence_id, item.record_id, card_id, item.source, item.title, item.quote, str(item.url),
                 item.topic, origin, statement, fingerprint, item.published_at, item.updated_at, item.fetched_at,
                 vector(embedding)),
            ).fetchone()
            changed += int(row is not None)
        if changed:
            db.execute("UPDATE index_state SET revision=revision+1 WHERE singleton")
        return revision(db, embedder.version), changed
