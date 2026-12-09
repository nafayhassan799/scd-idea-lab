"""Verify the private corpus-v2 scoring evidence before reporting it."""

import json
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from contracts.validation_scoring import BackendDecision
from contracts.verdict import Dimension
from jobs.scoring_model.artifacts import sha256
from jobs.scoring_model.prompts import parse_output, rubrics


@dataclass(frozen=True)
class CaseScope:
    dimension: Dimension
    rubric_version: str
    qualifying_ids: tuple[str, ...]


def case_scope(messages: list[dict], dimension: Dimension, version: str) -> CaseScope:
    if [message["role"] for message in messages] != ["system", "user", "assistant"]:
        raise ValueError("Unexpected corpus-v2 message roles.")
    if not messages[0]["content"].startswith(f"Score only {dimension.value} using {version}."):
        raise ValueError("The corpus-v2 case instruction disagrees with the pinned rubric.")
    body = json.loads(messages[1]["content"])
    ids = [item["evidence_id"] for item in body["evidence"]]
    # The original benchmark admitted every excerpt included in the case.
    qualifying = body.get("qualifying_ids", body.get("admissible_ids", ids))
    if (
        not isinstance(qualifying, list)
        or not all(isinstance(id_, str) for id_ in ids + qualifying)
        or len(ids) != len(set(ids))
        or len(qualifying) != len(set(qualifying))
        or not set(qualifying) <= set(ids)
        or ("qualifying_ids" in body and "admissible_ids" in body and body["admissible_ids"] != qualifying)
    ):
        raise ValueError("Invalid corpus-v2 evidence admission.")
    return CaseScope(dimension, version, tuple(qualifying))


def verified_prediction(run: dict, scope: CaseScope, model: str) -> BackendDecision | None:
    raw = run["raw"]
    json_valid = False
    prediction = None
    if raw is not None:
        if not isinstance(raw, str):
            raise ValueError("Expected raw UTF-8 generation text.")
        try:
            json.loads(raw)
        except json.JSONDecodeError:
            pass
        else:
            json_valid = True
            try:
                prediction = parse_output(raw, scope, model)
            except ValueError:
                pass
    if run["json_valid"] is not json_valid or run["prediction"] != (
        prediction.model_dump(mode="json") if prediction is not None else None
    ):
        raise ValueError("Saved prediction disagrees with the raw generation and scoring contract.")
    return prediction


def read_scoring(root: Path) -> dict:
    test = root / "test.jsonl"
    predictions = root / "tuned-v2.jsonl"
    manifest = json.loads((root / "manifest.json").read_bytes())
    review = json.loads((root / "held-out-hand-check-ledger.json").read_bytes())
    report = json.loads((root / "comparison.json").read_bytes())
    test_hash = sha256(test)
    if (
        manifest["dataset_version"] != "m10-corpus-v2"
        or report["dataset"] != "m10-corpus-v2"
        or manifest["file_sha256"]["test.jsonl"] != test_hash
        or report["test_sha256"] != test_hash
        or review["reconciled_test_sha256"] != test_hash
        or review["manual_comparison_attestation"]["reference_test_sha256"] != test_hash
        or report["tuned_v2_run_sha256"] != sha256(predictions)
    ):
        raise ValueError("Corpus-v2 scoring files have inconsistent dataset or prediction checksums.")

    cases = [json.loads(line) for line in test.read_bytes().splitlines()]
    runs = [json.loads(line) for line in predictions.read_bytes().splitlines()]
    refs = sorted((row for row in manifest["row_provenance"] if row["partition"] == "test"),
                  key=lambda row: row["line"])
    entries = sorted(review["assignments"], key=lambda row: row["test_line"])
    if (
        not len(cases) == len(runs) == len(refs) == len(entries) == 60
        or len({row["example_id"] for row in refs}) != 60
        or sum(row["reviewer"] == "Nafay" for row in entries) != 30
        or sum(row["reviewer"] == "Irtaza" for row in entries) != 30
    ):
        raise ValueError("Corpus-v2 requires 60 distinct cases and two 30-case review assignments.")

    specs = rubrics()
    errors = []
    valid = numeric = correct_abstentions = 0
    for line, (case, run, ref, entry) in enumerate(zip(cases, runs, refs, entries, strict=True), 1):
        messages = case["messages"]
        target = json.loads(messages[-1]["content"])
        if (
            ref["line"] != line or entry["test_line"] != line
            or not ref["example_id"] == entry["example_id"] == run["id"]
            or not ref["dimension"] == entry["dimension"] == run["dimension"]
            or entry.get("manual_comparison_reported") is not True
            or any(target[field] != entry[field] for field in ("score", "confidence", "evidence_ids"))
            or run["reference_score"] != target["score"] or run["reference_ids"] != target["evidence_ids"]
        ):
            raise ValueError(f"Corpus-v2 reference mismatch on test row {line}.")
        numeric += target["score"] is not None
        dimension = Dimension(ref["dimension"])
        try:
            scope = case_scope(messages, dimension, specs[dimension]["version"])
            prediction = verified_prediction(run, scope, report["model"])
        except ValueError as exc:
            raise ValueError(f"Corpus-v2 prediction mismatch on test row {line}.") from exc
        if prediction is None:
            continue
        valid += 1
        if target["score"] is None:
            correct_abstentions += prediction.score is None
        elif prediction.score is not None:
            errors.append(abs(prediction.score - target["score"]))

    calculated = {
        "cases": len(cases), "reference_scored": numeric, "reference_abstained": len(cases) - numeric,
        "valid_contract_and_citations": valid, "matched_numeric_pairs": len(errors),
        "mae_on_pairs": round(mean(errors), 4) if errors else None,
        "within_one_point": sum(error <= 1 for error in errors), "correct_abstentions": correct_abstentions,
    }
    if any(report["results"]["Corpus-v2 tuned"][key] != value for key, value in calculated.items()):
        raise ValueError("Corpus-v2 tuned benchmark metrics disagree with the prediction rows.")
    return {
        "dataset": report["dataset"],
        "reference": "student_reported_manual_comparison",
        "test_sha256": test_hash,
        "prediction_sha256": report["tuned_v2_run_sha256"],
        "models": {"corpus_v2_tuned": calculated},
    }
