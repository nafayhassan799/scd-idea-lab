"""Verify a hosted comparison against the M5 ledger and its producer traces.

The operator must supply an authentic, trusted read-only ledger snapshot and
trace export. Local files alone cannot prove who created or modified them.
"""

import hashlib
import json
import math
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from contracts.inference import HOSTED_MODEL, HostedResponse
from contracts.scouting import Scope
from jobs.scoring_model.evaluate import metrics
from jobs.scoring_model.human import load_reviews
from jobs.scoring_model.prompts import PROMPT_VERSIONS, messages, parse_output, rubrics
from jobs.scoring_model.train import check_split
from services.scoring_model.service import hosted_request


def verify_hosted(report: dict, dataset: Path, reviews: Path, ledger: Path, traces: Path) -> dict:
    """Recompute comparison metrics only from attributable, budgeted M5 calls."""
    rows = load_reviews(check_split(dataset, "test"), reviews)
    reference = {row.example_id: row for row in rows}
    model = report["models"]["hosted"]
    samples = model["measurements"]
    version = model["prompt_version"]
    if version not in PROMPT_VERSIONS or not isinstance(samples, list) or len(samples) != 60:
        raise ValueError("Hosted comparison requires all 60 measured cases and a known prompt.")
    ids = [sample["example_id"] for sample in samples]
    if len(set(ids)) != 60 or set(ids) != set(reference):
        raise ValueError("Hosted measurement IDs do not match the reviewed held-out split.")
    if not ledger.is_file() or not traces.is_file():
        raise ValueError("The M5 ledger and trace export are required.")
    observed = {}
    for line in traces.read_text(encoding="utf-8").splitlines():
        trace = json.loads(line)
        if trace.get("agent") != "tools" or trace.get("tool") != "hosted_inference":
            continue
        key = (trace["scope"]["kind"], trace["scope"]["id"], trace["request_id"])
        if key in observed:
            raise ValueError("Duplicate M5 trace for a hosted request.")
        observed[key] = trace
    results, seen = [], set()
    specifications = rubrics()
    with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        for sample in samples:
            row = reference[sample["example_id"]]
            scope = Scope.model_validate(sample["scope"])
            task = row.task.model_copy(update={"scope": scope})
            request = hosted_request(task, messages(task, specifications[task.dimension], version=version))
            key = (scope.kind, scope.id, request.request_id)
            if sample["request_id"] != request.request_id or key in seen:
                raise ValueError("Hosted request does not uniquely match its held-out task.")
            seen.add(key)
            fingerprint = hashlib.sha256(request.model_dump_json(exclude={"parent_step"}).encode()).hexdigest()
            attempt = db.execute(
                "SELECT a.*, b.approval, s.approval_id FROM inference_attempt a "
                "JOIN inference_budget b ON (a.kind=b.kind AND a.id=b.id) "
                "JOIN budgets s ON (a.kind=s.kind AND a.id=s.id) "
                "WHERE a.kind=? AND a.id=? AND a.request=?", key,
            ).fetchone()
            trace = observed.get(key)
            if (attempt is None or attempt["state"] != "succeeded" or not attempt["approval"]
                    or attempt["approval"] != attempt["approval_id"] or attempt["fingerprint"] != fingerprint
                    or trace is None or trace.get("status") != "succeeded" or trace.get("cache_hit") is not False
                    or trace.get("budget_status") != "reserved" or trace.get("model") != HOSTED_MODEL):
                raise ValueError("Hosted result lacks matching successful, approved M5 usage.")
            response = HostedResponse.model_validate_json(attempt["result"])
            latency = trace.get("latency_ms")
            timestamp = datetime.fromisoformat(trace["ts"])
            if (type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0
                    or timestamp.tzinfo is None or not attempt["created"] <= timestamp.timestamp() <= attempt["created"] + 300
                    or response.input_tokens is None or response.input_tokens <= 0
                    or response.output_tokens is None or response.output_tokens <= 0
                    or trace.get("tokens_in") != response.input_tokens
                    or trace.get("tokens_out") != response.output_tokens
                    or trace.get("accounted_usd_micros") != response.accounted_usd_micros
                    or attempt["tokens"] != response.input_tokens + response.output_tokens
                    or attempt["micros"] != response.accounted_usd_micros):
                raise ValueError("M5 trace and ledger usage disagree or are incomplete.")
            prediction = None
            valid_json = False
            citation_valid = None
            try:
                payload = json.loads(response.text)
                valid_json = True
                if isinstance(payload, dict) and isinstance(payload.get("evidence_ids"), list):
                    citation_valid = all(isinstance(item, str) and item in task.qualifying_ids
                                         for item in payload["evidence_ids"])
                prediction = parse_output(response.text, task, response.model)
            except (ValueError, TypeError):
                pass
            results.append({"example_id": row.example_id, "reference_score": row.target.score,
                            "reference_ids": row.target.evidence_ids,
                            "prediction": prediction.model_dump(mode="json") if prediction else None,
                            "json_valid": valid_json, "citation_valid": citation_valid,
                            "latency_ms": latency, "input_tokens": response.input_tokens,
                            "output_tokens": response.output_tokens})
    summary = metrics(results)
    summary["model_id"] = HOSTED_MODEL
    summary["accounted_usd_micros"] = sum(observed[key]["accounted_usd_micros"] for key in seen)
    summary.pop("external_cost_usd", None)
    return summary
