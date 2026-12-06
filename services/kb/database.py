"""Postgres connection and isolated knowledge index revision management."""

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import psycopg
from psycopg.rows import DictRow, dict_row


class Embedder(Protocol):
    version: str

    def encode(self, texts: Sequence[str]) -> list[list[float]]: ...


def connect(dsn: str | None = None) -> psycopg.Connection[DictRow]:
    return psycopg.connect(
        dsn or os.environ["KB_DATABASE_URL"], row_factory=dict_row, connect_timeout=3,
        options="-c search_path=knowledge,public -c statement_timeout=30000",
    )


def migrate(dsn: str | None, model: str) -> None:
    ddl = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with connect(dsn) as db:
        db.execute("SELECT pg_advisory_xact_lock(6606)")
        db.execute(ddl)
        db.execute("INSERT INTO index_state(model) VALUES (%s) ON CONFLICT DO NOTHING", (model,))
        revision(db, model)


def revision(db: psycopg.Connection[DictRow], model: str) -> str:
    row = db.execute("SELECT generation, revision, model FROM index_state WHERE singleton").fetchone()
    if row is None or row["model"] != model:
        raise ValueError("The persisted index belongs to a different embedding version. Use a new index.")
    return f"{row['generation']}:{row['revision']}"


def vector(values: list[float]) -> str:
    return "[" + ",".join(format(value, ".9g") for value in values) + "]"
