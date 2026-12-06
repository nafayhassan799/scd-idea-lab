"""Fail-closed M6 discussion ingest policy and service credential tests."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from contracts.discussion_approval import DiscussionPlan
from services.kb.discussion_policy import DiscussionPolicy
from services.kb.main import create_app
from services.tools.discussions import github_issue

READ, ANALYTICS, WRITE = "r" * 40, "a" * 40, "w" * 40


class DiscussionIngestApiTests(TestCase):
    def test_only_exact_reviewed_scope_and_distinct_write_token_are_accepted(self):
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "fixture-run"}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        item = github_issue({"number": 7, "html_url": "https://github.com/fixture/product/issues/7",
                             "title": "Scheduling issue", "body": "Booking times conflict for a small team.",
                             "created_at": "2026-01-01T00:00:00Z"}, "fixture/product", 7, "scheduling",
                            datetime(2026, 12, 6, tzinfo=UTC), "reviewed-origin")
        assert item
        policy = DiscussionPolicy(frozenset({("github_issue", "fixture/product#7", "scheduling", "reviewed-origin")}),
                                  "card-fixture", "source-fixture")
        index = SimpleNamespace(dsn="fixture", embedder=object())
        body = {"plan": plan.model_dump(mode="json"), "approval_hash": plan.fingerprint(),
                "evidence": [item.model_dump(mode="json")]}
        with (
            patch("services.kb.main.index_discussions", return_value=("fixture-revision", 1)) as ingest,
            TestClient(create_app(index=index, cache=object(), token=READ, analytics_token=ANALYTICS,
                                  discussion_token=WRITE, discussion_policy=policy)) as client,
        ):
            self.assertEqual(client.post("/internal/discussions", json=body).status_code, 401)
            self.assertEqual(client.post("/internal/discussions", json=body,
                                         headers={"Authorization": f"Bearer {READ}"}).status_code, 401)
            wrong = {**body, "approval_hash": "0" * 64}
            self.assertEqual(client.post("/internal/discussions", json=wrong,
                                         headers={"Authorization": f"Bearer {WRITE}"}).status_code, 422)
            wrong_plan = plan.model_copy(update={"product_source_id": "other-product"})
            wrong = {**body, "plan": wrong_plan.model_dump(mode="json"), "approval_hash": wrong_plan.fingerprint()}
            self.assertEqual(client.post("/internal/discussions", json=wrong,
                                         headers={"Authorization": f"Bearer {WRITE}"}).status_code, 422)
            response = client.post("/internal/discussions", json=body, headers={"Authorization": f"Bearer {WRITE}"})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {"index_revision": "fixture-revision", "changed": 1})
            self.assertEqual(ingest.call_count, 1)
            self.assertEqual(ingest.call_args.kwargs["affiliations"], {"reviewed-origin": "source-fixture"})

    def test_unreviewed_policy_cannot_be_loaded(self):
        from pathlib import Path

        proposal = Path(__file__).resolve().parents[1] / "docs/discussion-evidence/proposed-scheduling-allowlist.json"
        with self.assertRaises(ValueError):
            DiscussionPolicy.load(proposal)
