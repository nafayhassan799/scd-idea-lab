"""Deterministic M7 algorithm and API fixtures."""

import tempfile
import time
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase

import httpx2
import numpy as np
from fastapi.testclient import TestClient
from pydantic import ValidationError

from contracts.trends import (
    AnalyticsManifest,
    AnalyticsPage,
    AnalyticsRecord,
    AnalyticsState,
    SourceCoverage,
    TrendsQuery,
)
from services.trends.activity import compare, events, interval, monthly
from services.trends.analysis import build
from services.trends.client import AnalyticsClient, UpstreamUnavailable
from services.trends.clustering import assign, cards_from_records, cluster
from services.trends.gaps import build_groups, results
from services.trends.main import create_app
from services.trends.models import Settings

AS_OF = date(2026, 12, 5)
STATE = "00000000-0000-0000-0000-000000000000:1"
NEXT = "00000000-0000-0000-0000-000000000000:2"
READ = "r" * 40
WRITE = "w" * 40
AUTH = {"Authorization": f"Bearer {READ}"}
REFRESH = {"Authorization": f"Bearer {WRITE}"}
BODY = {"scope": {"kind": "job", "id": "test-trends"}}


def stamp(month, day=1):
    return datetime(2026, month, day, tzinfo=UTC)


def record(key, text, *, source="github", tag="budget", dimension=0, origin=None, card=None, **extra):
    card_id = card or f"card_{key}"
    independence = origin or f"origin_{key}"
    hosts = {
        "github": "https://github.com/fixtures/",
        "npm": "https://www.npmjs.com/package/",
        "hackernews": "https://news.ycombinator.com/item?id=",
    }
    vector = [0.0] * 384
    if dimension is not None:
        vector[dimension] = 1.0
    url = hosts[source] + str(key)
    return AnalyticsRecord.model_validate({
        "card_id": card_id, "record_id": f"{source}:{key}", "source": source, "name": f"Tool {key}",
        "summary": text[:280], "tags": [tag] if tag else [], "url": url, "independent_source_id": independence,
        "published_at": stamp(10), "updated_at": None, "fetched_at": stamp(12, 5),
        "embedding": vector if dimension is not None else None,
        "evidence": [{
            "evidence_id": f"ev_{key}", "card_id": card_id, "quote": text, "source": source, "url": url,
            "independent_source_id": independence,
        }],
    } | extra)


def coverage(source="github", status="fresh"):
    return SourceCoverage(
        source=source, records=10, status=status, last_success=stamp(12),
        last_fetched=stamp(12), first_publication=stamp(7) if source == "github" else None,
        last_publication=stamp(11, 25) if source == "github" else None,
        first_update=stamp(11) if source == "npm" else None, last_update=stamp(12, 5) if source == "npm" else None,
    )


def finance_fixture():
    return [
        record(1, "Budget tools for reviewing expenses, invoices, and monthly accounting."),
        record(2, "Budget planner for families. I struggled to export expenses and invoices for my accountant."),
        record(3, "Expense tracking for small teams. We had to manually export expenses and invoices every week."),
        record(4, "An accessibility checker for screen reader users and WCAG testing.", tag="accessibility", dimension=1),
        record(5, "An accessible screen reader interface for keyboard navigation.", tag="screen reader", dimension=1),
        record(6, "WCAG testing and accessibility checks for web content.", tag="wcag", dimension=1),
        record(7, "A novel musical composition project and acoustic recordings.", tag="", dimension=2),
        record(8, "A source with a budget tag and no usable embedding.", dimension=None),
    ]


