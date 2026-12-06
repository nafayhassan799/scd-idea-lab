import json
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase

import httpx2
from fastapi.testclient import TestClient

from contracts.discovery import DiscoverInput
from contracts.verdict import VerdictRequest
from services.critic.main import check_objection
from services.ideation.main import app, catalog, propose
from services.orchestrator.discovery import discover

FIXTURE = (
    Path(__file__).resolve().parents[1] / "contracts" / "fixtures" / "portfolio.json"
)


class IdeationTests(TestCase):
    def setUp(self):
        self.profile = VerdictRequest.model_validate_json(
            FIXTURE.read_text(encoding="utf-8")
        ).profile

    def test_general_and_niche_match_use_the_saved_profile(self):
        general = propose(DiscoverInput(profile=self.profile))
        self.assertEqual(general.proposals[0].key, "campus-import")
        self.assertIn("Python, SQL", general.proposals[0].fit)
        with TestClient(app) as client:
            niche = DiscoverInput(profile=self.profile, niche="testing")
            response = client.post("/propose", json=niche.model_dump(mode="json"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [proposal["key"] for proposal in response.json()["proposals"]],
            ["test-triage"],
        )

    def test_unmatched_niche_and_time_budget_explain_empty_result(self):
        no_match = propose(DiscoverInput(profile=self.profile, niche="horticulture"))
        self.assertEqual(no_match.proposals, [])
        self.assertIn("niche", no_match.summary)
        short = self.profile.model_copy(update={"hours_per_week": 1})
        limited = propose(DiscoverInput(profile=short))
        self.assertEqual(limited.proposals, [])
        self.assertIn("hours", limited.summary)

    def test_skeptic_objection_requires_audience_and_both_features(self):
        candidate = next(proposal for proposal in catalog if proposal.key == "calendar")
        objection = candidate.objection
        self.assertIsNotNone(objection)
        self.assertTrue(check_objection(objection).supported)
        changed = objection.model_copy(
            update={
                "evidence": objection.evidence.model_copy(
                    update={"quote": "Campus Schedule syncs club calendars."}
                )
            }
        )
        self.assertFalse(check_objection(changed).supported)


class RecordedDiscoveryCompatibilityTests(IsolatedAsyncioTestCase):
    async def test_ideation_keeps_the_recorded_request_shape(self):
        profile = VerdictRequest.model_validate_json(FIXTURE.read_bytes()).profile
        body = DiscoverInput(profile=profile, niche="testing")

        def propose_recorded(request):
            self.assertEqual(set(json.loads(request.content)), {"niche", "profile"})
            return httpx2.Response(200, json={"proposals": [], "summary": "No recorded ideas match."})

        async with httpx2.AsyncClient(base_url="http://ideation", transport=httpx2.MockTransport(
            propose_recorded,
        )) as ideation:
            record, candidates = await discover(body, ideation, ideation, {})
        self.assertEqual(record.mode, "recorded")
        self.assertEqual(candidates, [])
