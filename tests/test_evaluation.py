"""Verify evaluated cohorts, known drift and producer observability."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from contracts.producer_trace import ProducerTrace
from contracts.scouting import Scope
from contracts.verdict import Decision
from jobs.evaluation import drift, retrieval, verdict
from jobs.evaluation.__main__ import (
    EvaluationReport,
    full,
    project_trace,
    verified_scoring_review,
)
from jobs.scoring_model.artifacts import sha256
from jobs.scoring_model.human import load_reviews, template
from jobs.scoring_model.prompts import NUMERIC_PROMPT_VERSION, messages, rubrics
from jobs.scoring_model.quality import check
from jobs.scoring_model.train import check_split, decision_weights
from tests.test_scoring_model import candidate

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "evaluation"


class VerdictEvaluationTests(TestCase):
    def test_confusion_and_false_go_rate(self):
        pairs = [(Decision.NO_GO, Decision.GO), (Decision.NO_GO, Decision.NO_GO),
                 (Decision.GO, Decision.INSUFFICIENT), (Decision.PIVOT, Decision.PIVOT)]
        result = verdict.confusion(pairs)
        self.assertEqual(result["confusion"][Decision.NO_GO][Decision.GO], 1)
        self.assertEqual(result["false_go_rate"], 0.5)
        self.assertEqual(result["false_abstentions"], 1)
        self.assertEqual(result["agreement"], 0.5)
        self.assertIsNone(verdict.confusion([])["agreement"])

    def test_final_rule_fixtures_pass_and_altered_disposable_reference_fails(self):
        cases = [case for case in verdict.load_scenarios() if case.partition == "final"]
        self.assertEqual(verdict.measure(cases)["agreement"], 1)
        differing = cases[0].model_copy(update={"fixture_verdict": Decision.NO_GO})
        self.assertEqual(verdict.measure([differing])["false_go_on_no_go"], 1)
        self.assertIn("f08", verdict.measure(cases)["borderline_cases"])

    def test_cross_partition_family_and_missing_review_are_rejected(self):
        source = json.loads(verdict.DATASET.read_bytes())
        source["cases"][-1]["family_id"] = source["cases"][0]["family_id"]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps(source), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "cross-partition"):
                verdict.load_scenarios(path)
            path.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reconciled label"):
                verdict.read_labels(path, verdict.load_scenarios())


class DriftTests(TestCase):
    def test_controlled_changes_and_minimum_sample(self):
        before = drift.Snapshot.model_validate_json((DATA / "drift-baseline-v1.json").read_bytes())
        after = drift.Snapshot.model_validate_json((DATA / "drift-shift-v1.json").read_bytes())
        report = drift.compare(before, after, "controlled-compare")
        lookup = {row.metric: row for row in report.findings}
        self.assertEqual(report.card_changes, {"new": 25, "removed": 15, "changed": 10})
        self.assertEqual(lookup["source_coverage"].severity, "critical")
        self.assertEqual(lookup["niche_memberships"].severity, "critical")
        self.assertEqual(lookup["scoring.abstention_frequency"].severity, "critical")
        self.assertEqual(lookup["freshness.github"].current, "stale")
        self.assertEqual(lookup["freshness.hackernews"].current, "unavailable")
        self.assertIsNone(lookup["scoring.citation_support"].change)
        self.assertEqual(report, drift.compare(before, after, "controlled-compare"))
        self.assertEqual(report, drift.Report.model_validate_json(report.model_dump_json()))
        self.assertIn("Total variation distance", drift.markdown(report))

    def test_distribution_math_and_unmatched_cohort(self):
        self.assertAlmostEqual(drift.total_variation({"github": 2, "npm": 2}, {"github": 4}), 0.5)
        original = drift.Snapshot.model_validate_json((DATA / "drift-baseline-v1.json").read_bytes())
        modified = original.model_copy(update={"distribution_cohorts": {"trend_classifications": "other-window"}})
        result = next(x for x in drift.compare(original, modified, "unmatched").findings
                      if x.metric == "trend_classifications")
        self.assertIsNone(result.change)


class ReferenceAndTraceTests(TestCase):
    def test_empty_hosted_result_and_forged_report_stay_pending(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "forged.json"
            path.write_text(json.dumps({"reference": "student_checked_heldout", "selected_ids": ["same"] * 60,
                                        "review_sha256": "invalid", "models": {"hosted": {}}}), encoding="utf-8")
            args = SimpleNamespace(verdict_reviews=None, retrieval_input=[], scoring_report=path,
                                   scoring_reviews=None, parent_step=None)
            client = MagicMock()
            with (patch.dict("os.environ", {"EVAL_KB_URL": "http://kb", "KB_API_TOKEN": "fixture"}),
                  patch("jobs.evaluation.__main__.verdict.load_scenarios", return_value=[]),
                  patch("jobs.evaluation.__main__.verdict.read_labels", return_value={}),
                  patch("jobs.evaluation.__main__.verdict.measure", return_value={}),
                  patch("jobs.evaluation.__main__.retrieval.read_submissions", return_value=[1, 2]),
                  patch("jobs.evaluation.__main__.retrieval.internal_client", return_value=client),
                  patch("jobs.evaluation.__main__.retrieval.measure", return_value={
                      "index_revision": "fixture", "metrics": {"fixture": {"citation_integrity": 1}},
                  })):
                gates, _ = full(args, Scope(kind="job", id="controlled-repro"))
            statuses = {gate.name: gate.status for gate in gates}
            self.assertEqual(statuses["human_scoring_review"], "pending")
            self.assertEqual(statuses["hosted_model_comparison"], "pending")

    def test_academic_review_rejects_forged_cohorts_hashes_and_labels(self):
        held = check_split(ROOT / "data" / "m10" / "v1", "test")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "controlled-reviews.json"
            reviews = template(held)
            for item, row in zip(reviews, held, strict=True):
                item.update(score=row.target.score, confidence=row.target.confidence,
                            evidence_ids=row.target.evidence_ids, notes="Controlled test reference")

            def save() -> dict:
                path.write_text(json.dumps(reviews), encoding="utf-8")
                digest = sha256(ROOT / "data" / "m10" / "v1" / "test.jsonl")
                return {"reference": "student_checked_heldout", "split": "test", "test_sha256": digest,
                        "split_sha256": digest, "review_sha256": sha256(path),
                        "selected_ids": [row.example_id for row in held]}

            report = save()
            self.assertTrue(verified_scoring_review(report, path))
            for ids in ([held[0].example_id] * 60, report["selected_ids"][:-1],
                        [*report["selected_ids"][:-1], "unexpected"]):
                self.assertFalse(verified_scoring_review({**report, "selected_ids": ids}, path))
            for field in ("review_sha256", "test_sha256", "split_sha256"):
                self.assertFalse(verified_scoring_review({**report, field: "invalid"}, path))
            self.assertFalse(verified_scoring_review(report, None))
            reviews[0]["reviewer"] = "nafay" if reviews[0]["reviewer"] == "irtaza" else "irtaza"
            self.assertFalse(verified_scoring_review(save(), path))
            reviews[0]["reviewer"] = template(held)[0]["reviewer"]
            reviews[0]["notes"] = ""
            self.assertFalse(verified_scoring_review(save(), path))
            reviews[0]["notes"] = "Controlled test reference"
            reviews[0]["evidence_ids"] = ["not-a-qualifying-citation"]
            self.assertFalse(verified_scoring_review(save(), path))
            reviews[0]["evidence_ids"] = held[0].target.evidence_ids
            reviews[0]["score"] = 99
            self.assertFalse(verified_scoring_review(save(), path))
            reviews[0]["score"] = held[0].target.score
            original_id = reviews[0]["example_id"]
            reviews[0]["example_id"] = reviews[1]["example_id"]
            self.assertFalse(verified_scoring_review(save(), path))
            reviews[0]["example_id"] = "unexpected"
            self.assertFalse(verified_scoring_review(save(), path))
            reviews[0]["example_id"] = original_id
            reviews.pop()
            self.assertFalse(verified_scoring_review(save(), path))

    def test_empty_retrieval_and_scoring_templates_cannot_claim_human_reference(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "empty.json"
            path.write_text(json.dumps(retrieval.template("irtaza")), encoding="utf-8")
            with self.assertRaises(ValueError):
                retrieval.read_submissions([path])
            held = check_split(ROOT / "data" / "m10" / "v1", "test")
            rows = template(held)
            self.assertEqual(sum(row["reviewer"] == "irtaza" for row in rows), 30)
            path.write_text(json.dumps(rows), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_reviews(held, path)

    def test_trace_projection_preserves_correlation_and_excludes_raw_content(self):
        event = {"schema_version": "1", "scope": {"kind": "job", "id": "run-m13"}, "step_id": "child",
                 "agent": "kb", "parent_step": "parent", "kind": "tool_call", "tool": "search",
                 "latency_ms": 12, "ts": "2026-12-05T12:00:00Z", "hits": 4, "query": "private text"}
        trace = ProducerTrace.project(event)
        self.assertEqual(trace.parent_step, "parent")
        self.assertEqual(trace.evidence_count, 4)
        self.assertIsNone(trace.tokens_in)
        self.assertNotIn("private text", trace.model_dump_json())
        with TemporaryDirectory() as folder:
            source, output = Path(folder) / "raw.jsonl", Path(folder) / "projected.jsonl"
            source.write_text(json.dumps(event) + "\n", encoding="utf-8")
            project_trace(source, output)
            self.assertEqual(ProducerTrace.model_validate_json(output.read_bytes()), trace)

    def test_report_schema_and_score_coverage_threshold(self):
        self.assertIn("gates", EvaluationReport.model_json_schema()["properties"])
        result = check({"examples": 12, "reference_scored": 6, "reference_abstained": 6,
                        "matched_score_pairs": 0, "within_one_count_on_all_reference_scored": 0,
                        "schema_and_citation_valid": 12, "correct_abstentions": 6, "invalid_citation_outputs": 0})
        self.assertFalse(result["numeric_coverage"])
        self.assertTrue(result["contract_validity"])

    def test_weighted_completion_and_corrective_prompt(self):
        text = '{"score":2.0,"confidence":0.45,"reason":"a reason"}'
        weighted = decision_weights(text, [(i, i + 1) for i in range(len(text))], 8)
        self.assertEqual("".join(c for c, weight in zip(text, weighted, strict=True) if weight == 8), "2.00.45")
        sample = candidate().task
        prompt = messages(sample, rubrics()[sample.dimension], corrective=True, version=NUMERIC_PROMPT_VERSION)
        self.assertIn("unfavorable finding can support 0 or 1", prompt[0]["content"])
        self.assertIn("With a null score return no citations", prompt[0]["content"])
