import json
from pathlib import Path
from unittest import TestCase

from fastapi.testclient import TestClient
from pydantic import ValidationError

from contracts.verdict import Decision, Dimension, VerdictRequest
from services.verdict.engine import evaluate
from services.verdict.main import create_app
from services.verdict.rules import load_rules

FIXTURES = Path(__file__).resolve().parents[1] / "contracts" / "fixtures"


def fixture(name="portfolio"):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class VerdictTests(TestCase):
    def setUp(self):
        self.payload = fixture()
        self.rules = load_rules()

    def evaluate(self):
        return evaluate(VerdictRequest.model_validate(self.payload), self.rules)

    def set_all_scores(self, value):
        for score in self.payload["scores"]:
            score["score"] = value

    def set_score(self, dimension, value):
        next(item for item in self.payload["scores"] if item["dimension"] == dimension)[
            "score"
        ] = value

    def test_worked_portfolio_example_is_borderline(self):
        result = self.evaluate()
        self.assertEqual((result.verdict, result.score, result.stability), (Decision.GO, 70.5, "BORDERLINE"))
        self.assertEqual(result.sensitivity.runs, 14)
        feasibility = next(
            flip for flip in result.sensitivity.flips if flip.change == "feasibility weight -20%"
        )
        self.assertEqual(feasibility.verdict, Decision.PIVOT)
        self.assertAlmostEqual(feasibility.score, 69.8666666667)
        self.set_score(Dimension.COMPETITION, 3)
        improved = self.evaluate()
        self.assertEqual((improved.verdict, improved.score, improved.stability), (Decision.GO, 73.5, "STABLE"))

    def test_three_independent_origins_and_two_platforms(self):
        invalid_evidence = (
            ("independent_source_id", "origin-a"),
            ("source", "fixture-forum"),
        )
        for field, value in invalid_evidence:
            with self.subTest(field=field):
                self.payload = fixture()
                for evidence in self.payload["evidence"][1:]:
                    evidence[field] = value
                result = self.evaluate()
                self.assertEqual(result.verdict, Decision.INSUFFICIENT)
                self.assertEqual(result.gates[0].status, "fail")
                self.assertEqual(result.gates[1].status, "not_checked")
                self.assertIsNone(result.score)

    def test_cross_platform_discussions_from_one_origin_do_not_pass_evidence_gate(self):
        # Different public URLs and platforms cannot turn one reviewed origin
        # into three independent sources.
        for index, item in enumerate(self.payload["evidence"]):
            item["independent_source_id"] = "reviewed-project-origin"
            item["source"] = "github" if index < 2 else "hackernews"
        self.payload["evidence"].append({
            **self.payload["evidence"][0],
            "evidence_id": "discussion-fourth", "card_id": "card-a",
            "source": "hackernews", "url": "https://news.ycombinator.com/item?id=123",
        })
        result = self.evaluate()
        self.assertEqual(result.verdict, Decision.INSUFFICIENT)
        self.assertEqual(result.gates[0].status, "fail")
        self.assertIn("1 independent sources across 2 platforms", result.gates[0].reason)

    def test_feasibility_at_and_above_capacity(self):
        self.payload["estimated_effort"]["hours"] = 80
        self.assertEqual(self.evaluate().gates[1].status, "pass")
        self.payload["estimated_effort"]["hours"] = 80.01
        result = self.evaluate()
        self.assertEqual(result.verdict, Decision.NO_GO)
        self.assertIn("0.01 hours", result.gates[1].reason)
        self.assertIsNone(result.score)

    def test_missing_estimate_is_insufficient(self):
        self.payload.pop("estimated_effort")
        result = self.evaluate()
        self.assertEqual((result.verdict, result.gates[1].status), (Decision.INSUFFICIENT, "unknown"))

    def test_risk_blocker_and_gate_order(self):
        self.payload["risk_blockers"] = [{"reason": "Data licence bars reuse", "evidence_ids": ["card-b#c0"]}]
        self.payload["same_user_duplicates"] = [{"name": "Existing tool", "evidence_ids": ["card-b#c0"]}]
        result = self.evaluate()
        self.assertEqual(result.verdict, Decision.NO_GO)
        self.assertIn("Data licence bars reuse", result.reason)
        self.assertEqual(result.gates[3].status, "not_checked")

    def test_duplicate_below_and_at_three(self):
        self.payload["same_user_duplicates"] = [{"name": "Existing tool", "evidence_ids": ["card-b#c0"]}]
        self.set_score(Dimension.DIFFERENTIATION, 2.99)
        result = self.evaluate()
        self.assertEqual(result.verdict, Decision.NO_GO)
        self.assertIn("Existing tool", result.reason)
        self.set_score(Dimension.DIFFERENTIATION, 3)
        self.assertEqual(self.evaluate().gates[3].status, "pass")

    def test_thresholds_at_and_below_boundaries(self):
        for score, expected in (
            (2.499, Decision.NO_GO), (2.5, Decision.PIVOT),
            (3.499, Decision.PIVOT), (3.5, Decision.GO),
        ):
            with self.subTest(score=score):
                self.set_all_scores(score)
                self.assertEqual(self.evaluate().verdict, expected)

    def test_floor_at_and_below_limit_and_threshold_precedence(self):
        self.set_all_scores(5)
        self.set_score(Dimension.RISK, 1.5)
        self.assertEqual(self.evaluate().verdict, Decision.GO)
        self.set_score(Dimension.RISK, 1.49)
        result = self.evaluate()
        self.assertEqual((result.verdict, result.weakest_dimension), (Decision.PIVOT, Dimension.RISK))
        self.set_all_scores(2)
        self.set_score(Dimension.RISK, 1)
        self.assertEqual(self.evaluate().verdict, Decision.NO_GO)
        self.set_all_scores(5)
        self.set_score(Dimension.LEARNING, 1)
        self.assertEqual(self.evaluate().verdict, Decision.GO)

    def test_confidence_at_and_below_configured_cutoff(self):
        for index in (3, 4):
            self.payload["evidence"].append({
                **self.payload["evidence"][0], "evidence_id": f"card-{index}#c0",
                "card_id": f"card-{index}", "independent_source_id": f"origin-{index}",
            })
        for item in self.payload["scores"]:
            item["confidence"] = 0.28571
        self.assertEqual(self.evaluate().verdict, Decision.INSUFFICIENT)
        for item in self.payload["scores"]:
            item["confidence"] = 0.28572
        self.assertEqual(self.evaluate().verdict, Decision.GO)

        # A custom cutoff exercises exact equality with finite decimal inputs.
        self.rules = self.rules.model_copy(update={"confidence_minimum": 0.51})
        for item in self.payload["scores"]:
            item["confidence"] = 0.3
        result = self.evaluate()
        self.assertEqual(result.confidence, 0.51)
        self.assertEqual(result.verdict, Decision.GO)
        self.payload["scores"][0]["confidence"] = 0.299
        self.assertEqual(self.evaluate().verdict, Decision.INSUFFICIENT)

    def test_thin_evidence_and_abstentions(self):
        self.payload = fixture("thin-evidence")
        self.assertEqual(self.evaluate().verdict, Decision.INSUFFICIENT)
        self.payload = fixture()
        self.payload["scores"][0] = {
            "status": "abstained", "dimension": "demand_pain",
            "reason": "No relevant source", "rubric_version": "fixture@1",
        }
        result = self.evaluate()
        self.assertEqual(result.verdict, Decision.INSUFFICIENT)
        self.assertIn("demand_pain", result.reason)

    def test_objections_are_capped_and_recalculate(self):
        self.payload["accepted_objections"] = [
            {"claim_id": f"claim-{i}", "dimension": "competition", "evidence_ids": ["card-b#c0"]}
            for i in range(3)
        ]
        result = self.evaluate()
        competition = result.scores[1]
        self.assertEqual((competition.score, competition.confidence), (1, 0.35))
        self.assertEqual(result.verdict, Decision.PIVOT)
        self.assertEqual(self.evaluate().model_dump(), result.model_dump())

    def test_what_if_smallest_single_score_change_first(self):
        self.set_all_scores(3.49)
        result = self.evaluate()
        option = result.what_would_make_go[0]
        self.assertEqual((result.verdict, option.dimension, option.target_score), (
            Decision.PIVOT, Dimension.FEASIBILITY, 3.53
        ))
        self.set_score(option.dimension, 3.52)
        self.assertEqual(self.evaluate().verdict, Decision.PIVOT)
        self.set_score(option.dimension, option.target_score)
        self.payload["version"] = 2
        candidate = self.evaluate()
        self.assertEqual((candidate.verdict, candidate.version), (Decision.GO, 2))

    def test_rejects_unknown_evidence_and_duplicate_dimensions(self):
        self.payload["scores"][0]["evidence_ids"] = ["made-up-card"]
        with self.assertRaises(ValidationError):
            self.evaluate()
        self.payload = fixture()
        self.payload["scores"][0]["dimension"] = "competition"
        with self.assertRaises(ValidationError):
            self.evaluate()


class VerdictApiTests(TestCase):
    def test_routes_accept_fixtures_and_reject_bad_requests(self):
        with TestClient(create_app()) as client:
            self.assertEqual(client.get("/health").json(), {"status": "alive"})
            self.assertEqual(client.get("/ready").json()["rules_version"], "initial-1")
            portfolio = client.post("/verdict", json=fixture())
            self.assertEqual(portfolio.status_code, 200, portfolio.text)
            self.assertEqual(portfolio.json()["verdict"], "GO")
            thin = client.post("/verdict", json=fixture("thin-evidence"))
            self.assertEqual(thin.status_code, 200, thin.text)
            self.assertEqual(thin.json()["verdict"], "INSUFFICIENT_EVIDENCE")
            what_if = client.post("/whatif", json=fixture())
            self.assertEqual(what_if.status_code, 200, what_if.text)
            self.assertEqual(what_if.json()["options"], portfolio.json()["what_would_make_go"])
            self.assertEqual(client.post("/verdict", json={"scores": []}).status_code, 422)
