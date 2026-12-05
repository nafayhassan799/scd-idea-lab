"""Evaluate baseline and local M10 models on fixed held-out examples."""

import argparse
import asyncio
import gc
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from contracts.knowledge import SearchHit
from contracts.validation_scoring import (
    WORKER_DIMENSIONS,
    BackendDecision,
    ValidationRequest,
)
from contracts.verdict import ScoredDimension
from jobs.scoring_model.artifacts import sha256, write_json
from jobs.scoring_model.dataset import Example
from jobs.scoring_model.human import load_reviews
from jobs.scoring_model.prompts import messages, parse_output, rubrics
from jobs.scoring_model.quality import check
from jobs.scoring_model.train import check_split
from services.scoring_model.engine import LocalEngine
from services.validation_scorers.evidence import Observation
from services.validation_scorers.model import DeterministicRubric
from services.validation_scorers.runner import Runner


def select(rows: list[Example], compact: bool, *, diverse: bool = False) -> list[Example]:
    if not compact:
        return rows
    if diverse:
        chosen, used = [], set()
        for dimension in sorted({row.task.dimension for row in rows}):
            for abstains in (False, True):
                eligible = [row for row in rows if row.task.dimension == dimension
                            and (row.target.score is None) == abstains]
                if not eligible:
                    raise ValueError("Validation preview requires both decision types in every dimension.")
                row = next((row for row in eligible if row.family_id not in used), eligible[0])
                chosen.append(row)
                used.add(row.family_id)
        return chosen
    seen = set()
    chosen = []
    for row in rows:
        key = row.task.dimension, row.target.score is None
        if key not in seen:
            seen.add(key)
            chosen.append(row)
    return chosen


async def baseline(row: Example) -> BackendDecision:
    task = row.task
    request = ValidationRequest(scope=task.scope, idea=task.idea, profile=task.profile)
    # Candidate evidence is synthetic and schema-audited. It is never loaded into M6.
    hits = [SearchHit(
        evidence=item, chunk_id=item.evidence_id, record_id=item.evidence_id, name="Scenario toolkit", niche_tags=[],
        published_at=None, fetched_at=datetime.combine(task.as_of, datetime.min.time(), tzinfo=UTC), score=0,
    ) for item in task.evidence if item.evidence_id in task.qualifying_ids]
    worker = next(name for name, dimensions in WORKER_DIMENSIONS.items() if task.dimension in dimensions)
    output = await Runner(DeterministicRubric()).run_worker(
        worker, request, Observation(status="verified", hits=hits), task.as_of,
    )
    slot = next(item for item in output.scores if item.dimension == task.dimension)
    if isinstance(slot, ScoredDimension):
        return BackendDecision(
            dimension=slot.dimension, rubric_version=slot.rubric_version, model=slot.model,
            score=slot.score, confidence=slot.confidence, reason=slot.reason, evidence_ids=slot.evidence_ids,
        )
    return BackendDecision(
        dimension=slot.dimension, rubric_version=slot.rubric_version, reason=slot.reason,
        model=DeterministicRubric.version,
    )


def metrics(rows: list[dict]) -> dict:
    all_rows = len(rows)
    scored = [row for row in rows if row["reference_score"] is not None]
    abstained = [row for row in rows if row["reference_score"] is None]
    paired = [abs(row["prediction"]["score"] - row["reference_score"]) for row in scored
              if row["prediction"] is not None and row["prediction"]["score"] is not None]
    predicted_scores = [row for row in rows if row["prediction"] is not None and row["prediction"]["score"] is not None]
    predicted_citations = sum(len(row["prediction"]["evidence_ids"]) for row in predicted_scores)
    correct_citations = sum(len(set(row["prediction"]["evidence_ids"]) & set(row["reference_ids"]))
                            for row in predicted_scores)
    checked = [row for row in rows if row["citation_valid"] is not None]
    accepted = sum(row["prediction"] is not None for row in rows)
    errors = [
        row["prediction"] is None or (row["prediction"]["score"] is None) != (row["reference_score"] is None)
        for row in rows
    ]
    return {
        "examples": all_rows, "reference_scored": len(scored), "reference_abstained": len(abstained),
        "valid_json": sum(row["json_valid"] for row in rows),
        "schema_and_citation_valid": accepted,
        "valid_citation_outputs": sum(row["citation_valid"] for row in checked),
        "citation_outputs_checked": len(checked),
        "reference_supporting_citations": correct_citations, "predicted_citations": predicted_citations,
        "matched_score_pairs": len(paired),
        "numeric_predictions": len(predicted_scores),
        "numeric_coverage": round(len(paired) / len(scored), 4) if scored else None,
        "invalid_citation_outputs": sum(not row["citation_valid"] for row in checked),
        "mae_on_matched_score_pairs": round(statistics.mean(paired), 4) if paired else None,
        "within_one_count_on_all_reference_scored": sum(error <= 1 for error in paired),
        "correct_abstentions": sum(row["prediction"] is not None and row["prediction"]["score"] is None
                                   for row in abstained),
        "invalid_or_wrong_abstention_status": sum(errors),
        "median_latency_ms": round(statistics.median(row["latency_ms"] for row in rows), 2),
        "input_tokens_observed": sum(row["input_tokens"] or 0 for row in rows),
        "output_tokens_observed": sum(row["output_tokens"] or 0 for row in rows),
        "tokens_measured_outputs": sum(row["input_tokens"] is not None for row in rows),
        "external_cost_usd": 0,
    }


