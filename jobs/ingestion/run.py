"""Replay a local M4 snapshot atomically into the persistent knowledge index."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter

from contracts.producer_trace import ProducerTrace
from contracts.scouting import Scope, ScoutRequest, ScoutResponse, Source, StepId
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
    parser.add_argument("--scope-id", help="Optional existing evaluation/capture job ID.")
    parser.add_argument("--parent-step")
    args = parser.parse_args()
    scope = Scope(kind="job", id=args.scope_id) if args.scope_id else None
    parent = TypeAdapter(StepId).validate_python(args.parent_step) if args.parent_step else None
    report = run(args.snapshot)
    event = ProducerTrace(
        scope=scope or Scope(kind="job", id=report["run_id"]), parent_step=parent,
        step_id=report["run_id"], agent="ingestion", kind="decision", tool="snapshot_index",
        status="partial" if report["source_errors"] else "completed", index_revision=report["index_revision"],
        latency_ms=report["latency_ms"], evidence_count=report["corpus"]["cards"], ts=datetime.now(UTC),
    )
    print(event.model_dump_json(exclude_none=True), file=sys.stderr)
    print(json.dumps(report, sort_keys=True))
