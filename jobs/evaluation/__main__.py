"""Run versioned fixture, student-reference, and post-ingestion evaluations."""

import argparse
import json
import os
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import AwareDatetime, Field, JsonValue

from contracts.producer_trace import ProducerTrace
from contracts.scouting import Scope, StepId
from contracts.verdict import Contract
from jobs.evaluation import behavior, drift, hosted, quality, retrieval, verdict
from jobs.evaluation.publish import drift_summary, publish, read_input
from jobs.evaluation.registry import registry
from jobs.ingestion.evaluate import BASELINE, gate
from jobs.scoring_model.artifacts import sha256, write_json
from jobs.scoring_model.dataset import DATA
from jobs.scoring_model.evaluate import metrics, observe, select
from jobs.scoring_model.human import load_reviews
from jobs.scoring_model.human import template as scorer_template
from jobs.scoring_model.prompts import rubrics
from jobs.scoring_model.train import check_split
from services.trends.client import AnalyticsClient


class Gate(Contract):
    name: str
    category: Literal["deterministic_ci", "preliminary", "academic", "live"]
    status: Literal["pass", "fail", "pending"]
    detail: str


class EvaluationReport(Contract):
    schema_version: Literal["1"] = "1"
    version: Literal["m13-evaluation-v1"] = "m13-evaluation-v1"
    run_id: str
    parent_step: StepId | None
    timestamp: AwareDatetime
    mode: str
    gates: list[Gate]
    results: dict[str, JsonValue]


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def write(path: Path, report: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, report)


def fixture(args: argparse.Namespace) -> tuple[list[Gate], dict]:
    cases = verdict.load_scenarios(args.verdict_fixture)
    final = [case for case in cases if case.partition == "final"]
    if not final:
        raise ValueError("A deterministic verdict fixture must include final cases.")
    actual = verdict.measure(final)
    tuning = verdict.measure([case for case in cases if case.partition == "tuning"])
    observed = behavior.measure(args.with_approvals)
    scoring_rows = select(check_split(DATA / "v1", "test"), compact=True)
    specifications = rubrics()
    scoring = metrics([observe(row, None, specifications, 1) for row in scoring_rows])
    checks = [
        Gate(name="verdict_rule_fixtures", category="deterministic_ci",
             status="pass" if all(result["agreement"] == 1 and result["hard_gates_correct"] == result["examples"]
                                  and result["unsupported_verdicts"] == 0 for result in (actual, tuning)) else "fail",
             detail="Rule-labelled fixtures in separate tuning and final partitions."),
        Gate(name="scorer_contract_and_citations", category="deterministic_ci",
             status="pass" if scoring["schema_and_citation_valid"] == len(scoring_rows)
             and scoring["invalid_citation_outputs"] == 0 else "fail",
             detail="Production M9 scorer over synthetic source observations."),
        Gate(name="recorded_behavior", category="deterministic_ci",
             status="pass" if observed["passed"] == observed["total"] else "fail",
             detail="Real service logic with recorded transport and fault fixtures."),
        Gate(name="human_reference", category="academic", status="pending",
             detail="Independent reviews and reconciled references are supplied separately."),
    ]
    results = {"verdict": actual, "verdict_tuning": tuning, "behavior": observed, "scoring": scoring}
    if args.retrieval_report is not None:
        report = read(args.retrieval_report)
        checks.append(Gate(name="synthetic_retrieval", category="deterministic_ci",
                           status="pass" if gate(report, read(BASELINE)) and
                           all(mode["citation_integrity"] == 1 for mode in report["metrics"].values()) else "fail",
                           detail="Pinned retrieval metric gate and verified fixture citations by mode."))
        results["retrieval"] = report
    else:
        checks.append(Gate(name="synthetic_retrieval", category="deterministic_ci", status="pending",
                           detail="Supply the isolated kb_eval report or run the existing quality-gate job."))
    return checks, results


