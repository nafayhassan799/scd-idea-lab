from unittest import IsolatedAsyncioTestCase, TestCase

import httpx2

from contracts.discovery import DiscoverInput, LiveObjection
from contracts.scouting import Scope
from contracts.trends import GAP_DESCRIPTIONS, GapCitation
from contracts.verdict import EvidenceItem
from services.critic.main import app as critic_app
from services.critic.objections import check_live_objection
from services.orchestrator.live_discovery import discover

NICHE = "niche_budget_v1"
REVISION = "11111111-2222-3333-4444-555555555555:1"
SCOPE = Scope(kind="run", id="discover-fixture")
CONTEXT = {
    "scope": SCOPE.model_dump(), "parent_step": "live-discover", "analysis_id": "analysis_" + "a" * 32,
    "index_revision": REVISION, "model_revision": "test-embedding", "analysis_version": "test",
    "taxonomy_version": "test", "as_of": "2026-12-05", "analyzed_at": "2026-12-05T12:00:00Z",
}


def citation(key, excerpt, *, passage=None, origin=None):
    return GapCitation(
        record_id=f"record-{key}", reported_at=None, claim_excerpt=excerpt,
        evidence=EvidenceItem(
            evidence_id=f"ev-{key}", card_id=f"card-{key}", quote=passage or excerpt,
            source="npm", independent_source_id=origin or f"origin-{key}",
            url=f"https://example.org/{key}",
        ),
    )


def gap(key, topic, counter=None):
    return {
        "gap_id": key, "niche_id": NICHE, "kind": "candidate_feature_gap",
        "description": f"{GAP_DESCRIPTIONS['candidate_feature_gap']}{topic}.",
        "independent_sources": 2, "cards": 2, "sources": ["npm"], "strength": "limited",
        "first_reported": None, "last_reported": None, "undated_supports": 2, "limitations": [],
        "evidence": [
            citation(f"{key}-1", f"We wish there was support for {topic}.").model_dump(mode="json"),
            citation(f"{key}-2", f"The tool does not support {topic}.").model_dump(mode="json"),
        ],
        "counterevidence": [counter.model_dump(mode="json")] if counter else [],
    }


class LiveDiscoveryTests(IsolatedAsyncioTestCase):
    def trend_service(self, request):
        self.assertEqual(request.url.params["scope_id"], SCOPE.id)
        if request.url.path == "/niches":
            self.assertEqual(request.url.params.get_list("skills"), ["Python"])
            self.assertNotIn("user_id", request.url.params)
            return httpx2.Response(200, json={
                **CONTEXT, "next_offset": None, "niches": [{
                    "niche_id": NICHE, "label": "Budgeting", "description": "Budgeting tools.",
                    "cards": 4, "source_records": 4, "overlap_cards": 0,
                    "representative_terms": ["budgets", "expenses"], "profile_matches": ["Python"],
                }],
            })
        self.assertEqual(request.url.path, f"/niches/{NICHE}/gaps")
        self.assertEqual(request.url.params["analysis_id"], CONTEXT["analysis_id"])
        return httpx2.Response(200, json={
            **CONTEXT, "niche_id": NICHE, "from_month": None, "until_month": None,
            "reason": "Recorded gaps for this test.", "status": "supported", "next_offset": None,
            "gaps": [
                gap("offline", "offline operation"),
                gap("export", "data export and portability", citation(
                    "competitor", "The product offers data export and portability for Budgeting users.",
                )),
            ],
        })

    async def plan(self, niche="", transport=None):
        body = DiscoverInput.model_validate({
            "niche": niche, "mode": "live", "profile": {
                "skills": ["Python"], "interests": ["budgets"], "user_id": "fixture-owner",
                "version": 1, "hours_per_week": 8, "weeks_available": 4, "team_size": 1,
                "compute": "laptop", "goal": "portfolio",
            },
        })
        async with (
            httpx2.AsyncClient(base_url="http://trends", transport=httpx2.MockTransport(
                transport or self.trend_service,
            )) as trends,
            httpx2.AsyncClient(base_url="http://critic", transport=httpx2.ASGITransport(app=critic_app)) as critic,
        ):
            return await discover(body, SCOPE, trends, critic)

    async def test_general_search_queues_cited_survivor_and_removes_supported_duplicate(self):
        record, candidates = await self.plan()
        self.assertEqual(record.index_revision, REVISION)
        self.assertEqual([candidate.proposal.key for candidate in candidates], ["offline"])
        scoring = candidates[0].scoring
        self.assertIsNotNone(scoring)
        self.assertEqual(scoring.evidence.niche_id, NICHE)
        self.assertEqual(scoring.evidence.index_revision, REVISION)
        self.assertEqual(len(scoring.evidence.citations), 2)
        dropped = next(step for step in record.debate if step.agent == "critic")
        self.assertIn("removed", dropped.message)
        self.assertEqual(dropped.evidence[0].evidence_id, "ev-competitor")

    async def test_niche_filter_and_changed_analysis(self):
        _, matched = await self.plan("expenses")
        self.assertEqual(len(matched), 1)
        record, unmatched = await self.plan("astronomy")
        self.assertFalse(unmatched)
        self.assertEqual(record.summary, "No indexed niche matched your search.")

        def changed(request):
            original = self.trend_service(request)
            if request.url.path == "/niches":
                return original
            return httpx2.Response(200, json={**original.json(), "index_revision": REVISION[:-1] + "2"})

        with self.assertRaisesRegex(ValueError, "analysis changed"):
            await self.plan(transport=changed)


class LiveObjectionTests(TestCase):
    def test_negated_unverifiable_or_unscoped_claim_cannot_remove_a_proposal(self):
        actual = "This service offers offline operation for Budgeting users."
        review = check_live_objection(LiveObjection(
            audience="Budgeting users", feature="offline operation", candidates=[
                citation("forged", actual, passage="We are working on a prototype."),
                citation("negated", "This service does not support offline operation for Budgeting users."),
                citation("different-audience", "This service offers offline operation for finance teams."),
                citation("exact", actual),
            ],
        ))
        self.assertEqual(review.supporting_evidence_ids, ["ev-exact"])
