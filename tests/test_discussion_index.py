"""Opt-in synthetic PostgreSQL regression for separate discussion evidence."""

import os
from datetime import UTC, datetime
from unittest import TestCase, skipUnless
from uuid import uuid4

from fastapi.testclient import TestClient

from contracts.discussion_approval import DiscussionPlan
from contracts.knowledge import SearchRequest
from contracts.scouting import Scope
from contracts.trends import AnalyticsQuery
from jobs.ingestion.discussion_index import index_discussions
from jobs.ingestion.index import ingest
from services.kb.analytics import export_page
from services.kb.database import connect
from services.kb.discussion_policy import DiscussionPolicy
from services.kb.main import create_app
from services.kb.search import SearchIndex
from services.tools.discussions import github_issue, hn_comment
from tests.test_knowledge import sample

DSN = os.getenv("KB_DISCUSSION_TEST_DSN", "")
NOW = datetime(2026, 12, 5, tzinfo=UTC)


class FixtureEmbedder:
    version = "discussion-fixture-v1"

    def encode(self, texts):
        return [[1.0] + [0.0] * 383 for _ in texts]


@skipUnless(DSN, "Requires the separate p7_discussion_test PostgreSQL database")
class DiscussionIndexTests(TestCase):
    def test_index_replay_retrieval_and_mirrors_do_not_inflate_product_counts(self):
        with connect(DSN) as db:
            if db.execute("SELECT current_database() AS name").fetchone()["name"] not in {
                "p7_discussion_test", "p7_origin_mapping_test",
            }:
                raise ValueError("This regression requires the separate synthetic test database.")
        suffix = uuid4().hex[:12]
        native = str(int(uuid4().int % (10**10)) + 1)
        quote = f"quasarplanning recurring calendars unexpectedly change time zones for remote teams {suffix}."
        product = sample("github", native, title="fixtures/product-" + suffix, text=quote)
        embedder = FixtureEmbedder()
        ingest(DSN, embedder, [product], "discussion-fixture-" + suffix)
        with connect(DSN) as db:
            card_id = db.execute("SELECT card_id FROM source_record WHERE id=%s", (product.record_id,)).fetchone()["card_id"]
        repo = "fixtures/project-" + suffix
        reviewed_origin = "origin-" + suffix
        issue = github_issue({"number": 17, "html_url": f"https://github.com/{repo}/issues/17",
                              "title": "Calendar issue", "body": quote,
                              "created_at": "2026-01-01T00:00:00Z"}, repo, 17, "planning", NOW, reviewed_origin)
        comment_id = int(uuid4().int % (10**10)) + 1
        comment = hn_comment({"id": comment_id, "parent": 1, "type": "comment",
                              "text": f"quasarplanning is missing shared calendar invitations {suffix}.",
                              "time": 1767225600}, comment_id, "planning", NOW, reviewed_origin)
        assert issue and comment
        affiliations = {reviewed_origin: product.record_id}
        with connect(DSN) as db:
            before = db.execute("SELECT (SELECT count(*) FROM card) AS cards, "
                                "(SELECT count(*) FROM source_record) AS sources").fetchone()
        with self.assertRaises(ValueError):
            index_discussions(DSN, embedder, [(issue, card_id)], affiliations={})
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "discussion-test"}, "topic": "planning",
            "card_id": card_id, "product_source_id": product.record_id,
            "targets": [{"operation": "github_issue", "repository": repo, "number": 17},
                        {"operation": "hn_comment", "item_id": comment_id}],
        })
        policy = DiscussionPolicy(frozenset({("github_issue", f"{repo}#17", "planning", reviewed_origin),
                                             ("hn_comment", str(comment_id), "planning", reviewed_origin)}),
                                  card_id, product.record_id)
        with TestClient(create_app(index=SearchIndex(DSN, embedder), cache=object(), token="r" * 40,
                                   analytics_token="a" * 40, discussion_token="w" * 40,
                                   discussion_policy=policy)) as api:
            response = api.post("/internal/discussions", headers={"Authorization": "Bearer " + "w" * 40},
                                json={"plan": plan.model_dump(mode="json"), "approval_hash": plan.fingerprint(),
                                      "evidence": [issue.model_dump(mode="json"), comment.model_dump(mode="json")]})
        self.assertEqual(response.status_code, 200, response.text)
        state, count = response.json()["index_revision"], response.json()["changed"]
        self.assertEqual(count, 2)
        replay, count = index_discussions(DSN, embedder, [(issue, card_id), (comment, card_id)],
                                          affiliations=affiliations)
        self.assertEqual((replay, count), (state, 0))
        with connect(DSN) as db:
            after = db.execute("SELECT (SELECT count(*) FROM card) AS cards, "
                               "(SELECT count(*) FROM source_record) AS sources").fetchone()
            rows = db.execute("SELECT id,independent_id FROM discussion_evidence WHERE record_id=ANY(%s)",
                              ([issue.record_id, comment.record_id],)).fetchall()
            product_origin = db.execute("SELECT independent_id FROM source_record WHERE id=%s",
                                        (product.record_id,)).fetchone()
        self.assertEqual(before, after)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["independent_id"], rows[1]["independent_id"])
        self.assertEqual(rows[0]["independent_id"], product_origin["independent_id"])
        page = export_page(DSN, embedder.version, AnalyticsQuery(limit=80))
        attached = [item for item in page.records if item.card_id == card_id and item.discussions]
        self.assertEqual(len(attached), 1)
        self.assertTrue({issue.record_id, comment.record_id} <= {x.record_id for x in attached[0].discussions})
        self.assertEqual(page.manifest.cards, after["cards"])
        index = SearchIndex(DSN, embedder)
        _, hits = index.query(SearchRequest(scope=Scope(kind="job", id="discussion-test"),
                                           query="quasarplanning", mode="keyword", limit=10))
        ours = [hit for hit in hits if hit.evidence.card_id == card_id]
        self.assertEqual(len(ours), 1)
        self.assertIsNotNone(index.evidence(rows[0]["id"]))
        with self.assertRaises(ValueError):
            index_discussions(DSN, embedder, [(issue, "missing-family")], affiliations=affiliations)
        with self.assertRaises(ValueError):
            index_discussions(DSN, embedder, [(issue, card_id)], affiliations={reviewed_origin: "unknown-product"})
