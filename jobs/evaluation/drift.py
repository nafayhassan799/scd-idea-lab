"""Versioned corpus and quality drift based on comparable, bounded observations."""

import hashlib
import json
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Annotated, Final, Literal

import httpx2
from pydantic import AwareDatetime, Field, model_validator

from contracts.trends import (
    AnalysisReport,
    AnalyticsManifest,
    AnalyticsRecord,
    AnalyticsState,
)
from contracts.verdict import Contract
from services.trends.client import AnalyticsClient

Count = Annotated[int, Field(ge=0)]
Severity = Literal["info", "warning", "critical"]
POLICY_ID: Final = "m13-drift-policy-v1"
PUBLIC_SOURCES = ("github", "hackernews", "npm")


class Sample(Contract):
    value: float = Field(ge=0)
    samples: Count
    cohort: str = Field(min_length=1)


class Snapshot(Contract):
    version: Literal["1"] = "1"
    id: str = Field(min_length=1)
    timestamp: AwareDatetime
    provenance: Literal["controlled_fixture", "live_corpus"]
    index_revision: str
    dataset_version: str | None = None
    model_version: str | None = None
    rubric_version: str | None = None
    card_digests: dict[str, str] = Field(default_factory=dict)
    counts: dict[str, Count] = Field(default_factory=dict)
    distributions: dict[str, dict[str, Count]] = Field(default_factory=dict)
    samples: dict[str, Sample] = Field(default_factory=dict)
    source_health: dict[str, Literal["fresh", "stale", "unavailable", "unknown"]] = Field(default_factory=dict)
    source_last_success: dict[str, AwareDatetime | None] = Field(default_factory=dict)
    distribution_cohorts: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def match_cards(self) -> "Snapshot":
        if self.card_digests and len(self.card_digests) != self.counts.get("cards"):
            raise ValueError("Card digests must cover the full canonical manifest.")
        return self


class Finding(Contract):
    metric: str
    severity: Severity
    reference: float | str | None = None
    current: float | str | None = None
    change: float | None = None
    reference_samples: int | None = None
    current_samples: int | None = None
    explanation: str
    follow_up: str


class Report(Contract):
    version: Literal["1"] = "1"
    policy: Literal["m13-drift-policy-v1"] = POLICY_ID
    run_id: str
    timestamp: AwareDatetime
    baseline_id: str
    snapshot_id: str
    index_revision: str
    baseline_index_revision: str
    dataset_version: str | None
    model_version: str | None
    rubric_version: str | None
    card_changes: dict[str, int] | None
    findings: list[Finding]
    limitations: list[str]


def total_variation(left: dict[str, int], right: dict[str, int]) -> float:
    a, b = sum(left.values()), sum(right.values())
    if not a or not b:
        raise ValueError("Both distributions must have observations.")
    return sum(abs(left.get(k, 0) / a - right.get(k, 0) / b) for k in left.keys() | right.keys()) / 2


def severity(delta: float, threshold: float, critical: float) -> Severity:
    return "critical" if delta >= critical else "warning" if delta >= threshold else "info"


def status_at(snapshot: Snapshot, source: str) -> str:
    status = snapshot.source_health.get(source, "unknown")
    last = snapshot.source_last_success.get(source)
    if status == "fresh" and last is not None and (snapshot.timestamp - last).total_seconds() >= 86400:
        return "stale"
    return status