class ClusteringTests(TestCase):
    def test_assignments_are_deterministic_and_keep_outliers(self):
        fixture = finance_fixture()
        settings = Settings()
        cards, niches, _ = cluster(fixture, settings)
        rerun, rerun_niches, _ = cluster(list(reversed(fixture)), settings)
        self.assertEqual(cards, rerun)
        self.assertEqual(niches, rerun_niches)
        self.assertEqual({niche.niche_id for niche in niches}, {"niche_finance_v1", "niche_accessibility_v1"})
        self.assertEqual(len({card.card_id for card in cards}), len(fixture))
        financial = next(niche for niche in niches if niche.niche_id == "niche_finance_v1")
        self.assertIn("budget", financial.representative_terms)
        self.assertEqual([card.card_id for card in cards if card.membership.status == "outlier"], ["card_7", "card_8"])

    def test_canonical_cards_and_duplicate_origin_get_one_weight(self):
        batch = finance_fixture()
        duplicate = record(
            25, "Another mention of this budget planner and accounting tools.",
            source="npm", card="card_1", origin="origin_1",
        )
        first = cards_from_records(batch)
        second = cards_from_records([duplicate, *batch])
        self.assertEqual(len(first), len(second))
        self.assertEqual(len(second[0].card.records), 2)
        np.testing.assert_allclose(first[0].vector, second[0].vector)
        self.assertEqual(cluster(batch, Settings())[1], cluster([duplicate, *batch], Settings())[1])

    def test_ties_and_overlapping_lexical_cues_are_visible(self):
        scores = np.zeros((2, 14))
        scores[1, 0] = 1
        row = np.asarray([[2**-0.5, 2**-0.5], [2**-0.5, 2**-0.5]])
        assignments = assign(row, scores, np.eye(2), [0, 1], Settings(ambiguity_margin=0.08))
        self.assertEqual(assignments[0][1].status, "ambiguous")
        self.assertEqual(assignments[1][1].status, "overlap")
        self.assertIsNone(assignments[0][1].niche_id)
        self.assertEqual(assignments[1][1].secondary_niches, ["niche_analytics_v1"])

    def test_source_export_rejects_mismatched_citations(self):
        fixture = record(1, "Budget accounting and monthly expense tracking.")
        payload = fixture.model_dump(mode="json")
        payload["evidence"][0]["card_id"] = "spoofed"
        with self.assertRaises(ValidationError):
            AnalyticsRecord.model_validate(payload)


class ActivityTests(TestCase):
    def test_utc_boundary_unknowns_dedup_and_update_semantics(self):
        cross_boundary = datetime(2026, 10, 1, tzinfo=timezone(timedelta(hours=5)))
        a = record("a", "Tool for expense tracking and managing household budgets.", published_at=cross_boundary)
        b = record("b", "The same product mentioned in a submission.", source="hackernews", card=a.card_id,
                   published_at=stamp(9, 30))
        c = record("c", "Budget npm version metadata.", source="npm", published_at=None, updated_at=stamp(10))
        unknown = record("d", "Candidate with unknown information.", published_at=None)
        dates = TrendsQuery(from_month=date(2026, 9, 1))
        series = monthly([a, b, c, unknown], [coverage(), coverage("npm"), coverage("hackernews")], dates, AS_OF)
        self.assertEqual([row.month.month for row in series], [9, 10, 11, 12])
        self.assertEqual(series[0].publication_cards, 1)
        self.assertEqual(series[0].source_records, 2)
        self.assertEqual(series[1].publication_cards, 0)
        self.assertEqual(series[1].update_cards, 1)
        self.assertEqual(series[2].source_records, 0)
        self.assertTrue(series[-1].incomplete)
        self.assertFalse(series[0].incomplete)
        self.assertEqual(events(unknown, AS_OF), [])
        npm = next(row for row in series[1].sources if row.source == "npm")
        self.assertEqual(npm.update_event, "npm_version_update")
        self.assertEqual(npm.publications, 0)

    def test_comparisons_are_bounded_to_complete_windows_and_fresh_sources(self):
        settings = Settings(window_months=2, minimum_window_cards=4, saturation_cards=6)
        query = TrendsQuery(from_month=date(2026, 8, 1))
        context = [coverage()]
        make = lambda key, month: record(key, "Budget reports and financial accounting.", published_at=stamp(month))
        prior = [make("p1", 8), make("p2", 9)]
        recent = [make(f"r{i}", 10 + i % 2) for i in range(6)]
        incomplete = [make(f"i{i}", 12) for i in range(10)]
        self.assertEqual(compare(prior + recent + incomplete, context, query, settings, AS_OF).classification, "rising")
        flat = compare(prior + recent[:2], context, query, settings, AS_OF)
        self.assertEqual(flat.classification, "flat")
        self.assertEqual(flat.recent_cards, 2)
        heavy_prior = [make(f"h{i}", 8 + i % 2) for i in range(6)]
        self.assertEqual(compare(heavy_prior + recent, context, query, settings, AS_OF).classification, "saturated")
        self.assertEqual(compare(prior + recent, [coverage(status="unavailable")], query, settings, AS_OF)
                         .classification, "insufficient_evidence")
        truncated = coverage().model_copy(update={"last_publication": stamp(10, 15)})
        self.assertEqual(compare(prior + recent, [truncated], query, settings, AS_OF)
                         .classification, "insufficient_evidence")
        self.assertEqual(compare(prior[:1] + recent, context, query, settings, AS_OF)
                         .classification, "insufficient_evidence")
        self.assertEqual(compare(prior + recent, context, TrendsQuery(from_month=date(2026, 10, 1)), settings, AS_OF)
                         .classification, "insufficient_evidence")
        with self.assertRaises(ValueError):
            interval(TrendsQuery(from_month=date(2020, 1, 1)), AS_OF)


