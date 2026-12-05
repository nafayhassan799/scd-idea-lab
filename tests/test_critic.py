from pathlib import Path
from unittest import TestCase

from fastapi.testclient import TestClient

from contracts.challenge import CheckClaim, LiveClaimReview
from contracts.verdict import Dimension, ScoredDimension, VerdictRequest
from services.critic.main import app
from services.critic.review import load_rules, review_claim, review_live_claim

FIXTURE = (
    Path(__file__).resolve().parents[1] / "contracts" / "fixtures" / "portfolio.json"
)


class CriticTests(TestCase):
    def setUp(self):
        self.fixture = VerdictRequest.model_validate_json(
            FIXTURE.read_text(encoding="utf-8")
        )
        self.rules = load_rules()

    def claim(self, dimension):
        score = next(
            slot
            for slot in self.fixture.scores
            if isinstance(slot, ScoredDimension) and slot.dimension == dimension
        )
        return CheckClaim(
            score=score,
            evidence=self.fixture.evidence,
            estimated_hours=60,
            available_hours=80,
        )

    def test_supported_demand_claim_checks_only_supplied_citations(self):
        payload = self.claim(Dimension.DEMAND)
        with TestClient(app) as client:
            self.assertEqual(
                client.get("/ready").json()["reviewer_version"], self.rules.version
            )
            reply = client.post("/check", json=payload.model_dump(mode="json"))
        self.assertEqual(reply.status_code, 200)
        result = reply.json()
        self.assertEqual(result["outcome"], "supported")
        self.assertEqual(result["checked_evidence_ids"], ["card-a#c0"])
        self.assertEqual(result["supporting_evidence_ids"], ["card-a#c0"])

    def test_build_time_evidence_does_not_support_risk_scope(self):
        result = review_claim(self.claim(Dimension.RISK), self.rules)
        self.assertEqual(result.outcome, "unsupported")
        self.assertEqual(result.checked_evidence_ids, ["card-c#c0"])
        self.assertEqual(result.supporting_evidence_ids, [])

    def test_feasibility_scope_uses_saved_available_hours(self):
        payload = self.claim(Dimension.FEASIBILITY)
        self.assertEqual(review_claim(payload, self.rules).outcome, "supported")
        payload.available_hours = 59
        self.assertEqual(review_claim(payload, self.rules).outcome, "unsupported")

    def test_unknown_claim_and_missing_citation_do_not_return_support(self):
        payload = self.claim(Dimension.DEMAND)
        payload.evidence = [
            item for item in payload.evidence if item.evidence_id != "card-a#c0"
        ]
        self.assertEqual(review_claim(payload, self.rules).outcome, "unsupported")
        payload.score.reason = "A new claim with no recorded review rule."
        self.assertEqual(review_claim(payload, self.rules).outcome, "unreviewed")

    def test_live_review_distinguishes_reproduction_from_missing_evidence(self):
        claim = self.claim(Dimension.DEMAND)
        claim.evidence = [item for item in claim.evidence if item.evidence_id in claim.score.evidence_ids]
        self.assertEqual(review_live_claim(LiveClaimReview(claim=claim)).outcome, "unreviewed")
        verified = review_live_claim(LiveClaimReview(claim=claim, reproduced=claim.score))
        self.assertEqual(verified.outcome, "supported")
        self.assertEqual(verified.supporting_evidence_ids, claim.score.evidence_ids)
        changed = claim.score.model_copy(update={"reason": "A different rubric conclusion."})
        self.assertEqual(review_live_claim(LiveClaimReview(claim=claim, reproduced=changed)).outcome, "unsupported")