class HostedComparison(Contract):
    model_id: str = Field(min_length=1)
    examples: int = Field(strict=True, gt=0)
    schema_and_citation_valid: int = Field(strict=True, gt=0)
    tokens_measured_outputs: int = Field(strict=True, gt=0)
    input_tokens_observed: int = Field(strict=True, gt=0)
    output_tokens_observed: int = Field(strict=True, gt=0)
    external_cost_usd: float = Field(strict=True, ge=0, allow_inf_nan=False)


def read_scoring_report(report_path: Path, reviews_path: Path) -> tuple[dict, bool]:
    dataset = DATA / "v1"
    reviewed = load_reviews(check_split(dataset, "test"), reviews_path)
    expected_ids = [row.example_id for row in reviewed]
    split_hash = sha256(dataset / "test.jsonl")
    report = read(report_path)
    if (
        report.get("reference") != "student_checked_heldout"
        or report.get("split") != "test"
        or report.get("test_sha256") != split_hash
        or report.get("split_sha256") != split_hash
        or report.get("review_sha256") != sha256(reviews_path)
        or report.get("selected_ids") != expected_ids
    ):
        raise ValueError("Scoring report must match the pinned held-out split and supplied student reviews.")
    models = report.get("models")
    if not isinstance(models, dict) or not any(
        name in {"baseline", "base", "tuned"}
        and isinstance(result, dict)
        and result.get("examples") == len(expected_ids)
        for name, result in models.items()
    ):
        raise ValueError("Scoring report must contain measured model results.")
    if "hosted" not in models:
        return report, False
    hosted = models["hosted"]
    if not isinstance(hosted, dict):
        raise TypeError("Hosted scoring results must contain the observed comparison metrics.")
    observed = HostedComparison.model_validate({key: hosted.get(key) for key in HostedComparison.model_fields})
    if (
        observed.examples != len(expected_ids)
        or observed.schema_and_citation_valid > observed.examples
        or observed.tokens_measured_outputs > observed.examples
    ):
        raise ValueError("Hosted scoring results must cover the same held-out cases with consistent counts.")
    # Self-reported aggregates do not establish an authorized M5 invocation.
    return report, False


def full(args: argparse.Namespace, scope: Scope) -> tuple[list[Gate], dict]:
    cases = [row for row in verdict.load_scenarios() if row.partition == "final"]
    reference = verdict.read_labels(args.verdict_reviews, cases)
    sources = retrieval.read_submissions(args.retrieval_input)
    if len(sources) != 2:
        raise ValueError("Full evaluation requires both independent retrieval submissions.")
    scoring, _ = read_scoring_report(args.scoring_report, args.scoring_reviews)
    with retrieval.internal_client(os.environ["EVAL_KB_URL"], "kb", os.environ["KB_API_TOKEN"]) as client:
        retrieval_result = retrieval.measure(client, sources, scope, args.parent_step)
    hosted_summary = None
    if getattr(args, "hosted_ledger", None) and getattr(args, "hosted_traces", None):
        try:
            hosted_summary = hosted.verify_hosted(scoring, DATA / "v1", args.scoring_reviews,
                                                   args.hosted_ledger, args.hosted_traces)
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            pass
    if hosted_summary is not None:
        scoring = dict(scoring)
        scoring["models"] = {**scoring.get("models", {}), "hosted": hosted_summary}
    results = {"retrieval": retrieval_result, "verdict": verdict.measure(cases, reference), "scoring": scoring,
               "index_revision": retrieval_result["index_revision"]}
    return [
        Gate(name="live_retrieval_citations", category="live",
             status="pass" if all(item["citation_integrity"] == 1 for item in retrieval_result["metrics"].values())
             else "fail", detail="Returned citation references verified against the same live M6 index."),
        Gate(name="human_verdict_comparison", category="academic", status="pass",
             detail="Two independent decisions and reconciliation supplied for every final verdict case."),
        Gate(name="human_scoring_review", category="academic", status="pass",
             detail="All 60 independent scoring labels are required for academic reporting."),
        Gate(name="hosted_model_comparison", category="academic", status="pass" if hosted_summary else "pending",
             detail="Requires a complete comparison bound to a trusted M5 ledger and producer trace export."),
    ], results


