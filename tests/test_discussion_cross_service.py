"""Opt-in synthetic M3/M5/M6 integration against a separate test database."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx2

from contracts.discussion_approval import DiscussionPlan
from jobs.ingestion.index import ingest
from services.kb.database import connect
from services.kb.discussion_policy import DiscussionPolicy
from services.kb.main import create_app as create_kb
from services.kb.search import SearchIndex
from services.orchestrator.discussion import collect_and_index
from services.tools.fetcher import Fetcher
from services.tools.main import create_app as create_tools
from services.tools.state import Store
from tests.test_discussion_index import FixtureEmbedder
from tests.test_knowledge import sample
from tests.test_source_services import Upstream, upstream

DSN = os.getenv("KB_DISCUSSION_TEST_DSN", "")


class Routes(httpx2.AsyncBaseTransport):
    def __init__(self, tools, kb):
        self.tools = httpx2.ASGITransport(app=tools)
        self.kb = httpx2.ASGITransport(app=kb)

    async def handle_async_request(self, request):
        return await (self.tools if request.url.host == "tools" else self.kb).handle_async_request(request)


@skipUnless(DSN, "Requires the separate synthetic discussion test database")
class DiscussionCrossServiceTests(IsolatedAsyncioTestCase):
    async def test_approved_m5_result_indexes_without_changing_product_counts(self):
        with connect(DSN) as db:
            if db.execute("SELECT current_database() AS name").fetchone()["name"] != "p7_origin_mapping_test":
                raise ValueError("This test requires the separate synthetic database.")
        suffix = uuid4().hex[:12]
        native = str(int(uuid4().int % 10**10) + 1)
        product = sample("github", native, title="fixtures/product-" + suffix,
                         text="A synthetic scheduling product for local integration.")
        model = FixtureEmbedder()
        ingest(DSN, model, [product], "discussion-cross-" + suffix)
        with connect(DSN) as db:
            card = db.execute("SELECT card_id FROM source_record WHERE id=%s", (product.record_id,)).fetchone()["card_id"]
            before = db.execute("SELECT (SELECT count(*) FROM card) AS cards, "
                                "(SELECT count(*) FROM source_record) AS sources").fetchone()
        repo, origin = "fixtures/product-" + suffix, "origin-" + suffix
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "cross-" + suffix}, "topic": "planning",
            "card_id": card, "product_source_id": product.record_id,
            "targets": [{"operation": "github_issue", "repository": repo, "number": 7}],
        })
        entries = frozenset({("github_issue", repo + "#7", "planning", origin)})
        with TemporaryDirectory() as folder:
            source = Upstream()
            source.replies["api.github.com"] = [upstream({
                "number": 7, "html_url": f"https://github.com/{repo}/issues/7",
                "title": "Scheduling issue", "body": f"Calendar invitations collide for a small team {suffix}.",
                "created_at": "2026-01-01T00:00:00Z",
            })]
            fetcher = Fetcher(Store(Path(folder) / "m5.sqlite3"), source, clock=lambda: 1796515200,
                              discussion_allowlist=entries)
            tools = create_tools(fetcher, fetch_token="b" * 40, budget_token="a" * 40)
            kb = create_kb(index=SearchIndex(DSN, model), cache=object(), token="r" * 40,
                           analytics_token="x" * 40, discussion_token="c" * 40,
                           discussion_policy=DiscussionPolicy(entries, card, product.record_id))
            m3 = AsyncMock()
            m3.approved_discussion_plan.return_value = plan
            async with (
                tools.router.lifespan_context(tools), kb.router.lifespan_context(kb),
                httpx2.AsyncClient(transport=Routes(tools, kb)) as client,
            ):
                result = await collect_and_index(m3, object(), client, tools_url="http://tools:8000",
                                                 kb_url="http://kb:8000", budget_token="a" * 40,
                                                 fetch_token="b" * 40, write_token="c" * 40)
        assert result and result[0]
        self.assertEqual(result[0].changed, 1)
        with connect(DSN) as db:
            after = db.execute("SELECT (SELECT count(*) FROM card) AS cards, "
                               "(SELECT count(*) FROM source_record) AS sources").fetchone()
            stored = db.execute("SELECT independent_id FROM discussion_evidence WHERE record_id=%s",
                                (f"github:issue:{repo}#7",)).fetchone()
            canonical = db.execute("SELECT independent_id FROM source_record WHERE id=%s", (product.record_id,)).fetchone()
        self.assertEqual(before, after)
        self.assertEqual(stored["independent_id"], canonical["independent_id"])