class GapTests(TestCase):
    def test_reported_pain_feature_limits_and_counterevidence(self):
        fixture = [
            record(1, "Budget reports for expense accounting. I struggled to export invoices and receipts every month.",
                   source="hackernews"),
            record(2, "Expense reporting and budget accounting. We had to manually export invoices and receipts.",
                   source="hackernews"),
            record(3, "Budget notes for expenses. This version doesn't support offline operation during travel."),
            record(4, "Budget planning and household expenses. The current release doesn't support offline usage.",
                   source="npm"),
            record(5, "Budget and finance tool. The application supports offline operation for household accounts."),
        ]
        settings = Settings()
        cards, _, vectors = cluster(fixture, settings)
        groups = build_groups(cards, vectors)
        gaps = results(groups, TrendsQuery(), AS_OF, settings)
        self.assertEqual({gap.kind for gap in gaps}, {"reported_pain", "candidate_feature_gap"})
        feature = next(gap for gap in gaps if gap.kind == "candidate_feature_gap")
        self.assertEqual(feature.independent_sources, 2)
        self.assertEqual(feature.undated_supports, 2)
        self.assertEqual([item.evidence.evidence_id for item in feature.counterevidence], ["ev_5"])
        self.assertTrue(all(item.claim_excerpt in item.evidence.quote for gap in gaps for item in gap.evidence))
        self.assertEqual(
            [gap.kind for gap in results(groups, TrendsQuery(from_month=date(2026, 10, 1)), AS_OF, settings)],
            ["reported_pain"],
        )

    def test_same_origin_and_marketing_do_not_establish_a_gap(self):
        text = "A budget for tracking household expenses. I struggled to export invoices to my spreadsheet."
        fixture = [
            record(1, text, origin="shared"),
            record(2, text, origin="shared", source="npm"),
            record(3, "Budget tools for expenses, accounting and invoice tracking."),
        ]
        settings = Settings()
        cards, _, vectors = cluster(fixture, settings)
        self.assertFalse(results(build_groups(cards, vectors), TrendsQuery(), AS_OF, settings))


