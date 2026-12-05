"""Replay a local M4 snapshot atomically into the persistent knowledge index."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from contracts.scouting import ScoutRequest, ScoutResponse, Source
from jobs.ingestion.collect import plan
from jobs.ingestion.index import ingest
from jobs.ingestion.normalize import matches_query
from services.kb.embeddings import MiniLM


def run(snapshot: Path) -> dict:
    raw = snapshot.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    captured = datetime.fromtimestamp(snapshot.stat().st_mtime, UTC)
    health: list[tuple[Source, str, datetime, str | None]] = []
    invalid = 0
    upstream_dropped = 0
    outages = 0
    fetched: Counter[Source] = Counter()
    irrelevant: Counter[Source] = Counter()
    plan_by_batch: dict[str, dict[str, ScoutRequest]] = {}
    records = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
            response = ScoutResponse.model_validate(entry["response"])
            if "request" in entry:
                request = ScoutRequest.model_validate(entry["request"])
            else:
                batch = entry["batch"]
                if batch not in plan_by_batch:
                    plan_by_batch[batch] = dict(plan(batch))
                request = plan_by_batch[batch][entry["key"]]
            if response.scope != request.scope:
                raise ValueError("Snapshot scope mismatch.")
        except (ValueError, TypeError, KeyError):
            invalid += 1
            continue
        for source in response.sources:
            for record in source.records:
                fetched[source.source] += 1
                if record.source != source.source:
                    invalid += 1
                elif matches_query(record, request.query):
                    records.append(record)
                else:
                    irrelevant[source.source] += 1
            upstream_dropped += source.dropped_count
            outages += len(source.errors)
            health.append((
                source.source, source.status, source.fetched_at or captured,
                source.errors[0].code if source.errors else None,
            ))
    return ingest(None, MiniLM(), records, digest, health, diagnostics={
        "snapshot_sha256": digest, "invalid_input": invalid,
        "collection_fetched": dict(fetched), "relevance_rejected": dict(irrelevant),
        "upstream_dropped": upstream_dropped, "source_errors": outages,
        "observed_sources": len({row[0] for row in health}),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.snapshot)
    print(json.dumps({
        "schema_version": "1", "scope": {"kind": "job", "id": report["run_id"]},
        "parent_step": None, "step_id": report["run_id"], "agent": "ingestion",
        "kind": "decision", "tool": "snapshot_index", "status": "completed",
        "snapshot_sha256": report["snapshot_sha256"], "index_revision": report["index_revision"],
        "latency_ms": report["latency_ms"], "added_cards": report["added_cards"],
        "source_errors": report["source_errors"], "ts": datetime.now(UTC).isoformat(),
    }), file=sys.stderr)
    print(json.dumps(report, sort_keys=True))
