"""Approval, allow-list and per-topic ceilings for discussion fetches."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from contracts.scouting import BudgetRequest, GitHubIssue, Scope, SourceBatch
from services.source_api import SourceFailure
from services.tools.discussion_allowlist import load_reviewed
from services.tools.fetcher import Fetcher
from services.tools.state import Store
from tests.test_source_services import Upstream, upstream


class DiscussionFetchTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.store = Store(self.path / "state.sqlite3")
        self.upstream = Upstream()
        self.scope = Scope(kind="run", id="discussion-test")
        self.request = GitHubIssue(operation="github_issue", scope=self.scope, repository="calcom/cal.diy",
                                   number=17, topic="scheduling")
        self.entry = ("github_issue", "calcom/cal.diy#17", "scheduling", "origin-a")

    def fetcher(self, entries=frozenset()):
        return Fetcher(self.store, self.upstream, clock=lambda: 1796500000.0, trace=lambda _: None,
                       discussion_allowlist=entries)

    def test_unlisted_or_unapproved_calls_never_contact_source(self):
        self.store.budget(BudgetRequest(scope=self.scope))
        with self.assertRaises(SourceFailure) as denied:
            self.fetcher().fetch(self.request)
        self.assertEqual(denied.exception.error.code, "destination_denied")
        with self.assertRaises(SourceFailure) as denied:
            self.fetcher(frozenset([self.entry])).fetch(self.request)
        self.assertEqual(denied.exception.error.code, "approval_required")
        self.assertFalse(self.upstream.calls)

    def test_approved_fetch_is_typed_and_per_topic_limit_includes_cache_hits(self):
        self.store.budget(BudgetRequest(scope=self.scope, approval_id="user-approved"))
        self.upstream.replies["api.github.com"] = [upstream({
            "number": 17, "html_url": "https://github.com/calcom/cal.diy/issues/17", "title": "Timezones",
            "body": "Recurring bookings change time zones and break the schedule.",
            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-02-01T00:00:00Z",
        })]
        fetcher = self.fetcher(frozenset([self.entry]))
        for _ in range(5):
            result = fetcher.fetch(self.request)
            self.assertEqual(len(result.discussions), 1)
            self.assertEqual(result.records, [])
        with self.assertRaises(SourceFailure) as denied:
            fetcher.fetch(self.request)
        self.assertEqual(denied.exception.error.code, "budget_exhausted")
        self.assertEqual(len(self.upstream.calls), 1)

    def test_allowlist_requires_review_and_exact_bounded_entries(self):
        path = self.path / "allowlist.json"
        entry = {"operation": self.entry[0], "key": self.entry[1], "topic": self.entry[2], "origin": self.entry[3]}
        path.write_text(json.dumps({"status": "approved", "reviewed_by": "", "reviewed_at": "2026-12-05T00:00:00+00:00",
                                    "entries": [entry]}))
        with self.assertRaises(ValueError):
            load_reviewed(path)
        path.write_text(json.dumps({"status": "proposal-not-authorized", "reviewed_by": "operator",
                                    "reviewed_at": "2026-12-05T00:00:00+00:00", "entries": [entry]}))
        with self.assertRaises(ValueError):
            load_reviewed(path)
        path.write_text(json.dumps({"status": "approved", "reviewed_by": "operator", "reviewed_at": "2026-12-05T00:00:00+00:00",
                                    "entries": [entry]}))
        self.assertEqual(load_reviewed(path), frozenset([self.entry]))

    def test_existing_source_batches_do_not_gain_an_empty_discussions_field(self):
        from datetime import UTC, datetime

        batch = SourceBatch(source="github", fetched_at=datetime.now(UTC))
        self.assertNotIn("discussions", batch.model_dump())
        self.assertNotIn("discussions", json.loads(batch.model_dump_json()))

    def test_changed_reviewed_origin_does_not_reuse_an_old_cache_entry(self):
        self.store.budget(BudgetRequest(scope=self.scope, approval_id="user-approved"))
        issue = {"number": 17, "html_url": "https://github.com/calcom/cal.diy/issues/17", "title": "Timezones",
                 "body": "Recurring bookings change time zones and break the schedule.",
                 "created_at": "2026-01-01T00:00:00Z"}
        self.upstream.replies["api.github.com"] = [upstream(issue), upstream(issue)]
        first = self.fetcher(frozenset([self.entry])).fetch(self.request)
        next_entry = (*self.entry[:3], "origin-b")
        second = self.fetcher(frozenset([next_entry])).fetch(self.request)
        self.assertEqual(len(self.upstream.calls), 2)
        self.assertNotEqual(first.discussions[0].independent_source_id, second.discussions[0].independent_source_id)