def compare(reference: Snapshot, current: Snapshot, run_id: str) -> Report:
    if current.provenance != reference.provenance or current.timestamp < reference.timestamp:
        raise ValueError("Compare chronological snapshots with the same provenance.")
    findings = []
    changes = None
    if reference.card_digests and current.card_digests:
        old, new = reference.card_digests, current.card_digests
        changes = {"new": len(new.keys() - old.keys()), "removed": len(old.keys() - new.keys()),
                   "changed": sum(old[k] != new[k] for k in old.keys() & new.keys())}
    for metric in sorted(reference.counts.keys() | current.counts.keys()):
        before, after = reference.counts.get(metric), current.counts.get(metric)
        delta = (after - before) / before if before and after is not None else None
        level = severity(abs(delta), 0.20, 0.50) if delta is not None and before is not None and before >= 20 else "info"
        findings.append(Finding(metric=metric, severity=level, reference=before, current=after, change=delta,
                                explanation="Relative count change where a nonzero reference exists.",
                                follow_up="Check ingestion, source representation and classification before interpreting."))
    for source in sorted(reference.source_health.keys() | current.source_health.keys()):
        before_status, after_status = status_at(reference, source), status_at(current, source)
        findings.append(Finding(metric=f"freshness.{source}", severity="warning" if after_status in {"stale", "unavailable"}
                                else "info", reference=before_status, current=after_status,
                                explanation="Collection status and last successful retrieval at snapshot time.",
                                follow_up="Inspect the source connector, allowance and recent successful collection."))
    for metric in sorted(reference.distributions.keys() | current.distributions.keys()):
        before_distribution = reference.distributions.get(metric, {})
        after_distribution = current.distributions.get(metric, {})
        a, b = sum(before_distribution.values()), sum(after_distribution.values())
        minimum = 12 if metric == "trend_classifications" else 30
        same_cohort = reference.distribution_cohorts.get(metric) == current.distribution_cohorts.get(metric)
        divergence = total_variation(before_distribution, after_distribution) if min(a, b) >= minimum and same_cohort else None
        findings.append(Finding(
            metric=metric, severity=severity(divergence, 0.15, 0.30) if divergence is not None else "info",
            change=divergence, reference_samples=a, current_samples=b,
            explanation=("Total variation distance over observed categories." if divergence is not None
                         else "Small, missing or incomparable cohort; no statistical shift asserted."),
            follow_up="Inspect changes in collection, taxonomy, date windows or evaluated cohort.",
        ))
    for metric in sorted(reference.samples.keys() | current.samples.keys()):
        old_sample, new_sample = reference.samples.get(metric), current.samples.get(metric)
        comparable = (old_sample is not None and new_sample is not None and old_sample.cohort == new_sample.cohort
                      and min(old_sample.samples, new_sample.samples) >= 30)
        change = None
        threshold, critical = 0.10, 0.25
        if comparable and old_sample is not None and new_sample is not None:
            if metric.endswith(("_ms", "_usd")):
                change = ((new_sample.value - old_sample.value) / old_sample.value if old_sample.value > 0
                          else None)
                threshold, critical = 0.25, 0.50
            else:
                change = new_sample.value - old_sample.value
        findings.append(Finding(
            metric=metric, severity=severity(abs(change), threshold, critical) if change is not None else "info",
            reference=old_sample.value if old_sample else None, current=new_sample.value if new_sample else None,
            change=change, reference_samples=old_sample.samples if old_sample else None,
            current_samples=new_sample.samples if new_sample else None,
            explanation=("Comparable observed samples. Relative change for latency and cost; absolute otherwise."
                         if change is not None else "Missing or small sample, unmatched cohort or zero relative baseline."),
            follow_up="Replay the pinned evaluation cohort and inspect trace evidence before taking action.",
        ))
    return Report(
        run_id=run_id, timestamp=current.timestamp, baseline_id=reference.id, snapshot_id=current.id,
        index_revision=current.index_revision, baseline_index_revision=reference.index_revision,
        dataset_version=current.dataset_version, model_version=current.model_version, rubric_version=current.rubric_version,
        card_changes=changes, findings=findings,
        limitations=["Observed shifts may come from collection, outages, deduplication or configuration.",
                     "Incomplete trend windows and unknown observations are not treated as evidence of market change.",
                     "Card fingerprints cover the exported projection and evidence, excluding collection timestamps."],
    )


def fingerprints(records: list[AnalyticsRecord]) -> dict[str, str]:
    by_card: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for record in records:
        content = record.model_dump_json(exclude={"embedding", "fetched_at"})
        by_card[record.card_id].append((record.record_id, hashlib.sha256(content.encode()).hexdigest()))
    return {card: hashlib.sha256(json.dumps(sorted(parts)).encode()).hexdigest() for card, parts in sorted(by_card.items())}


