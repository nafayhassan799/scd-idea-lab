"""Verify evaluated cohorts, known drift and producer observability."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from contracts.producer_trace import ProducerTrace
from contracts.verdict import Decision
from jobs.evaluation import drift, retrieval, verdict
from jobs.evaluation.__main__ import (
    EvaluationReport,
    project_trace,
    read_scoring_report,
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
    def test_scoring_report_binds_actual_reviews_and_requires_hosted_observations(self):
        dataset = ROOT / "data" / "m10" / "v1"
        held = check_split(dataset, "test")
        with TemporaryDirectory() as folder:
            review_path = Path(folder) / "reviews.json"
            report_path = Path(folder) / "report.json"
            reviews = template(held)
            for row in reviews:
                row["notes"] = "Synthetic abstention used for this regression test."
            review_path.write_text(json.dumps(reviews), encoding="utf-8")
            split_hash = sha256(dataset / "test.jsonl")
            ids = [case.example_id for case in held]
            report = {
                "reference": "student_checked_heldout", "split": "test",
                "review_sha256": sha256(review_path), "test_sha256": split_hash, "split_sha256": split_hash,
                "selected_ids": ids, "models": {"baseline": {"examples": len(ids)}},
            }
            report_path.write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(read_scoring_report(report_path, review_path)[1])

            invalid = dict(report, selected_ids=[ids[0]] * len(ids))
            report_path.write_text(json.dumps(invalid), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pinned held-out"):
                read_scoring_report(report_path, review_path)

            report["models"]["hosted"] = {}
            report_path.write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(read_scoring_report(report_path, review_path)[1])

            report["models"]["hosted"] = {
                "model_id": "example-hosted-model", "examples": len(ids), "schema_and_citation_valid": len(ids),
                "input_tokens_observed": 200, "output_tokens_observed": 100,
                "tokens_measured_outputs": len(ids), "external_cost_usd": 0.001,
            }
            report_path.write_text(json.dumps(report), encoding="utf-8")
            verified, passed = read_scoring_report(report_path, review_path)
            self.assertFalse(passed)
            self.assertNotIn("hosted", verified["models"])
            review_path.write_text(json.dumps(reviews, indent=2), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "supplied student reviews"):
                read_scoring_report(report_path, review_path)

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
