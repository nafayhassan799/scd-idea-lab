"""M3 discussion dispatch cannot spend without the exact approved scope."""

import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx2

from contracts.discussion_approval import DiscussionPlan
from contracts.scouting import BudgetStatus
from services.orchestrator.discussion import collect, collect_and_index
from services.tools.discussions import github_issue
from services.tools.fetcher import Fetcher
from services.tools.main import create_app
from services.tools.state import Store
from tests.test_source_services import Upstream, upstream

TOKEN_A = "a" * 40
TOKEN_B = "b" * 40


class DiscussionDispatchTests(IsolatedAsyncioTestCase):
    async def test_indexing_requires_a_persisted_approval_and_a_still_valid_lease(self):
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "test-run"}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        now = datetime(2026, 12, 6, tzinfo=UTC)
        item = github_issue({"number": 7, "html_url": "https://github.com/fixture/product/issues/7",
                             "title": "Issue", "body": "Booking times conflict for a small team.",
                             "created_at": "2026-01-01T00:00:00Z"},
                            "fixture/product", 7, "scheduling", now, "reviewed-origin")
        assert item
        usage = BudgetStatus(scope=plan.scope, approval_id=plan.scope.id, pages=1, steps=1,
                             pages_used=1, steps_used=1)
        repo = AsyncMock()
        request_count = []

        def handler(request):
            request_count.append(request.url.path)
            return httpx2.Response(200, json={"index_revision": "fixture:1", "changed": 1})

        async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
            with patch("services.orchestrator.discussion.collect", new_callable=AsyncMock, return_value=([item], usage)) as fetch:
                repo.approved_discussion_plan.return_value = None
                self.assertIsNone(await collect_and_index(repo, object(), client, tools_url="http://tools:8000",
                                                         kb_url="http://kb:8000", budget_token=TOKEN_A,
                                                         fetch_token=TOKEN_B, write_token="c" * 40))
                fetch.assert_not_awaited()
                repo.approved_discussion_plan.side_effect = [plan, None]
                with self.assertRaises(ValueError):
                    await collect_and_index(repo, object(), client, tools_url="http://tools:8000",
                                            kb_url="http://kb:8000", budget_token=TOKEN_A,
                                            fetch_token=TOKEN_B, write_token="c" * 40)
                self.assertEqual(request_count, [])
                repo.approved_discussion_plan.side_effect = [plan, plan]
                result = await collect_and_index(repo, object(), client, tools_url="http://tools:8000",
                                                 kb_url="http://kb:8000", budget_token=TOKEN_A,
                                                 fetch_token=TOKEN_B, write_token="c" * 40)
        self.assertIsNotNone(result)
        self.assertEqual(request_count, ["/internal/discussions"])

    async def test_real_m5_budget_and_allowlist_are_enforced_with_synthetic_upstream(self):
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "dispatch-test"}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        with TemporaryDirectory() as folder:
            source = Upstream()
            source.replies["api.github.com"] = [upstream({
                "number": 7, "html_url": "https://github.com/fixture/product/issues/7",
                "title": "Scheduling issue", "body": "Booking times conflict for a small team.",
                "created_at": "2026-01-01T00:00:00Z",
            })]
            store = Store(Path(folder) / "m5.sqlite3")
            fetcher = Fetcher(store, source, clock=lambda: 1796515200,
                              discussion_allowlist=frozenset({("github_issue", "fixture/product#7",
                                                               "scheduling", "reviewed-origin")}))
            app = create_app(fetcher, fetch_token=TOKEN_B, budget_token=TOKEN_A)
            async with (
                app.router.lifespan_context(app),
                httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client,
            ):
                records, used = await collect(client, "http://tools:8000", TOKEN_A, TOKEN_B,
                                              plan, "approve", plan.fingerprint())
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].reviewed_origin, "reviewed-origin")
            self.assertEqual((used.pages_used, used.steps_used), (1, 1))

    async def test_dispatch_requires_exact_approval_and_preserves_provenance(self):
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "test-run"}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        now = datetime(2026, 12, 6, tzinfo=UTC)
        item = github_issue({"number": 7, "html_url": "https://github.com/fixture/product/issues/7",
                             "title": "Scheduling issue", "body": "Booking times conflict for a small team.",
                             "created_at": "2026-01-01T00:00:00Z"},
                            "fixture/product", 7, "scheduling", now, "reviewed-origin")
        assert item is not None
        calls = []
        wrong_identity = False

        def handler(request):
            calls.append((request.method, request.url.path))
            body = json.loads(request.content)
            if request.url.path == "/budgets":
                return httpx2.Response(200, json={**body, "pages_used": 0, "steps_used": 0})
            returned = item.model_copy(update={"record_id": "github:issue:other/repo#7"}) if wrong_identity else item
            return httpx2.Response(200, json={
                "scope": plan.scope.model_dump(mode="json"), "step_id": "step", "source": "github",
                "fetched_at": now.isoformat(), "status": "fresh", "cache_hit": False,
                "discussions": [returned.model_dump(mode="json")],
            })

        async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
            for decision, fingerprint in ((None, plan.fingerprint()), ("approve", "0" * 64)):
                with self.assertRaises(ValueError):
                    await collect(client, "http://tools:8000", TOKEN_A, TOKEN_B, plan, decision, fingerprint)
            self.assertEqual(calls, [])
            records, used = await collect(client, "http://tools:8000", TOKEN_A, TOKEN_B,
                                          plan, "approve", plan.fingerprint())
            wrong_identity = True
            with self.assertRaises(ValueError):
                await collect(client, "http://tools:8000", TOKEN_A, TOKEN_B, plan, "approve", plan.fingerprint())
        self.assertEqual(records, [item])
        self.assertEqual((used.pages, used.steps), (1, 1))
        self.assertEqual(calls[:3], [("PUT", "/budgets"), ("POST", "/fetch"), ("PUT", "/budgets")])