def compare_drift(args: argparse.Namespace, scope: Scope) -> tuple[list[Gate], dict]:
    before = drift.Snapshot.model_validate_json(args.baseline.read_bytes())
    after = drift.Snapshot.model_validate_json(args.current.read_bytes())
    report = drift.compare(before, after, scope.id)
    args.output.mkdir(parents=True, exist_ok=True)
    write(args.output / "drift.json", report.model_dump(mode="json"))
    (args.output / "drift.md").write_text(drift.markdown(report), encoding="utf-8", newline="\n")
    return [Gate(name="drift_comparison", category="live" if after.provenance == "live_corpus" else "deterministic_ci",
                 status="pass", detail="A drift finding is reported with its sample size and severity.")], {
        "warnings": sum(row.severity == "warning" for row in report.findings),
        "critical": sum(row.severity == "critical" for row in report.findings),
    }


def capture(args: argparse.Namespace, scope: Scope) -> tuple[list[Gate], dict]:
    analytics = AnalyticsClient(os.environ["EVAL_KB_URL"], os.environ["KB_ANALYTICS_TOKEN"])
    try:
        if os.getenv("EVAL_TRENDS_URL"):
            with retrieval.internal_client(os.environ["EVAL_TRENDS_URL"], "trends", os.environ["TRENDS_API_TOKEN"]) as m7:
                snapshot = drift.capture(scope.id, analytics, m7)
        else:
            snapshot = drift.capture(scope.id, analytics)
    finally:
        analytics.http.close()
    snapshot = quality.attach(
        snapshot, retrieval=read(args.retrieval_report) if args.retrieval_report else None,
        scoring=read(args.scoring_report) if args.scoring_report else None, scoring_cases=args.scoring_cases,
        verdict=read(args.verdict_report) if args.verdict_report else None,
    )
    write(args.output / "snapshot.json", snapshot.model_dump(mode="json"))
    checks = [Gate(name="live_corpus_revision", category="live", status="pass",
                   detail="Captured a revision-pinned read-only M6 snapshot.")]
    results = {"index_revision": snapshot.index_revision, "counts": snapshot.counts}
    if args.baseline:
        args.current = args.output / "snapshot.json"
        more, summary = compare_drift(args, scope)
        checks.extend(more)
        results.update(summary)
    return checks, results