class TrendsApiTests(TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "current.json"
        self.fixture = finance_fixture()
        self.revision = STATE
        self.coverage_status = "fresh"
        self.coverage_revision = "a" * 64
        self.continuations = []
        self.conflict_once = False
        self.upstream = AnalyticsClient("http://kb:8000", "b" * 40, httpx2.MockTransport(self.handle))
        self.addCleanup(self.upstream.http.close)

    def handle(self, request):
        if request.url.path == "/analytics/state":
            state = AnalyticsState(
                index_revision=self.revision, model_revision="fixtures", coverage_revision=self.coverage_revision,
            )
            return httpx2.Response(200, json=state.model_dump(mode="json"))
        params = request.url.params
        first = "after" not in params
        if not first:
            self.continuations.append(params.get("revision"))
            if self.conflict_once:
                self.conflict_once = False
                self.revision = NEXT
                return httpx2.Response(409)
        page = AnalyticsPage(
            index_revision=self.revision, model_revision="fixtures", coverage_revision=self.coverage_revision,
            manifest=AnalyticsManifest(
                cards=len(self.fixture), records=len(self.fixture), coverage=[coverage(status=self.coverage_status)],
            )
            if first else None,
            records=self.fixture[:3] if first else self.fixture[3:],
            next_cursor=self.fixture[2].record_id if first else None,
        )
        return httpx2.Response(200, json=page.model_dump(mode="json"))

    def app(self):
        return TestClient(create_app(self.upstream, path=self.path, api_token=READ, refresh_token=WRITE))

    def test_authorization_query_filters_and_persistence(self):
        with self.app() as api:
            self.assertEqual(api.get("/ready").status_code, 503)
            self.assertEqual(api.get("/niches").status_code, 401)
            self.assertEqual(api.post("/refresh", json=BODY, headers=AUTH).status_code, 401)
            result = api.post("/refresh", json=BODY, headers=REFRESH)
            self.assertEqual(result.status_code, 200, result.text)
            report = result.json()
            self.assertEqual(report["cards"], 8)
            self.assertEqual(report["assigned"], 6)
            self.assertEqual(self.continuations, [STATE])
            self.assertEqual(api.get("/ready").status_code, 200)
            repeated = api.post("/refresh", json=BODY, headers=REFRESH).json()
            self.assertEqual(repeated["analysis_id"], report["analysis_id"])
            matches = api.get("/niches", params={"interests": "budget", "limit": 1}, headers=AUTH).json()
            self.assertEqual(matches["niches"][0]["profile_matches"], ["budget"])
            self.assertEqual(matches["next_offset"], 1)
            data = api.get("/niches/niche_finance_v1/gaps", headers=AUTH).json()
            self.assertEqual(data["status"], "supported")
            self.assertEqual(api.get("/niches", params={"from_month": "2026-10-02"}, headers=AUTH).status_code, 422)
            self.assertEqual(api.get("/niches", params={"limit": 41}, headers=AUTH).status_code, 422)
            self.assertEqual(api.get("/niches/unknown", headers=AUTH).status_code, 404)
        with self.app() as api:
            self.assertEqual(api.get("/niches", headers=AUTH).json()["analysis_id"], report["analysis_id"])

    def test_retry_export_and_detect_stale_revision(self):
        self.conflict_once = True
        with self.app() as api:
            response = api.post("/refresh", json=BODY, headers=REFRESH)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["index_revision"], NEXT)
            self.assertEqual(self.continuations, [STATE, NEXT])
            self.revision = STATE
            self.assertEqual(api.get("/niches", headers=AUTH).status_code, 409)
            self.assertEqual(api.get("/ready").status_code, 503)
            self.assertEqual(api.post("/refresh", json=BODY, headers=REFRESH).json()["index_revision"], STATE)

    def test_bounded_export_and_deterministic_projection(self):
        with self.assertRaises(UpstreamUnavailable):
            self.upstream.snapshot(4, time.monotonic() + 5)
        fixture = self.fixture
        state = AnalyticsState(index_revision=STATE, model_revision="fixtures", coverage_revision="a" * 64)
        manifest = AnalyticsManifest(cards=len(fixture), records=len(fixture), coverage=[coverage()])
        a = build(state, manifest, fixture, AS_OF, Settings(), time.monotonic())
        b = build(state, manifest, list(reversed(fixture)), AS_OF, Settings(), time.monotonic())
        self.assertEqual(a.analysis_id, b.analysis_id)
        self.assertEqual(a.niches, b.niches)

    def test_source_outage_invalidates_snapshot_without_reindexing(self):
        with self.app() as api:
            first = api.post("/refresh", json=BODY, headers=REFRESH).json()
            self.coverage_status = "unavailable"
            self.coverage_revision = "b" * 64
            self.assertEqual(api.get("/ready").status_code, 503)
            self.assertEqual(api.get("/niches", headers=AUTH).status_code, 409)
            updated = api.post("/refresh", json=BODY, headers=REFRESH).json()
            self.assertEqual(updated["index_revision"], first["index_revision"])
            self.assertNotEqual(updated["analysis_id"], first["analysis_id"])
            self.assertEqual(api.get("/metrics", headers=AUTH).json()["coverage"][0]["status"], "unavailable")
            self.assertEqual(api.get("/ready").status_code, 200)
