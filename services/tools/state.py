"""SQLite-backed limits and bounded source cache, shared by local M5 workers."""

import math
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from contracts.scouting import (
    BudgetRequest,
    BudgetStatus,
    FetchRequest,
    GitHubSearch,
    HackerNewsFeed,
    NpmSearch,
    Source,
    SourceBatch,
)
from services.source_api import SourceFailure
from services.tools.sources import Policy

SCHEMA = """
CREATE TABLE IF NOT EXISTS budgets (
    kind TEXT, id TEXT, pages INTEGER NOT NULL, steps INTEGER NOT NULL,
    approval_id TEXT, pages_used INTEGER NOT NULL DEFAULT 0,
    steps_used INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (kind, id)
);
CREATE TABLE IF NOT EXISTS reservations (source TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS reservations_by_source ON reservations (source, at);
CREATE TABLE IF NOT EXISTS embargo (source TEXT PRIMARY KEY, until REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, data TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS robots_policy (host TEXT PRIMARY KEY, checked_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS discussion_steps (
    kind TEXT NOT NULL, id TEXT NOT NULL, topic TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, id, topic)
);
"""
CACHE_CAPACITY = 512


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=2)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def ready(self) -> None:
        with self.transaction(write=True) as db:
            db.execute("SELECT 1 FROM budgets LIMIT 1").fetchone()

    def budget(self, body: BudgetRequest) -> BudgetStatus:
        key = (body.scope.kind, body.scope.id)
        with self.transaction(write=True) as db:
            row = db.execute("SELECT * FROM budgets WHERE kind=? AND id=?", key).fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO budgets (kind,id,pages,steps,approval_id) VALUES (?,?,?,?,?)",
                    (*key, body.pages, body.steps, body.approval_id),
                )
                return BudgetStatus(**body.model_dump(), pages_used=0, steps_used=0)
            previous = (row["pages"], row["steps"], row["approval_id"])
            requested = (body.pages, body.steps, body.approval_id)
            if requested != previous:
                if (
                    body.approval_id is None or row["approval_id"] is not None
                    or body.pages < row["pages"] or body.steps < row["steps"]
                ):
                    raise SourceFailure("budget_conflict")
                db.execute(
                    "UPDATE budgets SET pages=?, steps=?, approval_id=? WHERE kind=? AND id=?",
                    (*requested, *key),
                )
            return BudgetStatus(
                **body.model_dump(), pages_used=row["pages_used"], steps_used=row["steps_used"],
            )

    @staticmethod
    def _authorize(db: sqlite3.Connection, request: FetchRequest) -> sqlite3.Row:
        key = (request.scope.kind, request.scope.id)
        row = db.execute("SELECT * FROM budgets WHERE kind=? AND id=?", key).fetchone()
        if row is None:
            raise SourceFailure("budget_unregistered")
        discussion = request.operation in {"hn_comment", "github_issue"}
        explicit_deep = request.tier == "deep" or discussion
        large_batch = isinstance(request, (HackerNewsFeed, GitHubSearch, NpmSearch)) and request.limit > 5
        paged = (
            (request.operation in {"hn_show", "npm_search"} and request.offset > 0)
            or (request.operation == "github_search" and request.page > 1)
        )
        if (explicit_deep or large_batch or paged) and row["approval_id"] is None:
            raise SourceFailure("approval_required")
        return row

    def reserve_step(self, request: FetchRequest) -> None:
        key = (request.scope.kind, request.scope.id)
        with self.transaction(write=True) as db:
            budget = self._authorize(db, request)
            if budget["steps_used"] >= budget["steps"]:
                raise SourceFailure("budget_exhausted")
            if request.operation in {"hn_comment", "github_issue"}:
                topic_key = (*key, request.topic)
                row = db.execute(
                    "SELECT used FROM discussion_steps WHERE kind=? AND id=? AND topic=?", topic_key,
                ).fetchone()
                if row is not None and row["used"] >= 5:
                    raise SourceFailure("budget_exhausted")
                db.execute(
                    "INSERT INTO discussion_steps(kind,id,topic,used) VALUES (?,?,?,1) "
                    "ON CONFLICT(kind,id,topic) DO UPDATE SET used=used+1", topic_key,
                )
            db.execute("UPDATE budgets SET steps_used=steps_used+1 WHERE kind=? AND id=?", key)

    def reserve_page(self, request: FetchRequest, source: Source, policy: Policy, now: float) -> None:
        key = (request.scope.kind, request.scope.id)
        with self.transaction(write=True) as db:
            budget = self._authorize(db, request)
            if budget["pages_used"] >= budget["pages"]:
                raise SourceFailure("budget_exhausted")
            hold = db.execute("SELECT until FROM embargo WHERE source=?", (source,)).fetchone()
            if hold is not None and hold["until"] > now:
                raise SourceFailure("source_rate_limited", math.ceil(hold["until"] - now))
            db.execute("DELETE FROM reservations WHERE at<=?", (now - 3600,))
            recent = [
                row["at"] for row in db.execute(
                    "SELECT at FROM reservations WHERE source=? ORDER BY at", (source,),
                )
            ]
            minute = [at for at in recent if at > now - 60]
            next_at = now
            if recent:
                next_at = max(next_at, recent[-1] + policy.minimum_gap)
            if len(minute) >= policy.requests_per_minute:
                next_at = max(next_at, minute[-policy.requests_per_minute] + 60)
            if len(recent) >= policy.requests_per_hour:
                next_at = max(next_at, recent[-policy.requests_per_hour] + 3600)
            if next_at > now:
                raise SourceFailure("source_rate_limited", math.ceil(next_at - now))
            db.execute("INSERT INTO reservations VALUES (?,?)", (source, now))
            db.execute("UPDATE budgets SET pages_used=pages_used+1 WHERE kind=? AND id=?", key)

    def embargo(self, source: Source, until: float) -> None:
        with self.transaction(write=True) as db:
            db.execute(
                "INSERT INTO embargo VALUES (?,?) "
                "ON CONFLICT(source) DO UPDATE SET until=max(until,excluded.until)", (source, until),
            )

    def cached(self, key: str) -> tuple[SourceBatch, float] | None:
        with self.transaction() as db:
            row = db.execute("SELECT data, at FROM cache WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        return SourceBatch.model_validate_json(row["data"]), row["at"]

    def save(self, key: str, batch: SourceBatch, now: float) -> None:
        with self.transaction(write=True) as db:
            db.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)", (key, batch.model_dump_json(), now))
            db.execute(
                "DELETE FROM cache WHERE key IN "
                "(SELECT key FROM cache ORDER BY at DESC LIMIT -1 OFFSET ?)", (CACHE_CAPACITY,),
            )

    def robots_checked(self, host: str, now: float) -> bool:
        with self.transaction() as db:
            row = db.execute("SELECT checked_at FROM robots_policy WHERE host=?", (host,)).fetchone()
        return row is not None and now - row["checked_at"] < 3600

    def save_robots_check(self, host: str, now: float) -> None:
        with self.transaction(write=True) as db:
            db.execute("INSERT OR REPLACE INTO robots_policy VALUES (?,?)", (host, now))
