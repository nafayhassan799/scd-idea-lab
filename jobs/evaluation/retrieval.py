"""Validate independent retrieval judgments and score the read-only M6 API."""

import hashlib
import json
import statistics
import time
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote, urlsplit

import httpx2
from pydantic import Field, model_validator

from contracts.knowledge import SearchHit, SearchRequest, SearchResponse
from contracts.scouting import Scope
from contracts.verdict import Contract
from jobs.ingestion.evaluate import MODES, K, score


class Relevance(Contract):
    card_id: str = Field(min_length=1, max_length=200)
    evidence_id: str = Field(min_length=1, max_length=200)
    grade: Annotated[int, Field(strict=True, ge=0, le=3)]
    reason: str = Field(min_length=1)


class Query(Contract):
    query_id: str = Field(min_length=1, max_length=40)
    query: str = Field(min_length=2, max_length=500)
    topic: str = Field(min_length=1, max_length=120)
    judgments: list[Relevance] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_cards(self) -> "Query":
        if len({row.card_id for row in self.judgments}) != len(self.judgments):
            raise ValueError("Judge each canonical card at most once.")
        if not any(row.grade for row in self.judgments):
            raise ValueError("Supply at least one known relevant card for recall.")
        return self


class Submission(Contract):
    schema_version: Literal["1"]
    student: Literal["irtaza", "nafay"]
    declared_independent: Literal[True]
    index_revision: str = Field(min_length=1)
    queries: list[Query] = Field(min_length=10, max_length=10)

    @model_validator(mode="after")
    def distinct(self) -> "Submission":
        if len({row.query_id for row in self.queries}) != 10 or len({canonical(row.query) for row in self.queries}) != 10:
            raise ValueError("Each student must submit ten distinct query IDs and texts.")
        return self


def canonical(value: str) -> str:
    return " ".join(value.casefold().split())


def read_submissions(paths: list[Path]) -> list[Submission]:
    found = [Submission.model_validate_json(path.read_bytes()) for path in paths]
    if len({item.student for item in found}) != len(found):
        raise ValueError("Provide at most one submission per student.")
    if len({item.index_revision for item in found}) != 1:
        raise ValueError("Both submissions must use the same corpus revision.")
    rows = [row for item in found for row in item.queries]
    if len({canonical(row.query) for row in rows}) != len(rows):
        raise ValueError("Students' query texts must be independent and distinct.")
    return found


def internal_client(url: str, service: str, token: str) -> httpx2.Client:
    parsed = urlsplit(url)
    if (
        not token or parsed.scheme != "http" or parsed.hostname not in {service, "127.0.0.1"}
        or parsed.username is not None or parsed.password is not None
        or parsed.path not in {"", "/"} or parsed.query or parsed.fragment
    ):
        raise ValueError("Use the named internal service or a local loopback with its own credential.")
    return httpx2.Client(base_url=url, headers={"Authorization": "Bearer " + token}, timeout=7,
                         follow_redirects=False, trust_env=False)


def validate_reference(client: httpx2.Client, items: list[Submission]) -> None:
    for item in items:
        for row in item.queries:
            for rating in row.judgments:
                citation = SearchHit.model_validate_json(
                    client.get("/evidence/" + quote(rating.evidence_id, safe="")).raise_for_status().content,
                )
                if citation.evidence.card_id != rating.card_id:
                    raise ValueError(f"Judgment citation points to a different card in {row.query_id}.")


def measure(client: httpx2.Client, submissions: list[Submission], scope: Scope, parent: str | None = None) -> dict:
    expected = submissions[0].index_revision
    rows = [(item.student, row) for item in submissions for row in item.queries]
    validate_reference(client, submissions)
    outputs = {}
    for mode in MODES:
        results: list[dict[str, Any]] = []
        for owner, row in rows:
            request = SearchRequest(scope=scope, parent_step=parent, query=row.query, mode=mode, limit=15)
            started = time.perf_counter()
            result = SearchResponse.model_validate_json(
                client.post("/search", json=request.model_dump(mode="json")).raise_for_status().content,
            )
            elapsed = (time.perf_counter() - started) * 1000
            if result.index_revision != expected:
                raise ValueError("M6 index changed or differs from the students' reference.")
            by_card: dict[str, SearchHit] = {}
            for hit in result.hits:
                by_card.setdefault(hit.evidence.card_id, hit)
            selected = list(by_card.values())[:K]
            supported = 0
            for hit in selected:
                response = client.get("/evidence/" + quote(hit.evidence.evidence_id, safe=""))
                if response.status_code == 404:
                    continue
                citation = SearchHit.model_validate_json(response.raise_for_status().content)
                supported += citation.evidence == hit.evidence
            results.append({
                **score(list(by_card)[:K], {rating.card_id: rating.grade for rating in row.judgments}),
                "student": owner, "query_id": row.query_id, "latency_ms": round(elapsed, 2),
                "citations_checked": len(selected), "citations_verified": supported,
                "source_diversity": len({hit.evidence.source for hit in selected}),
                "independent_origins": len({hit.evidence.independent_source_id for hit in selected}),
                "cache_hit": result.cache_hit,
            })
        checked = sum(item["citations_checked"] for item in results)
        verified = sum(item["citations_verified"] for item in results)
        outputs[mode] = {
            **{metric: round(statistics.mean(item[metric] for item in results), 6)
               for metric in ("precision_at_5", "recall_at_5", "ndcg_at_5", "mrr_at_5")},
            "median_latency_ms": round(statistics.median(item["latency_ms"] for item in results), 2),
            "citation_integrity": verified / checked if checked else None,
            "citations_checked": checked, "citations_verified": verified,
            "mean_source_diversity": round(statistics.mean(item["source_diversity"] for item in results), 4),
            "queries": results,
        }
    fingerprint = hashlib.sha256(json.dumps([item.model_dump(mode="json") for item in submissions],
                                           sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"provenance": "student_submitted_live_retrieval", "queries": len(rows), "index_revision": expected,
            "reference_sha256": fingerprint, "metrics": outputs}


def template(student: str) -> dict:
    if student not in {"irtaza", "nafay"}:
        raise ValueError("Use irtaza or nafay as the student.")
    return {"schema_version": "1", "student": student, "declared_independent": False, "index_revision": "",
            "queries": [{"query_id": f"{student}-{i:02}", "query": "", "topic": "",
                         "judgments": [{"card_id": "", "evidence_id": "", "grade": None, "reason": ""}]}
                        for i in range(1, 11)]}
