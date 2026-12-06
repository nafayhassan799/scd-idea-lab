import asyncio
import json
import sys
from os import environ, getenv
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx2
from psycopg import AsyncConnection, sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb

from contracts.discovery import DiscoverInput, DiscoveryRecord, Proposal
from contracts.discussion_approval import DiscussionPlan
from contracts.producer_trace import ProducerTrace
from contracts.validation import RunStatus, ValidateInput
from contracts.validation_scoring import EvidenceRequest
from contracts.verdict import VerdictRequest
from jobs.evaluation.drift import Snapshot, compare
from jobs.evaluation.publish import drift_summary, publish
from services.agentops.main import create_app as agentops_app
from services.kb.discussion_policy import DiscussionPolicy
from services.orchestrator.discovery import ValidationCandidate
from services.orchestrator.discussion import discussion_budget
from services.orchestrator.live import LIVE_BUDGET, LiveServices, requests
from services.orchestrator.live import requests as live_requests
from services.orchestrator.main import create_app
from services.orchestrator.repository import (
    MIGRATIONS,
    Claim,
    GuidanceConflict,
    PostgresRuns,
)
from services.profiles.repository import PostgresAccounts
from services.verdict.engine import evaluate
from services.verdict.rules import load_rules

DATABASE = getenv("SCD_TEST_DATABASE_URL")
FIXTURE = (
    Path(__file__).resolve().parents[1] / "contracts" / "fixtures" / "portfolio.json"
)


class LiveScoringBudgetTests(IsolatedAsyncioTestCase):
    async def test_score_uses_the_configured_worker_budget_instead_of_the_client_default(self):
        settings = {
            "VALIDATION_SCORER_URL": "http://validation",
            "VALIDATION_API_TOKEN": "test-scorer-token-00000000000000000000",
            "TOOLS_BUDGET_TOKEN": "test-budget-token-00000000000000000000",
            "TOOLS_FETCH_TOKEN": "test-fetch-token-00000000000000000000",
        }
        with patch.dict(environ, settings, clear=True):
            self.assertEqual(LiveServices.configured().score_seconds, 15)
            environ["VALIDATION_MODEL_WORKER_SECONDS"] = "120"
            live = LiveServices.configured()
        self.assertEqual(live.lease_seconds, 185)

        def scorer(request):
            self.assertEqual(request.extensions["timeout"]["read"], 140)
            self.assertEqual(request.extensions["timeout"]["connect"], 5)
            return httpx2.Response(503)

        class Body:
            def model_dump(self, *, mode):
                return {}

        async with httpx2.AsyncClient(transport=httpx2.MockTransport(scorer), timeout=14) as client:
            with self.assertRaises(httpx2.HTTPStatusError):
                await live.score(client, Body())


