"""Publish projected service events and live corpus drift to the application database."""

from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from contracts.agentops import CorpusDriftSummary
from contracts.producer_trace import ProducerTrace
from jobs.evaluation.drift import Report, Snapshot

MAX_INPUT_BYTES = 16 * 1024 * 1024


def read_input(path: Path) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Observation input exceeds 16 MiB.")
    return raw


def drift_summary(report: Report, snapshot: Snapshot) -> CorpusDriftSummary:
    if (
        snapshot.provenance != "live_corpus" or snapshot.id != report.snapshot_id
        or snapshot.timestamp != report.timestamp or snapshot.index_revision != report.index_revision
    ):
        raise ValueError("Publish a drift report with its matching live corpus snapshot.")
    return CorpusDriftSummary(
        run_id=report.run_id,
        observed_at=report.timestamp,
        index_revision=report.index_revision,
        baseline_index_revision=report.baseline_index_revision,
        warnings=sum(item.severity == "warning" for item in report.findings),
        critical=sum(item.severity == "critical" for item in report.findings),
    )


def publish(database: str, events: list[ProducerTrace], drift: CorpusDriftSummary | None) -> dict[str, int]:
    counts = {"steps_inserted": 0, "steps_skipped": 0, "drift_reports_inserted": 0}
    with psycopg.connect(database) as connection:
        for event in events:
            if event.scope.kind != "run":
                counts["steps_skipped"] += 1
                continue
            try:
                run_id = UUID(event.scope.id)
            except ValueError:
                counts["steps_skipped"] += 1
                continue
            row = connection.execute(
                "INSERT INTO agentops_producer_steps (run_id, step_id, occurred_at, event) "
                "SELECT id, %s, %s, %s FROM validation_runs WHERE id = %s "
                "ON CONFLICT (run_id, step_id) DO NOTHING",
                (event.step_id, event.ts, Jsonb(event.model_dump(mode="json", exclude_none=True)), run_id),
            )
            counts["steps_inserted"] += row.rowcount
            counts["steps_skipped"] += 1 - row.rowcount
        if drift is not None:
            row = connection.execute(
                "INSERT INTO agentops_drift_reports (run_id, observed_at, summary) VALUES (%s, %s, %s) "
                "ON CONFLICT (run_id) DO NOTHING",
                (drift.run_id, drift.observed_at, Jsonb(drift.model_dump(mode="json"))),
            )
            counts["drift_reports_inserted"] = row.rowcount
    return counts
