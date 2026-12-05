import json
from concurrent.futures import ThreadPoolExecutor
from os import getenv
from secrets import token_urlsafe
from threading import Barrier
from time import monotonic, sleep
from unittest import TestCase, skipUnless
from uuid import uuid4

import httpx2

GATEWAY = getenv("SCD_TEST_GATEWAY_URL")
PROFILE = {
    "skills": ["Python", "SQL"],
    "hours_per_week": 10,
    "weeks_available": 8,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["education"],
}
DRAFT = {
    "title": "Campus import",
    "idea": "Save time on a student society's data import.",
    "fixture": "portfolio",
}


@skipUnless(GATEWAY, "Requires an isolated accounts Compose stack")
class AccountsIntegrationTests(TestCase):
    @skipUnless(getenv("SCD_LIVE_VALIDATION_TEST") == "1", "Requires a live scorer and an indexed corpus")
    def test_declined_public_search_skips_fetch_and_live_verdict_replays(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=30) as client:
            _, auth = self.create_session(client)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()
            started = client.post("/validate", headers=auth, json={
                "title": "Expense tracking for student societies",
                "idea": "Help student societies track expenses and keep a record of club spending.",
                "fixture": "live",
                "live": {
                    "audience": "student societies", "feature": "expense tracking",
                    "public_search": "expense tracking",
                },
            }).raise_for_status().json()
            self.assertEqual(started["status"], "waiting_approval")
            path = f"/runs/{started['run_id']}"
            client.post(path + "/approve", headers=auth, json={"decision": "decline"}).raise_for_status()
            run = self.completed_run(client, auth, started["run_id"])
            self.assertEqual(run["guidance"]["approval"], "decline")
            self.assertEqual(len(run["result"]["scores"]), 6)
            self.assertTrue(run["result"]["evidence"])
            trace = client.get(path + "/trace", headers=auth).raise_for_status().json()
            tools = [entry["event"]["tool"] for entry in trace["events"]]
            self.assertIn("M9 POST /validate", tools)
            self.assertNotIn("POST /fetch", tools)
            result = client.post(path + "/replay", headers=auth).raise_for_status().json()
            self.assertTrue(result["matches"])

    def test_registered_profile_controls_verdict_and_run_visibility(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            self.assertEqual(client.get("/ready").status_code, 200)
            self.assertEqual(client.post("/validate", json=DRAFT).status_code, 401)
            credentials, auth = self.create_session(client)
            _, other = self.create_session(client)
            self.assertEqual(client.get("/profile", headers=auth).status_code, 404)
            self.assertEqual(
                client.post("/auth/register", json=credentials).status_code, 409
            )
            self.assertEqual(
                client.post(
                    "/auth/login", json={**credentials, "password": token_urlsafe(24)}
                ).status_code,
                401,
            )

            response = client.put("/profile", headers=auth, json=PROFILE)
            self.assertEqual(response.status_code, 200, response.text)
            saved = response.json()
            self.assertEqual(saved["version"], 1)
            self.assertEqual(client.get("/profile", headers=auth).json(), saved)
            self.assertEqual(
                client.put("/profile", headers=auth, json=PROFILE).json(), saved
            )
            spoofed = client.post(
                "/validate", headers=auth, json={**DRAFT, "profile": saved}
            )
            self.assertEqual(spoofed.status_code, 422)

            first = self.validate(client, auth)
            self.assertEqual(first["result"]["verdict"], "GO")
            updated = client.put(
                "/profile", headers=auth, json={**PROFILE, "hours_per_week": 1}
            )
            self.assertEqual(updated.json()["version"], 2)
            second = self.validate(client, auth)
            self.assertEqual(second["result"]["verdict"], "NO-GO")
            self.assertEqual(second["result"]["profile_version"], 2)

            path = f"/runs/{first['run_id']}"
            self.assertEqual(
                client.get(path, headers=auth).json()["result"]["profile_version"], 1
            )
            page = client.get("/runs", headers=auth, params={"limit": 1}).json()
            self.assertEqual(
                [run["run_id"] for run in page["items"]], [second["run_id"]]
            )
            self.assertIn("created_at", page["items"][0])
            next_page = client.get(
                "/runs", headers=auth, params={"offset": page["next_offset"]}
            ).json()
            self.assertEqual(
                [run["run_id"] for run in next_page["items"]], [first["run_id"]]
            )
            self.assertIsNone(next_page["next_offset"])
            self.assertEqual(client.get("/runs", headers=other).json()["items"], [])
            self.assertEqual(client.get("/runs").status_code, 401)
            for endpoint in (path, path + "/events"):
                self.assertEqual(client.get(endpoint, headers=other).status_code, 404)
                self.assertEqual(client.get(endpoint).status_code, 401)
                forged = {**other, "X-Run-Owner": saved["user_id"]}
                self.assertEqual(client.get(endpoint, headers=forged).status_code, 404)
            self.assertEqual(client.post("/auth/logout", headers=auth).status_code, 204)
            self.assertEqual(client.get("/profile", headers=auth).status_code, 401)

    def test_validation_errors_hide_password_input(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            example_password = "0xSdc"
            response = client.post(
                "/auth/register",
                json={
                    "email": "validation@example.com",
                    "password": example_password,
                },
            )
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(example_password, response.text)

    def test_compare_and_apply_what_if_as_new_idea_version(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            _, other = self.create_session(client)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()
            original = self.validate(client, auth)
            thin = self.validate(client, auth, fixture="thin-evidence")
            self.assertEqual(original["version"], 1)
            self.assertEqual(original["result"]["stability"], "BORDERLINE")
            self.assertEqual(original["result"]["score"], 70.5)
            path = f"/ideas/{original['idea_id']}"
            offer = client.get(path + "/whatif", headers=auth).raise_for_status().json()
            self.assertEqual(offer["base_version"], 1)
            self.assertEqual(
                [choice["change_id"] for choice in offer["options"]],
                ["narrow-campus-segment"],
            )
            edit = {"base_version": 1, "change_id": "narrow-campus-segment"}

            self.assertEqual(
                client.get(path + "/versions", headers=other).status_code, 404
            )
            self.assertEqual(
                client.get(path + "/whatif", headers=other).status_code, 404
            )
            self.assertEqual(
                client.post(path + "/whatif", headers=other, json=edit).status_code, 404
            )
            self.assertEqual(client.get("/ideas", headers=other).json()["items"], [])
            no_change = f"/ideas/{thin['idea_id']}/whatif"
            self.assertEqual(client.get(no_change, headers=auth).json()["options"], [])
            self.assertEqual(
                client.post(no_change, headers=auth, json=edit).status_code, 409
            )

            client.put(
                "/profile", headers=auth, json={**PROFILE, "hours_per_week": 1}
            ).raise_for_status()
            barrier = Barrier(2, timeout=5)

            def apply():
                with httpx2.Client(
                    base_url=GATEWAY or "", timeout=12
                ) as request_client:
                    barrier.wait()
                    return request_client.post(
                        path + "/whatif", headers=auth, json=edit
                    )

            with ThreadPoolExecutor(max_workers=2) as workers:
                first = workers.submit(apply)
                second = workers.submit(apply)
                replies = [first.result(), second.result()]
            self.assertEqual(sorted(reply.status_code for reply in replies), [202, 409])
            started = next(
                reply.json() for reply in replies if reply.status_code == 202
            )
            self.assertEqual(started["idea_id"], original["idea_id"])
            self.assertEqual(started["version"], 2)
            revised = self.completed_run(client, auth, started["run_id"])
            self.assertEqual(revised["result"]["score"], 73.5)
            self.assertEqual(revised["result"]["stability"], "STABLE")
            self.assertEqual(revised["profile_version"], 1)
            self.assertIn("read-only CSV importer", revised["idea"])
            reopened = client.get(f"/runs/{original['run_id']}", headers=auth).json()
            self.assertEqual(reopened, original)
            self.assertEqual(
                client.get(path + "/whatif", headers=auth).json()["options"], []
            )

            history = (
                client.get("/ideas", headers=auth).raise_for_status().json()["items"]
            )
            self.assertEqual(
                [idea["idea_id"] for idea in history],
                [original["idea_id"], thin["idea_id"]],
            )
            versions = (
                client.get(path + "/versions", headers=auth)
                .raise_for_status()
                .json()["items"]
            )
            self.assertEqual([item["version"] for item in versions], [2, 1])
            params = {"left": original["run_id"], "right": revised["run_id"]}
            comparison = (
                client.get("/compare", params=params, headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertEqual(len(comparison["dimensions"]), 6)
            competition = next(
                row
                for row in comparison["dimensions"]
                if row["dimension"] == "competition"
            )
            self.assertEqual(
                (competition["left"]["score"], competition["right"]["score"]), (2, 3)
            )
            self.assertEqual(
                client.get("/compare", params=params, headers=other).status_code, 404
            )
            params["right"] = thin["run_id"]
            comparison = (
                client.get("/compare", params=params, headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertEqual(len(comparison["dimensions"]), 6)
            self.assertTrue(
                all(
                    row["right"]["status"] == "abstained"
                    for row in comparison["dimensions"]
                )
            )

    def test_challenge_defends_supported_claim_and_recomputes_unsupported_claim(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            _, other = self.create_session(client)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()
            original = self.validate(client, auth)
            path = f"/ideas/{original['idea_id']}/challenge"
            run_path = f"/runs/{original['run_id']}"
            demand = {"base_version": 1, "dimension": "demand_pain"}
            self.assertEqual(
                client.post(path, headers=other, json=demand).status_code, 404
            )
            self.assertEqual(
                client.get(run_path + "/challenges", headers=other).status_code, 404
            )
            defended = (
                client.post(path, headers=auth, json=demand).raise_for_status().json()
            )
            self.assertEqual(defended["review"]["outcome"], "supported")
            self.assertEqual(
                defended["review"]["supporting_evidence_ids"], ["card-a#c0"]
            )
            self.assertIsNone(defended["new_run"])
            self.assertEqual(client.get(run_path, headers=auth).json(), original)

            risk = {"base_version": 1, "dimension": "risk"}
            barrier = Barrier(2, timeout=5)

            def challenge():
                with httpx2.Client(
                    base_url=GATEWAY or "", timeout=12
                ) as request_client:
                    barrier.wait()
                    return (
                        request_client.post(path, headers=auth, json=risk)
                        .raise_for_status()
                        .json()
                    )

            with ThreadPoolExecutor(max_workers=2) as workers:
                first, second = [workers.submit(challenge) for _ in range(2)]
                removed, duplicate = first.result(), second.result()
            self.assertEqual(removed, duplicate)
            self.assertEqual(removed["review"]["outcome"], "unsupported")
            self.assertEqual(removed["review"]["checked_evidence_ids"], ["card-c#c0"])
            self.assertEqual(removed["new_run"]["version"], 2)
            revised = self.completed_run(client, auth, removed["new_run"]["run_id"])
            self.assertEqual(revised["result"]["verdict"], "INSUFFICIENT_EVIDENCE")
            scores = {slot["dimension"]: slot for slot in revised["result"]["scores"]}
            self.assertEqual(scores["demand_pain"]["score"], 3.5)
            self.assertEqual(scores["risk"]["status"], "abstained")
            self.assertEqual(client.get(run_path, headers=auth).json(), original)
            history = (
                client.get(run_path + "/challenges", headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertEqual(history["items"], [defended, removed])
            versions = (
                client.get(f"/ideas/{original['idea_id']}/versions", headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertEqual([item["version"] for item in versions["items"]], [2, 1])

    def test_discover_filters_niches_drops_duplicate_and_ranks_validated_ideas(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            _, other = self.create_session(client)
            self.assertEqual(client.post("/discover", json={}).status_code, 401)
            self.assertEqual(
                client.post("/discover", headers=auth, json={}).status_code, 404
            )
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()

            general = self.discover(client, auth, niche="")
            self.assertEqual(
                [(idea["title"], idea["decision"]) for idea in general["ideas"]],
                [
                    ("Campus import helper", "GO"),
                    ("Flaky test triage digest", "PIVOT"),
                ],
            )
            self.assertTrue(all(idea["evidence"] for idea in general["ideas"]))
            self.assertTrue(
                any(
                    step["agent"] == "critic"
                    and step["idea"] == "Campus calendar reminders"
                    and "removed" in step["message"]
                    and step["evidence"]
                    for step in general["debate"]
                )
            )
            self.assertEqual(
                client.get(f"/discover/{general['run_id']}", headers=other).status_code,
                404,
            )
            campus = general["ideas"][0]
            verdict = (
                client.get(f"/runs/{campus['run_id']}", headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertEqual(verdict["result"]["verdict"], campus["decision"])
            self.assertEqual(verdict["profile_version"], general["profile_version"])

            education = self.discover(client, auth, niche="Education")
            self.assertEqual(
                [idea["title"] for idea in education["ideas"]], ["Campus import helper"]
            )
            unknown = self.discover(client, auth, niche="horticulture")
            self.assertEqual(unknown["ideas"], [])
            self.assertIn("niche", unknown["summary"])
            client.put(
                "/profile", headers=auth, json={**PROFILE, "hours_per_week": 1}
            ).raise_for_status()
            limited = self.discover(client, auth, niche="")
            self.assertEqual(limited["profile_version"], 2)
            self.assertEqual(limited["ideas"], [])
            self.assertIn("hours", limited["summary"])

    def discover(self, client, headers, *, niche):
        response = client.post("/discover", headers=headers, json={"niche": niche})
        self.assertEqual(response.status_code, 202, response.text)
        path = f"/discover/{response.json()['run_id']}"
        deadline = monotonic() + 8
        while monotonic() < deadline:
            result = client.get(path, headers=headers).raise_for_status().json()
            if result["status"] == "completed":
                return result
            self.assertEqual(result["status"], "running", result)
            sleep(0.1)
        self.fail("Discover did not finish its Validate runs.")

    def test_guided_run_pauses_and_only_records_an_approved_search_once(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            _, other = self.create_session(client)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()

            run_id = self.start_guided(client, auth)
            path = f"/runs/{run_id}"
            self.assertEqual(
                client.post(
                    path + "/approve",
                    headers=auth,
                    json={"decision": "approve"},
                ).status_code,
                409,
            )
            self.assertEqual(
                client.post(
                    path + "/answer",
                    headers=other,
                    json={"audience": "student-clubs"},
                ).status_code,
                404,
            )
            approved_scope = (
                client.post(
                    path + "/answer",
                    headers=auth,
                    json={"audience": "student-clubs"},
                )
                .raise_for_status()
                .json()
            )
            self.assertEqual(approved_scope["status"], "waiting_approval")
            budget = approved_scope["guidance"]["budget"]
            self.assertGreater(
                budget["search"]["cost_cents"], budget["limit"]["cost_cents"]
            )
            self.assertGreater(budget["search"]["pages"], budget["limit"]["pages"])
            self.assertIsNone(approved_scope["result"])
            paused = self.progress(client, path, auth)
            self.assertEqual(
                [event["status"] for event in paused],
                [
                    "waiting_clarification",
                    "waiting_approval",
                ],
            )
            self.assertTrue(all(event["recorded_usage"] is None for event in paused))
            self.assertEqual(
                client.post(
                    path + "/approve",
                    headers=other,
                    json={"decision": "approve"},
                ).status_code,
                404,
            )

            barrier = Barrier(2, timeout=5)

            def approve():
                with httpx2.Client(
                    base_url=GATEWAY or "", timeout=12
                ) as request_client:
                    barrier.wait()
                    return request_client.post(
                        path + "/approve", headers=auth, json={"decision": "approve"}
                    )

            with ThreadPoolExecutor(max_workers=2) as workers:
                first, second = [workers.submit(approve) for _ in range(2)]
                self.assertEqual(
                    (first.result().status_code, second.result().status_code),
                    (200, 200),
                )

            result = self.completed_run(client, auth, run_id)
            self.assertEqual(result["result"]["verdict"], "GO")
            self.assertEqual(result["guidance"]["approval"], "approve")
            self.assertEqual(result["run_id"], run_id)
            events = self.progress(client, path, auth)
            self.assertEqual(
                [
                    event["recorded_usage"]
                    for event in events
                    if event["recorded_usage"]
                ],
                [budget["search"]],
            )
            self.assertTrue(all(event["spend_usd"] == 0 for event in events))
            self.assertEqual(
                client.post(
                    path + "/approve",
                    headers=auth,
                    json={"decision": "decline"},
                ).status_code,
                409,
            )
            self.assertEqual(
                client.post(
                    path + "/answer",
                    headers=auth,
                    json={"audience": "other"},
                ).status_code,
                409,
            )

    def test_decline_and_other_audience_continue_without_recorded_search(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()
            for audience in ("student-clubs", "other"):
                with self.subTest(audience=audience):
                    run_id = self.start_guided(client, auth)
                    path = f"/runs/{run_id}"
                    answer = (
                        client.post(
                            path + "/answer",
                            headers=auth,
                            json={"audience": audience},
                        )
                        .raise_for_status()
                        .json()
                    )
                    if audience == "student-clubs":
                        self.assertEqual(answer["status"], "waiting_approval")
                        client.post(
                            path + "/approve",
                            headers=auth,
                            json={"decision": "decline"},
                        ).raise_for_status()
                    else:
                        self.assertEqual(
                            client.post(
                                path + "/approve",
                                headers=auth,
                                json={"decision": "approve"},
                            ).status_code,
                            409,
                        )
                    result = self.completed_run(client, auth, run_id)
                    self.assertEqual(
                        result["result"]["verdict"], "INSUFFICIENT_EVIDENCE"
                    )
                    self.assertTrue(
                        all(
                            event["recorded_usage"] is None
                            for event in self.progress(client, path, auth)
                        )
                    )

    def start_guided(self, client, headers):
        started = client.post(
            "/validate",
            headers=headers,
            json={**DRAFT, "fixture": "guided-evidence"},
        )
        self.assertEqual(started.status_code, 202, started.text)
        run = started.json()
        self.assertEqual(run["status"], "waiting_clarification")
        return run["run_id"]

    def progress(self, client, path, headers):
        text = client.get(path + "/events", headers=headers).raise_for_status().text
        return [
            json.loads(line[6:])
            for line in text.splitlines()
            if line.startswith("data: ")
        ]

    def test_agentops_dashboard_trace_and_replay_are_owner_scoped(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            _, other = self.create_session(client)
            self.assertEqual(client.get("/metrics").status_code, 401)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()
            paused_id = self.start_guided(client, auth)
            paused = f"/runs/{paused_id}"
            client.post(
                paused + "/answer", headers=auth, json={"audience": "student-clubs"}
            ).raise_for_status()
            self.assertEqual(
                client.post(paused + "/replay", headers=auth).status_code, 409
            )
            waiting = client.get("/metrics", headers=auth).raise_for_status().json()
            self.assertEqual(
                waiting["budget"], {"approved": 0, "declined": 0, "waiting": 1}
            )
            client.post(
                paused + "/approve", headers=auth, json={"decision": "approve"}
            ).raise_for_status()
            finished = self.completed_run(client, auth, paused_id)
            self.assertEqual(finished["result"]["verdict"], "GO")

            reviewed = (
                client.post(
                    f"/ideas/{finished['idea_id']}/challenge",
                    headers=auth,
                    json={"base_version": 1, "dimension": "demand_pain"},
                )
                .raise_for_status()
                .json()
            )
            self.assertGreater(reviewed["duration_ms"], 0)
            before = (
                client.get(paused + "/trace", headers=auth).raise_for_status().json()
            )
            self.assertEqual(before["run"]["run_id"], paused_id)
            self.assertEqual(before["challenges"], [reviewed])
            self.assertTrue(all(step["recorded_at"] for step in before["events"]))
            timed = [
                step["event"]
                for step in before["events"]
                if step["event"]["duration_ms"] is not None
            ]
            self.assertEqual(len(timed), 1)
            self.assertEqual(timed[0]["tool"], "POST /verdict")
            self.assertGreater(timed[0]["duration_ms"], 0)

            replayed = (
                client.post(paused + "/replay", headers=auth).raise_for_status().json()
            )
            self.assertTrue(replayed["matches"])
            self.assertEqual(replayed["changed_fields"], [])
            self.assertEqual(replayed["original"], before["verdict"])
            self.assertEqual(replayed["replayed"], before["verdict"])
            self.assertEqual(client.get(paused + "/trace", headers=auth).json(), before)
            self.assertEqual(
                client.get(paused + "/trace", headers=other).status_code, 404
            )
            self.assertEqual(
                client.post(paused + "/replay", headers=other).status_code, 404
            )
            self.assertEqual(
                client.get("/metrics", headers=other).json()["run_counts"], {}
            )

            metrics = client.get("/metrics", headers=auth).raise_for_status().json()
            self.assertEqual(metrics["run_counts"], {"completed": 1})
            self.assertEqual(metrics["verdict_counts"], {"GO": 1})
            self.assertEqual(
                metrics["budget"], {"approved": 1, "declined": 0, "waiting": 0}
            )
            self.assertEqual(metrics["spend"], {"actual_usd": 0, "recorded_cents": 4})
            self.assertEqual(
                {entry["agent"]: entry["calls"] for entry in metrics["latency"]},
                {
                    "verdict": 1,
                    "critic": 1,
                },
            )
            self.assertEqual(
                [item["run_id"] for item in metrics["recent_runs"]], [paused_id]
            )

    def test_gateway_work_limit_is_per_account_across_sessions(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            credentials, auth = self.create_session(client)
            _, other = self.create_session(client)
            endpoint = f"/runs/{uuid4().hex}/replay"
            for _ in range(20):
                self.assertEqual(client.post(endpoint, headers=auth).status_code, 404)

            reconnect = (
                client.post("/auth/login", json=credentials).raise_for_status().json()
            )
            other_session = {"Authorization": f"Bearer {reconnect['access_token']}"}
            limited = client.post(endpoint, headers=other_session)
            self.assertEqual(limited.status_code, 429)
            self.assertGreaterEqual(int(limited.headers["Retry-After"]), 1)
            self.assertLessEqual(int(limited.headers["Retry-After"]), 60)
            self.assertEqual(client.get("/runs", headers=auth).status_code, 200)
            self.assertEqual(client.post(endpoint, headers=other).status_code, 404)

    def test_verdict_cache_reuses_inputs_but_keeps_run_identity_and_trace(self):
        with httpx2.Client(base_url=GATEWAY or "", timeout=12) as client:
            _, auth = self.create_session(client)
            client.put("/profile", headers=auth, json=PROFILE).raise_for_status()
            first = self.validate(client, auth)
            second = self.validate(client, auth)
            self.assertNotEqual(first["run_id"], second["run_id"])
            self.assertNotEqual(first["idea_id"], second["idea_id"])
            self.assertEqual(first["result"]["score"], second["result"]["score"])
            self.assertEqual(second["result"]["run_id"], second["run_id"])
            self.assertEqual(second["result"]["idea_id"], second["idea_id"])
            trace = (
                client.get(f"/runs/{second['run_id']}/trace", headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertEqual(trace["events"][-1]["event"]["verdict_cache"], "hit")
            replay = (
                client.post(f"/runs/{second['run_id']}/replay", headers=auth)
                .raise_for_status()
                .json()
            )
            self.assertTrue(replay["matches"])
            metrics = client.get("/metrics", headers=auth).raise_for_status().json()
            self.assertEqual(
                (metrics["verdict_cache_hits"], metrics["verdict_cache_misses"]), (1, 1)
            )

    def create_session(self, client):
        credentials = {
            "email": f"scd-{uuid4().hex}@example.com",
            "password": token_urlsafe(24),
        }
        response = client.post("/auth/register", json=credentials)
        self.assertEqual(response.status_code, 201, response.text)
        response = client.post("/auth/login", json=credentials)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers.get("cache-control"), "no-store")
        return credentials, {
            "Authorization": f"Bearer {response.json()['access_token']}"
        }

    def validate(self, client, headers, fixture="portfolio"):
        response = client.post(
            "/validate", headers=headers, json={**DRAFT, "fixture": fixture}
        )
        self.assertEqual(response.status_code, 202, response.text)
        return self.completed_run(client, headers, response.json()["run_id"])

    def completed_run(self, client, headers, run_id):
        path = f"/runs/{run_id}"
        events = client.get(path + "/events", headers=headers)
        self.assertEqual(events.status_code, 200, events.text)
        self.assertIn('"status":"completed"', events.text)
        self.assertIn("id: 1\n", events.text)
        replay = client.get(path + "/events", headers={**headers, "Last-Event-ID": "2"})
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertNotIn("id: 2\n", replay.text)
        self.assertIn("id: 3\n", replay.text)
        return client.get(path, headers=headers).json()