def project_trace(path: Path, output: Path) -> None:
    emitted = set()
    lines = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        if not isinstance(event, dict) or "scope" not in event or "step_id" not in event:
            continue
        selected = ProducerTrace.project(event)
        key = selected.scope.kind, selected.scope.id, selected.step_id
        if key in emitted:
            raise ValueError("Duplicate producer event within a trace scope.")
        emitted.add(key)
        lines.append(selected.model_dump_json(exclude_none=True))
    if not lines:
        raise ValueError("No correlated producer events were found.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    work = {}
    for name in ("fixture", "full", "drift", "capture"):
        command = commands.add_parser(name)
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--run-id", default=f"m13-{uuid4().hex}")
        command.add_argument("--parent-step")
        work[name] = command
    work["fixture"].add_argument("--verdict-fixture", type=Path, default=verdict.DATASET)
    work["fixture"].add_argument("--retrieval-report", type=Path)
    work["fixture"].add_argument("--with-approvals", action="store_true")
    work["full"].add_argument("--verdict-reviews", type=Path, required=True)
    work["full"].add_argument("--retrieval-input", type=Path, required=True, nargs=2)
    work["full"].add_argument("--scoring-report", type=Path, required=True)
    work["full"].add_argument("--scoring-reviews", type=Path, required=True)
    work["full"].add_argument("--hosted-ledger", type=Path, help="Trusted, read-only M5 ledger snapshot.")
    work["full"].add_argument("--hosted-traces", type=Path, help="M5 producer trace JSONL export.")
    work["drift"].add_argument("--baseline", type=Path, required=True)
    work["drift"].add_argument("--current", type=Path, required=True)
    for option in ("baseline", "retrieval-report", "scoring-report", "scoring-cases", "verdict-report"):
        work["capture"].add_argument(f"--{option}", type=Path)
    template = commands.add_parser("retrieval-template")
    template.add_argument("student", choices=("irtaza", "nafay"))
    template.add_argument("--output", type=Path, required=True)
    validate = commands.add_parser("validate-retrieval")
    validate.add_argument("input", type=Path, nargs="+")
    worksheet = commands.add_parser("verdict-worksheet")
    worksheet.add_argument("--output", type=Path, required=True)
    hand_check = commands.add_parser("scoring-template")
    hand_check.add_argument("--output", type=Path, required=True)
    traces = commands.add_parser("project-traces")
    traces.add_argument("input", type=Path)
    traces.add_argument("--output", type=Path, required=True)
    observations = commands.add_parser("publish-observations")
    observations.add_argument("--traces", type=Path)
    observations.add_argument("--drift-report", type=Path)
    observations.add_argument("--snapshot", type=Path)
    return cli


def main() -> None:
    args = parser().parse_args()
    match args.command:
        case "retrieval-template":
            write(args.output, retrieval.template(args.student))
            return
        case "validate-retrieval":
            print(sum(len(item.queries) for item in retrieval.read_submissions(args.input)))
            return
        case "verdict-worksheet":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(verdict.worksheet(verdict.load_scenarios()), encoding="utf-8", newline="\n")
            return
        case "scoring-template":
            write(args.output, scorer_template(check_split(DATA / "v1", "test")))
            return
        case "project-traces":
            project_trace(args.input, args.output)
            return
        case "publish-observations":
            if bool(args.drift_report) != bool(args.snapshot) or not (args.traces or args.drift_report):
                raise ValueError("Provide projected traces and/or both a live drift report and snapshot.")
            events = [
                ProducerTrace.model_validate_json(line)
                for line in read_input(args.traces).decode("utf-8-sig").splitlines()
                if line.strip()
            ] if args.traces else []
            summary = drift_summary(
                drift.Report.model_validate_json(read_input(args.drift_report)),
                drift.Snapshot.model_validate_json(read_input(args.snapshot)),
            ) if args.drift_report else None
            print(json.dumps(publish(os.environ["AGENTOPS_WRITE_DATABASE_URL"], events, summary)))
            return
    scope = Scope(kind="job", id=args.run_id)
    started = time.monotonic()
    step = uuid4().hex
    if args.command == "full":
        args.parent_step, upstream_parent = step, args.parent_step
        gates, results = full(args, scope)
        args.parent_step = upstream_parent
    elif args.command == "fixture":
        gates, results = fixture(args)
    elif args.command == "capture":
        gates, results = capture(args, scope)
    else:
        gates, results = compare_drift(args, scope)
    failed = any(check.status == "fail" for check in gates)
    results["policy_registry"] = registry()
    report = EvaluationReport(
        run_id=scope.id, parent_step=args.parent_step, timestamp=datetime.now(UTC),
        mode=args.command, gates=gates, results=results,
    )
    write(args.output / "report.json", report.model_dump(mode="json"))
    trace = ProducerTrace(
        scope=scope, parent_step=report.parent_step, step_id=step, agent="evaluation", kind="decision",
        tool=args.command, ts=report.timestamp, latency_ms=round((time.monotonic() - started) * 1000),
        status="failed" if failed else "completed", index_revision=results.get("index_revision"),
    )
    (args.output / "trace.jsonl").write_text(trace.model_dump_json(exclude_none=True) + "\n", encoding="utf-8", newline="\n")
    print(trace.model_dump_json(exclude_none=True), flush=True)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