@skipUnless(DATABASE, "Requires an isolated Postgres test instance")
class ValidationWorkflowTests(IsolatedAsyncioTestCase):
    async def test_discussion_decision_binds_owner_run_and_immutable_scope(self):
        repository = PostgresRuns(self.database_url)
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": self.request.run_id}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        async with repository.pool:
            await repository.migrate()
            async with repository.pool.connection() as connection:
                await repository.insert_run(connection, "Fixture", "Fixture idea", self.request, "live",
                                            status=RunStatus.WAITING_APPROVAL)
                await connection.execute("INSERT INTO live_validation (run_id,scoring_request) VALUES (%s,%s)",
                                         (UUID(self.request.run_id), Jsonb({})))
            self.assertFalse(await repository.stage_discussion_approval(uuid4(), plan))
            self.assertTrue(await repository.stage_discussion_approval(self.owner, plan))
            self.assertTrue(await repository.stage_discussion_approval(self.owner, plan))
            with self.assertRaises(GuidanceConflict):
                await repository.stage_discussion_approval(self.owner, plan.model_copy(update={"topic": "other"}))
            run_id = UUID(self.request.run_id)
            self.assertFalse(await repository.decide_discussion_approval(run_id, uuid4(), "approve", plan.fingerprint()))
            with self.assertRaises(GuidanceConflict):
                await repository.decide_discussion_approval(run_id, self.owner, "approve", "0" * 64)
            self.assertTrue(await repository.decide_discussion_approval(run_id, self.owner, "approve", plan.fingerprint()))
            self.assertTrue(await repository.decide_discussion_approval(run_id, self.owner, "approve", plan.fingerprint()))
            with self.assertRaises(GuidanceConflict):
                await repository.decide_discussion_approval(run_id, self.owner, "decline", plan.fingerprint())
            lease = uuid4()
            async with repository.pool.connection() as connection:
                await connection.execute("UPDATE validation_runs SET status='running',lease_id=%s, "
                                         "lease_until=now()+interval '1 minute' WHERE id=%s",
                                         (lease, run_id))
            claim = Claim(run_id=run_id, lease_id=lease, attempts=1, request=self.request)
            self.assertEqual(await repository.approved_discussion_plan(claim), plan)
            self.assertIsNone(await repository.approved_discussion_plan(
                Claim(run_id=run_id, lease_id=uuid4(), attempts=1, request=self.request),
            ))
            async with repository.pool.connection() as connection:
                await connection.execute("UPDATE validation_runs SET lease_until=now()-interval '1 second' WHERE id=%s",
                                         (run_id,))
            self.assertIsNone(await repository.approved_discussion_plan(claim))
            altered = plan.model_copy(update={"topic": "other"})
            async with repository.pool.connection() as connection:
                await connection.execute("UPDATE validation_runs SET lease_until=now()+interval '1 minute' WHERE id=%s",
                                         (run_id,))
                await connection.execute("UPDATE discussion_approvals SET plan=%s WHERE run_id=%s",
                                         (Jsonb(altered.model_dump(mode="json")), run_id))
            with self.assertRaises(GuidanceConflict):
                await repository.approved_discussion_plan(claim)

    async def test_live_discussion_checkpoint_requires_the_displayed_scope_hash(self):
        repository = PostgresRuns(self.database_url)
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": self.request.run_id}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        body = ValidateInput.model_validate({
            "title": "Schedule for student clubs", "idea": "Help student clubs schedule their meetings.",
            "fixture": "live", "profile": self.request.profile.model_dump(mode="json"),
            "live": {"audience": "student clubs", "feature": "meeting scheduling",
                     "discussion": plan.model_dump(exclude={"scope"}, mode="json")},
        })
        request, scoring = live_requests(body, self.request.run_id)
        async with repository.pool:
            await repository.migrate()
            status = await repository.enqueue_live(body.title, body.idea, request, scoring, None,
                                                   discussion_budget(plan), discussion_plan=plan)
            self.assertEqual(status, RunStatus.WAITING_APPROVAL)
            run_id = UUID(self.request.run_id)
            snapshot = await repository.snapshot(run_id, self.owner)
            assert snapshot and snapshot.guidance
            self.assertEqual(snapshot.guidance.discussion_plan, plan)
            self.assertEqual(snapshot.guidance.discussion_hash, plan.fingerprint())
            with self.assertRaises(GuidanceConflict):
                await repository.approve(run_id, self.owner, "approve", None)
            with self.assertRaises(GuidanceConflict):
                await repository.approve(run_id, self.owner, "approve", None, "0" * 64)
            self.assertFalse(await repository.approve(run_id, uuid4(), "approve", None, plan.fingerprint()))
            self.assertTrue(await repository.approve(run_id, self.owner, "approve", None, plan.fingerprint()))
            claim = await repository.claim()
            assert claim
            self.assertEqual(await repository.approved_discussion_plan(claim), plan)
            self.assertTrue(await repository.start_discussion(claim))
            self.assertFalse(await repository.start_discussion(claim))

    async def test_discussion_approval_api_displays_and_enforces_the_reviewed_scope(self):
        policy = DiscussionPolicy(frozenset({("github_issue", "fixture/product#7", "scheduling", "origin-a")}),
                                  "card-fixture", "source-fixture")
        settings = LiveServices("http://validation:8000", "s" * 40, "http://tools:8000", "a" * 40,
                                "b" * 40, discussion_write_token="w" * 40, kb_url="http://kb:8000",
                                discussion_policy=policy)
        body = {**self.body, "title": "Schedule for student clubs", "fixture": "live", "live": {
            "audience": "student clubs", "feature": "meeting scheduling", "discussion": {
                "topic": "scheduling", "card_id": "card-fixture", "product_source_id": "source-fixture",
                "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
            },
        }}
        app = create_app(fixture_mode=False, database_url=self.database_url)
        with (
            patch("services.orchestrator.main.LiveServices.configured", return_value=settings),
            patch("services.orchestrator.main.process_queue", new_callable=AsyncMock),
        ):
            async with (
                app.router.lifespan_context(app),
                httpx2.AsyncClient(base_url="http://orchestrator", transport=httpx2.ASGITransport(app=app),
                                   headers=self.headers) as client,
            ):
                unreviewed = json.loads(json.dumps(body))
                unreviewed["live"]["discussion"]["targets"][0]["number"] = 8
                self.assertEqual((await client.post("/validate", json=unreviewed)).status_code, 422)
                mixed = json.loads(json.dumps(body))
                mixed["live"]["public_search"] = "booking tools"
                self.assertEqual((await client.post("/validate", json=mixed)).status_code, 422)
                start = await client.post("/validate", json=body)
                self.assertEqual(start.status_code, 202, start.text)
                self.assertEqual(start.json()["status"], "waiting_approval")
                path = "/runs/" + start.json()["run_id"]
                shown = (await client.get(path)).json()["guidance"]
                self.assertEqual(shown["discussion_plan"]["targets"], body["live"]["discussion"]["targets"])
                self.assertEqual((await client.post(path + "/approve", json={"decision": "approve"})).status_code, 409)
                approved = await client.post(path + "/approve", json={"decision": "approve",
                                                                         "scope_hash": shown["discussion_hash"]})
                self.assertEqual(approved.status_code, 200, approved.text)
                self.assertEqual(approved.json()["status"], "queued")

    async def test_declined_discussion_cannot_start_collection(self):
        repository = PostgresRuns(self.database_url)
        plan = DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": self.request.run_id}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "source-fixture",
            "targets": [{"operation": "github_issue", "repository": "fixture/product", "number": 7}],
        })
        body = ValidateInput.model_validate({
            "title": "Schedule for student clubs", "idea": "Help student clubs schedule their meetings.",
            "fixture": "live", "profile": self.request.profile.model_dump(mode="json"),
            "live": {"audience": "student clubs", "feature": "meeting scheduling",
                     "discussion": plan.model_dump(exclude={"scope"}, mode="json")},
        })
        request, scoring = live_requests(body, self.request.run_id)
        async with repository.pool:
            await repository.migrate()
            await repository.enqueue_live(body.title, body.idea, request, scoring, None,
                                          discussion_budget(plan), discussion_plan=plan)
            self.assertTrue(await repository.approve(UUID(self.request.run_id), self.owner, "decline", None,
                                                     plan.fingerprint()))
            claim = await repository.claim()
            assert claim
            self.assertIsNone(await repository.approved_discussion_plan(claim))
            self.assertFalse(await repository.start_discussion(claim))

    @classmethod
    def setUpClass(cls):
        if sys.platform == "win32":
            policy = asyncio.get_event_loop_policy()
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            cls.addClassCleanup(asyncio.set_event_loop_policy, policy)

    async def asyncSetUp(self):
        schema_name = f"test_{uuid4().hex}"
        schema = sql.Identifier(schema_name)
        admin = await AsyncConnection.connect(DATABASE or "", autocommit=True)
        self.addAsyncCleanup(admin.close)
        await admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        self.addAsyncCleanup(
            admin.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(schema)
        )
        self.database_url = make_conninfo(
            DATABASE or "", options=f"-csearch_path={schema_name}"
        )

        accounts = PostgresAccounts(self.database_url)
        self.owner = uuid4()
        async with accounts.pool:
            await accounts.migrate()
            async with accounts.pool.connection() as connection:
                await connection.execute(
                    "INSERT INTO users (id, email, password_hash) VALUES (%s, %s, %s)",
                    (self.owner, "test@example.com", "unused"),
                )

        fixture = VerdictRequest.model_validate_json(
            FIXTURE.read_text(encoding="utf-8")
        )
        run_id = uuid4().hex
        self.request = fixture.model_copy(
            update={
                "profile": fixture.profile.model_copy(
                    update={"user_id": str(self.owner)}
                ),
                "run_id": run_id,
                "idea_id": f"idea-{run_id}",
            }
        )
        self.headers = {"X-Run-Owner": str(self.owner)}
        self.body = {
            "title": "Campus import helper",
            "idea": "Reduce repeated manual uploads.",
            "fixture": "portfolio",
            "profile": self.request.profile.model_dump(mode="json"),
        }

    async def test_bad_engine_response_completes_run_as_failed(self):
        verdict = httpx2.MockTransport(
            lambda _: httpx2.Response(200, json={"run_id": "wrong"})
        )
        app = create_app("http://verdict", True, verdict, self.database_url)
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                base_url="http://orchestrator",
                transport=httpx2.ASGITransport(app=app),
                headers=self.headers,
            ) as client,
        ):
            start = await client.post("/validate", json=self.body)
            self.assertEqual(start.status_code, 202, start.text)
            path = f"/runs/{start.json()['run_id']}"
            stream = await asyncio.wait_for(client.get(path + "/events"), timeout=8)
            self.assertIn('"status":"failed"', stream.text)
            run = (await client.get(path)).json()
            self.assertEqual(run["status"], "failed")
            self.assertIsNone(run["result"])
            self.assertTrue(run["error"])

    async def test_live_claim_uses_the_model_lease(self):
        repository = PostgresRuns(self.database_url)
        draft = ValidateInput.model_validate({
            **self.body,
            "fixture": "live",
            "live": {"audience": "Students", "feature": "Validate upload headings"},
        })
        request, scoring = requests(draft, self.request.run_id)
        async with repository.pool:
            await repository.migrate()
            await repository.enqueue_live(draft.title, draft.idea, request, scoring, None, LIVE_BUDGET)
            claim = await repository.claim(live_lease_seconds=185)
            self.assertIsNotNone(claim.live)
            async with repository.pool.connection() as connection:
                row = await (await connection.execute(
                    "SELECT extract(epoch FROM lease_until - now()) AS remaining FROM validation_runs WHERE id = %s",
                    (claim.run_id,),
                )).fetchone()
            self.assertGreater(row["remaining"], 175)
            self.assertLessEqual(row["remaining"], 185)

    async def test_live_discover_persists_the_scoring_request_and_owner(self):
        repository = PostgresRuns(self.database_url)
        draft = ValidateInput.model_validate({
            **self.body, "fixture": "live",
            "live": {"audience": "Budgeting users", "feature": "offline operation"},
        })
        request, scoring = requests(draft, self.request.run_id)
        index_revision = "11111111-2222-3333-4444-555555555555:7"
        citation = self.request.evidence[0]
        scoring = scoring.model_copy(update={"evidence": EvidenceRequest(
            index_revision=index_revision, niche_id="niche_budget_v1", citations=[citation],
        )})
        proposal = Proposal(
            key="test-gap", title=draft.title, idea=draft.idea, niche="Budgeting", fit="Fits the saved profile.",
            gap="A reported gap in offline operation.", evidence=[citation], fixture="live",
        )
        record = DiscoveryRecord(summary="Queued.", debate=[], mode="live", index_revision=index_revision)
        discover_id = uuid4()
        async with repository.pool:
            await repository.migrate()
            await repository.save_discovery(
                discover_id, DiscoverInput(profile=draft.profile, mode="live"), record,
                [ValidationCandidate(proposal, request, scoring)],
            )
            saved = await repository.discovery(discover_id, self.owner)
            self.assertEqual(saved.mode, "live")
            self.assertEqual(saved.index_revision, index_revision)
            self.assertEqual(saved.ideas[0].status, RunStatus.QUEUED)
            self.assertIsNone(await repository.discovery(discover_id, uuid4()))
            claim = await repository.claim()
            self.assertEqual(claim.live.scoring_request, scoring)
            self.assertIsNone(claim.live.public_search)

    async def test_published_observations_are_idempotent_and_owner_scoped(self):
        repository = PostgresRuns(self.database_url)
        async with repository.pool:
            await repository.migrate()
            await repository.enqueue("Student importer", "Validate upload columns.", self.request, "portfolio")
        event = ProducerTrace.project({
            "scope": {"kind": "run", "id": self.request.run_id}, "step_id": "fixture-evidence",
            "agent": "kb", "kind": "tool_call", "tool": "search", "ts": "2026-12-05T12:00:00Z",
            "latency_ms": 12, "hits": 4, "query": "Sensitive text excluded from the projection",
        })
        baseline = Snapshot.model_validate_json(
            (FIXTURE.parents[2] / "data/evaluation/live-baseline-v1.json").read_bytes(),
        )
        summary = drift_summary(compare(baseline, baseline, "fixture-drift"), baseline)
        self.assertEqual((await asyncio.to_thread(publish, self.database_url, [event], summary))["steps_inserted"], 1)
        repeated = await asyncio.to_thread(publish, self.database_url, [event], summary)
        self.assertEqual(repeated, {"steps_inserted": 0, "steps_skipped": 1, "drift_reports_inserted": 0})
        service = agentops_app(self.database_url)
        route = f"/runs/{self.request.run_id}/trace"
        async with (
            service.router.lifespan_context(service),
            httpx2.AsyncClient(base_url="http://agentops", transport=httpx2.ASGITransport(app=service)) as client,
        ):
            body = (await client.get(route, headers=self.headers)).raise_for_status()
            self.assertEqual(body.json()["producer_steps"][0]["evidence_count"], 4)
            self.assertNotIn("Sensitive text", body.text)
            self.assertEqual((await client.get(route, headers={"X-Run-Owner": str(uuid4())})).status_code, 404)
            dashboard = (await client.get("/metrics", headers=self.headers)).raise_for_status().json()
            self.assertEqual(dashboard["corpus_drift"]["index_revision"], baseline.index_revision)

    async def test_replay_reports_different_rules_and_reuses_the_saved_request(self):
        repository = PostgresRuns(self.database_url)
        original = evaluate(self.request, load_rules())
        async with repository.pool:
            await repository.migrate()
            await repository.enqueue(
                "Campus import helper",
                "Reduce manual uploads.",
                self.request,
                "portfolio",
            )
            claimed = await repository.claim()
            self.assertIsNotNone(claimed)
            await repository.finish(claimed, "Verdict ready.", original)

        def engine(request: httpx2.Request) -> httpx2.Response:
            self.assertEqual(
                json.loads(request.content), claimed.request.model_dump(mode="json")
            )
            self.assertEqual(request.url.params["recompute"], "true")
            body = original.model_copy(
                update={"rules_version": "updated-example@2"}
            ).model_dump(mode="json")
            return httpx2.Response(200, json=body)

        app = agentops_app(
            self.database_url, "http://verdict", httpx2.MockTransport(engine)
        )
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                base_url="http://agentops",
                transport=httpx2.ASGITransport(app=app),
                headers=self.headers,
            ) as client,
        ):
            route = f"/runs/{self.request.run_id}"
            response = await client.post(route + "/replay")
            self.assertEqual(response.status_code, 200, response.text)
            comparison = response.json()
            self.assertFalse(comparison["matches"])
            self.assertEqual(comparison["changed_fields"], ["rules_version"])
            self.assertEqual(
                comparison["original"]["rules_version"], original.rules_version
            )
            self.assertEqual(
                comparison["replayed"]["rules_version"], "updated-example@2"
            )
            self.assertEqual(
                (await client.get(route + "/trace")).json()["verdict"],
                comparison["original"],
            )

    async def test_fixture_mode_requires_explicit_enable(self):
        app = create_app(fixture_mode=False, database_url=self.database_url)
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                base_url="http://orchestrator",
                transport=httpx2.ASGITransport(app=app),
                headers=self.headers,
            ) as client,
        ):
            self.assertEqual((await client.get("/ready")).status_code, 503)
            self.assertEqual(
                (await client.post("/validate", json=self.body)).status_code, 503
            )

    async def test_migration_preserves_runs_created_before_versions(self):
        prior_verdict = evaluate(self.request, load_rules())
        pool = PostgresRuns(self.database_url)
        async with pool.pool:
            async with pool.pool.connection() as connection:
                await connection.execute(
                    "CREATE TABLE orchestrator_migrations (filename text PRIMARY KEY)"
                )
                initial = "001_validation_runs.sql"
                await connection.execute(
                    (MIGRATIONS / initial).read_text(encoding="utf-8")
                )
                await connection.execute(
                    "INSERT INTO orchestrator_migrations (filename) VALUES (%s)",
                    (initial,),
                )
                await connection.execute(
                    "INSERT INTO validation_runs "
                    "(id, owner_id, title, idea, profile_version, request, status, result) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'completed', %s)",
                    (
                        self.request.run_id,
                        self.owner,
                        "Earlier idea",
                        "Original text",
                        self.request.profile.version,
                        Jsonb(self.request.model_dump(mode="json")),
                        Jsonb(prior_verdict.model_dump(mode="json")),
                    ),
                )
            await pool.migrate()
            migrated = await pool.latest(UUID(self.request.run_id), self.owner)
            self.assertIsNotNone(migrated)
            self.assertEqual(
                (migrated.idea_id, migrated.version), (self.request.idea_id, 1)
            )
            self.assertEqual(migrated.result, prior_verdict)
            self.assertEqual(migrated.fixture, "portfolio")

    async def test_expired_lease_is_recovered_and_old_worker_cannot_overwrite_result(
        self,
    ):
        first = PostgresRuns(self.database_url)
        second = PostgresRuns(self.database_url)
        async with first.pool, second.pool:
            await first.migrate()
            await first.enqueue(
                "Campus import helper",
                "Reduce manual uploads.",
                self.request,
                "portfolio",
            )
            claimed = await first.claim()
            self.assertIsNotNone(claimed)
            self.assertIsNone(await second.claim())
            async with first.pool.connection() as connection:
                await connection.execute(
                    "UPDATE validation_runs SET lease_until = now() - interval '1 second' WHERE id = %s",
                    (claimed.run_id,),
                )
            retried = await second.claim()
            self.assertIsNotNone(retried)
            self.assertEqual(retried.attempts, 2)
            self.assertFalse(await first.record_tool_call(claimed))
            await first.finish(claimed, "Old worker result should be ignored.")
            self.assertTrue(await second.record_tool_call(retried))
            verdict = evaluate(retried.request, load_rules())
            await second.finish(retried, "Verdict ready.", verdict)
            await first.finish(claimed, "Still stale.")

        reopened = PostgresRuns(self.database_url)
        async with reopened.pool:
            run = await reopened.snapshot(retried.run_id, self.owner)
            self.assertEqual(run.result, verdict)
            state, events = await reopened.events(retried.run_id, 2)
            self.assertEqual(state, RunStatus.COMPLETED)
            self.assertEqual([event.sequence for event in events], [3, 4, 5])
            self.assertIn("Recovered", events[0].message)
            self.assertEqual(events[-1].status, RunStatus.COMPLETED)