def corpus_snapshot(snapshot_id: str, state: AnalyticsState, manifest: AnalyticsManifest,
                    records: list[AnalyticsRecord], m7: AnalysisReport | None = None) -> Snapshot:
    counts = {"cards": manifest.cards, "source_records": manifest.records}
    histograms: dict[str, dict[str, int]] = {"source_coverage": dict(Counter(str(row.source) for row in records))}
    samples = {}
    if manifest.records:
        for metric, value in {
            "duplicate_rate": (manifest.records - manifest.cards) / manifest.records,
            "publication_date_completeness": sum(row.published_at is not None for row in records) / manifest.records,
            "update_date_completeness": sum(row.updated_at is not None for row in records) / manifest.records,
        }.items():
            samples[metric] = Sample(value=value, samples=manifest.records, cohort="m6-export-v1")
    cohorts = {"source_coverage": "m6-export-v1"}
    if m7 and m7.index_revision == state.index_revision:
        counts.update(assigned=m7.assigned, unassigned=m7.unassigned, ambiguous=m7.ambiguous,
                      recurring_pains=m7.supported_pains, candidate_gaps=m7.candidate_gaps)
        histograms.update(niche_memberships=m7.niches,
                          trend_classifications={str(key): value for key, value in m7.classifications.items()})
        cohorts["niche_memberships"] = m7.taxonomy_version
        cohorts["trend_classifications"] = f"{m7.analysis_version}:{m7.taxonomy_version}:{m7.as_of:%Y-%m}"
    health = {source: "unknown" for source in PUBLIC_SOURCES}
    health.update({row.source: row.status for row in manifest.coverage})
    return Snapshot.model_validate({
        "id": snapshot_id, "timestamp": datetime.now(UTC), "provenance": "live_corpus",
        "index_revision": state.index_revision, "model_version": state.model_revision,
        "counts": counts, "card_digests": fingerprints(records), "distributions": histograms, "samples": samples,
        "source_health": health, "distribution_cohorts": cohorts,
        "source_last_success": {row.source: row.last_success for row in manifest.coverage},
    })


def capture(snapshot_id: str, analytics: AnalyticsClient, trends: httpx2.Client | None = None) -> Snapshot:
    state, manifest, records = analytics.snapshot(6000, time.monotonic() + 100)
    report = None
    if trends is not None:
        response = trends.get("/metrics")
        if response.status_code not in {409, 503}:
            raw = response.raise_for_status().json()
            report = AnalysisReport.model_validate({field: raw[field] for field in AnalysisReport.model_fields
                                                     if field in raw})
    if analytics.state() != state:
        raise ValueError("The index moved during drift capture; retry on a single revision.")
    return corpus_snapshot(snapshot_id, state, manifest, records, report)


def markdown(report: Report) -> str:
    lines = ["# Idea Lab drift report", "", f"Run `{report.run_id}` at {report.timestamp.isoformat()}.",
             f"Baseline `{report.baseline_id}`. Snapshot `{report.snapshot_id}`.",
             f"Index `{report.index_revision}`. Policy `{report.policy}`.", ""]
    if report.card_changes is not None:
        lines.append("Canonical cards " + ", ".join(f"{key} {value}" for key, value in report.card_changes.items()) + ".")
    lines += ["", "| Metric | Severity | Reference | Current | Change | Interpretation |",
              "| --- | --- | --- | --- | --- | --- |"]
    for row in report.findings:
        before = "—" if row.reference is None else str(row.reference)
        after = "—" if row.current is None else str(row.current)
        delta = f"{row.change:.3f}" if row.change is not None else "—"
        lines.append(f"| {row.metric} | {row.severity} | {before} | {after} | {delta} | {row.explanation} {row.follow_up} |")
    lines.extend(["", *(f"- {line}" for line in report.limitations)])
    return "\n".join(lines) + "\n"
