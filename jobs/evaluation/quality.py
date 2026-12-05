"""Attach matching evaluated cohorts to a corpus snapshot for drift comparisons."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from jobs.evaluation.drift import Sample, Snapshot


def digest_rows(rows: list[str]) -> str:
    return hashlib.sha256(json.dumps(sorted(rows), separators=(",", ":")).encode()).hexdigest()


def attach(snapshot: Snapshot, *, retrieval: dict | None = None, scoring: dict | None = None,
           scoring_cases: Path | None = None, scorer: str = "tuned", verdict: dict | None = None) -> Snapshot:
    values = dict(snapshot.samples)
    distributions = dict(snapshot.distributions)
    cohorts = dict(snapshot.distribution_cohorts)
    metadata: dict[str, str] = {}

    def sample(metric: str, value: float | None, n: int, cohort: str) -> None:
        if value is not None:
            values[metric] = Sample(value=value, samples=n, cohort=cohort)

    if retrieval is not None:
        if retrieval["index_revision"] != snapshot.index_revision:
            raise ValueError("Retrieval quality belongs to a different corpus revision.")
        cohort = retrieval["reference_sha256"]
        for mode, result in retrieval["metrics"].items():
            n = retrieval["queries"]
            for metric in ("precision_at_5", "recall_at_5", "ndcg_at_5", "mrr_at_5", "median_latency_ms"):
                sample(f"retrieval.{mode}.{metric}", result[metric], n, cohort)
            sample(f"retrieval.{mode}.citation_integrity", result["citation_integrity"], result["citations_checked"], cohort)
    if scoring is not None:
        output = scoring["models"][scorer]
        n = output["examples"]
        cohort = digest_rows([scoring.get("split_sha256", scoring["test_sha256"]), *scoring["selected_ids"]])
        metadata.update(model_version=output["model_id"], dataset_version=scoring.get("dataset_version", "m10-candidates-v1"),
                        rubric_version=scoring.get("rubric_version", "m9-validation-v1"))
        sample("scoring.schema_validity", output["schema_and_citation_valid"] / n, n, cohort)
        sample("scoring.median_latency_ms", output["median_latency_ms"], n, cohort)
        sample("scoring.cost_per_attempt_usd", output.get("external_cost_usd", 0) / n
               if "external_cost_usd" in output else None, n, cohort)
        citations = output["predicted_citations"]
        if citations:
            sample("scoring.citation_support", output["reference_supporting_citations"] / citations, citations, cohort)
        if scoring_cases is not None:
            rows = [json.loads(line) for line in scoring_cases.read_bytes().splitlines() if line.strip()]
            if len(rows) != n or {row["example_id"] for row in rows} != set(scoring["selected_ids"]):
                raise ValueError("Case outputs do not match the scoring cohort.")
            scores: Counter[str] = Counter()
            for row in rows:
                decision = row["prediction"]
                if decision is None:
                    scores["invalid"] += 1
                elif decision["score"] is None:
                    scores["abstained"] += 1
                else:
                    scores[str(min(5, int(decision["score"])))] += 1
            distributions["score_distribution"] = dict(scores)
            cohorts["score_distribution"] = cohort
            sample("scoring.abstention_frequency", scores["abstained"] / n, n, cohort)
    if verdict is not None:
        distributions["verdict_distribution"] = verdict["predictions"]
        cohorts["verdict_distribution"] = digest_rows(
            [verdict["reference"], *(f"{row['case_id']}={row['reference']}" for row in verdict["cases"])],
        )
    return snapshot.model_copy(update={
        "samples": values, "distributions": distributions, "distribution_cohorts": cohorts, **metadata,
    })