def observe(row: Example, model: LocalEngine | None, specs: dict, timeout: float) -> dict:
    prediction = None
    raw = None
    error = None
    valid_json = False
    citation_valid = None
    input_tokens = output_tokens = None
    started = time.monotonic()
    try:
        if model is None:
            prediction = asyncio.run(baseline(row))
            valid_json = True
            citation_valid = set(prediction.evidence_ids) <= set(row.task.qualifying_ids)
            if not citation_valid:
                prediction = None
                raise ValueError("Baseline cited inadmissible IDs.")
        else:
            generated = model.generate(messages(row.task, specs[row.task.dimension], version=model.prompt_version), timeout)
            raw, input_tokens, output_tokens = generated.text, generated.input_tokens, generated.output_tokens
            payload = json.loads(raw)
            valid_json = True
            if isinstance(payload, dict) and isinstance(payload.get("evidence_ids"), list):
                citation_valid = all(isinstance(item, str) and item in row.task.qualifying_ids
                                     for item in payload["evidence_ids"])
            prediction = parse_output(raw, row.task, model.model_id)
    except (ValueError, TimeoutError, OSError, RuntimeError) as exc:
        error = type(exc).__name__
    return {
        "example_id": row.example_id, "dimension": row.task.dimension.value, "reference_score": row.target.score,
        "reference_ids": row.target.evidence_ids, "prediction": prediction.model_dump(mode="json") if prediction else None,
        "raw": raw, "json_valid": valid_json, "citation_valid": citation_valid, "error": error,
        "latency_ms": (time.monotonic() - started) * 1000, "input_tokens": input_tokens, "output_tokens": output_tokens,
    }


def run(rows: list[Example], names: list[str], args: argparse.Namespace) -> dict[str, Any]:
    import psutil  # type: ignore[import-untyped]

    specs = rubrics()
    report: dict[str, Any] = {
        "test_sha256": sha256(args.dataset / "test.jsonl"),
        "split": args.split, "split_sha256": sha256(args.dataset / f"{args.split}.jsonl"),
        "dataset_version": "m10-candidates-v1", "rubric_version": "m9-validation-v1",
        "reference": "student_checked_heldout" if args.reviews else "unreviewed Codex-assisted synthetic labels",
        "review_sha256": sha256(args.reviews) if args.reviews else None,
        "selected_ids": [row.example_id for row in rows],
        "models": {},
    }
    args.output.mkdir(parents=True, exist_ok=True)
    for name in names:
        engine = None
        if name != "baseline":
            engine = LocalEngine.load(
                args.adapter, args.base, args.device, use_base=name == "base",
                context=args.context, max_new_tokens=args.output_tokens,
                cpu_dtype=args.cpu_dtype,
            )
            if engine.torch.cuda.is_available():
                engine.torch.cuda.reset_peak_memory_stats()
        outputs = []
        peak_rss = 0
        with (args.output / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                found = observe(row, engine, specs, args.timeout)
                outputs.append(found)
                peak_rss = max(peak_rss, psutil.Process().memory_info().rss)
                stream.write(json.dumps(found, ensure_ascii=False) + "\n")
                stream.flush()
                print(f"{name} {row.example_id} {found['latency_ms']:.1f} ms", flush=True)
        results = metrics(outputs)
        if args.split == "validation":
            results["provisional_gate"] = check(results)
        results["by_dimension"] = {
            dimension: metrics([record for record in outputs if record["dimension"] == dimension])
            for dimension in sorted({record["dimension"] for record in outputs})
        }
        results["model_id"] = engine.model_id if engine else DeterministicRubric.version
        results["prompt_version"] = engine.prompt_version if engine else None
        if engine is not None and name == "tuned":
            results["weight_artifact_bytes"] = sum(path.stat().st_size for path in args.adapter.glob("*.safetensors"))
        results["process_peak_sampled_rss_bytes"] = peak_rss
        results["gpu_peak_allocated_bytes"] = (
            engine.torch.cuda.max_memory_allocated() if engine and engine.torch.cuda.is_available() else None
        )
        report["models"][name] = results
        write_json(args.output / "report.json", report)
        torch = engine.torch if engine else None
        del engine
        gc.collect()
        if torch and torch.cuda.is_available():
            torch.cuda.empty_cache()
    return report


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dataset", type=Path, default=Path("data/m10/v1"))
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--base", type=Path, default=Path(".idea-lab-data/m10/base"))
    cli.add_argument("--adapter", type=Path, default=Path(".idea-lab-data/m10/adapter"))
    cli.add_argument("--models", nargs="+", choices=("baseline", "base", "tuned"), default=["baseline", "base", "tuned"])
    cli.add_argument("--compact", action="store_true", help="Use one scored and one abstention case per dimension.")
    cli.add_argument("--split", choices=("test", "validation"), default="test")
    cli.add_argument("--reviews", type=Path, help="Completed independent hand checks for the full test partition.")
    cli.add_argument("--device", default="auto")
    cli.add_argument("--cpu-dtype", choices=("float16", "float32"), default="float32")
    cli.add_argument("--timeout", type=float, default=45)
    cli.add_argument("--context", type=int, default=1024)
    cli.add_argument("--output-tokens", type=int, default=112)
    args = cli.parse_args()
    rows = check_split(args.dataset, args.split)
    if args.reviews:
        if args.split != "test" or args.compact:
            cli.error("Human-reference evaluation requires the full test split.")
        rows = load_reviews(rows, args.reviews)
    rows = select(rows, args.compact, diverse=args.split == "validation")
    print(json.dumps(run(rows, args.models, args), indent=2))


if __name__ == "__main__":
    main()
