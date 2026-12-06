"""Compare all retrieval modes on a fixed synthetic fixture using the real model."""

import argparse
import hashlib
import json
import math
import os
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from contracts.knowledge import SearchMode, SearchRequest
from contracts.scouting import PublicRecord, Scope
from jobs.ingestion.index import ingest
from services.kb.database import connect
from services.kb.embeddings import MiniLM
from services.kb.search import RETRIEVAL_VERSION, SearchIndex

FIXTURE = Path(__file__).parents[2] / "tests" / "fixtures" / "retrieval-v1.json"
BASELINE = FIXTURE.with_name("retrieval-baseline-v1.json")
MODES: tuple[SearchMode, ...] = ("keyword", "vector", "hybrid")
K = 5


def score(ranked: list[str], relevance: dict[str, int], k: int = K) -> dict[str, float]:
    ratings = [relevance.get(record, 0) for record in ranked[:k]]
    ideal_ratings = sorted(relevance.values(), reverse=True)[:k]
    dcg = sum((2**value - 1) / math.log2(index + 2) for index, value in enumerate(ratings))
    ideal = sum((2**value - 1) / math.log2(index + 2) for index, value in enumerate(ideal_ratings))
    matches = sum(value > 0 for value in ratings)
    relevant = sum(value > 0 for value in relevance.values())
    return {
        "ndcg_at_5": dcg / ideal if ideal else 0.0,
        "recall_at_5": matches / relevant if relevant else 0.0,
        "precision_at_5": matches / k,
        "mrr_at_5": next((1 / rank for rank, value in enumerate(ratings, 1) if value > 0), 0.0),
    }


def fixture_records(documents: list[dict[str, Any]]) -> list[PublicRecord]:
    date = datetime(2026, 1, 1, tzinfo=UTC)
    return [PublicRecord.model_validate({
        "source": "github", "record_id": f"github:{item['id']}", "native_id": str(item["id"]),
        "title": f"synthetic-fixtures/{item['name']}", "text": item["text"],
        "url": f"https://github.com/synthetic-fixtures/{item['key']}", "fetched_at": date,
        "content_sha256": hashlib.sha256(item["text"].encode()).hexdigest(),
    }) for item in documents]


def evaluate(dsn: str, fixture: Path = FIXTURE) -> dict[str, Any]:
    with connect(dsn) as db:
        database = db.execute("SELECT current_database() AS name").fetchone()
        if database is None or database["name"] != "kb_eval":
            raise ValueError("Use the dedicated kb_eval database to evaluate retrieval.")
    spec = json.loads(fixture.read_bytes())
    content = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(content).hexdigest()
    records = fixture_records(spec["documents"])
    model = MiniLM()
    result = ingest(dsn, model, records, digest)
    with connect(dsn) as db:
        indexed = {row["id"] for row in db.execute("SELECT id FROM source_record").fetchall()}
    if indexed != {record.record_id for record in records}:
        raise ValueError("Evaluation database contains records outside the fixed fixture.")
    names = {record.record_id: item["key"] for record, item in zip(records, spec["documents"], strict=True)}
    index = SearchIndex(dsn, model)
    outputs = {}
    for mode in MODES:
        metrics = []
        latencies = []
        diversity = []
        verified = checked = 0
        for item in spec["queries"]:
            started = time.perf_counter()
            _, hits = index.query(SearchRequest(
                scope=Scope(kind="job", id="retrieval-fixture"), query=item["query"], mode=mode, limit=K,
            ))
            latencies.append((time.perf_counter() - started) * 1000)
            metrics.append(score([names[hit.record_id] for hit in hits], item["relevance"]))
            diversity.append(len({hit.evidence.source for hit in hits}))
            for hit in hits:
                citation = index.evidence(hit.evidence.evidence_id)
                verified += citation is not None and citation.evidence == hit.evidence
                checked += 1
        outputs[mode] = {
            **{metric: round(statistics.mean(row[metric] for row in metrics), 6) for metric in metrics[0]},
            "median_latency_ms": round(statistics.median(latencies), 2),
            "mean_source_diversity": round(statistics.mean(diversity), 4),
            "citations_checked": checked, "citations_verified": verified,
            "citation_integrity": verified / checked if checked else None,
        }
    return {
        "fixture_sha256": digest, "model_revision": model.version,
        "retrieval_version": RETRIEVAL_VERSION, "queries": len(spec["queries"]),
        "cards": result["corpus"]["cards"], "provenance": spec["provenance"], "metrics": outputs,
    }


def gate(report: dict[str, Any], baseline: dict[str, Any]) -> bool:
    return (
        report["fixture_sha256"] == baseline["fixture_sha256"]
        and report["model_revision"] == baseline["model_revision"]
        and report["retrieval_version"] == baseline["retrieval_version"]
        and report["queries"] == baseline["queries"]
        and all(report["metrics"][mode]["ndcg_at_5"] >= value for mode, value in baseline["ndcg_at_5"].items())
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    report = evaluate(os.environ["KB_EVAL_DATABASE_URL"], args.fixture)
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.gate and not gate(report, json.loads(BASELINE.read_text(encoding="utf-8"))):
        raise SystemExit("Retrieval quality fell below the versioned fixture baseline.")


if __name__ == "__main__":
    main()
