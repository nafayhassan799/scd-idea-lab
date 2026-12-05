"""Capture live M9 scores in Compose and submit those exact requests to M11."""

import argparse
import json
import os
import statistics
import time
from pathlib import Path

import httpx2

from contracts.knowledge import SearchHit
from contracts.validation_scoring import ValidationRequest, ValidationResponse
from contracts.verdict import Dimension, ScoredDimension, VerdictResponse

IDEA = {
    "idea_id": "live-student-scheduler",
    "version": 1,
    "title": "Scheduled jobs for student societies",
    "summary": "Build a laptop-hosted scheduler for student societies with task scheduling and configurable retry.",
    "audience": "student societies",
    "core_features": ["task scheduling", "retry"],
    "differentiators": ["offline operation"],
    "required_skills": ["JavaScript", "Node.js"],
    "learning_targets": ["JavaScript", "retry"],
    "dependencies": ["advanced-cron-scheduler"],
    "complexity": "moderate",
    "delivery": "hosted",
}
QUERIES = ["advanced task scheduling retry timezone Node.js", "task scheduling worker retry jobs cron"]
PROFILES = {
    "portfolio": {
        "user_id": "demo-student", "version": 1, "skills": ["Node.js"],
        "hours_per_week": 12, "weeks_available": 9, "team_size": 2, "compute": "laptop",
        "goal": "portfolio", "interests": ["JavaScript", "retry"],
    },
    "time_constrained": {
        "user_id": "demo-student", "version": 2, "skills": ["Node.js", "JavaScript"],
        "hours_per_week": 1, "weeks_available": 3, "team_size": 4, "compute": "laptop",
        "goal": "course_project", "interests": ["accessibility"],
    },
}


def capture() -> None:
    measured = {}
    with (
        httpx2.Client(
            base_url="http://127.0.0.1:8000", timeout=15, trust_env=False,
            headers={"Authorization": "Bearer " + os.environ["VALIDATION_API_TOKEN"]},
        ) as validation,
        httpx2.Client(
            base_url="http://kb:8000", timeout=5, trust_env=False,
            headers={"Authorization": "Bearer " + os.environ["KB_API_TOKEN"]},
        ) as kb,
    ):
        validation.get("/ready").raise_for_status()
        view = kb.get("/revision").raise_for_status().json()
        checked = set()
        for key in [*PROFILES, "thin"]:
            evidence = {"index_revision": view["index_revision"]}
            if key != "thin":
                evidence.update({
                    "niche_id": "niche_planning_v1", "retrieval_queries": QUERIES, "retrieval_limit": 8,
                })
            request = ValidationRequest.model_validate({
                "scope": {"kind": "run", "id": f"phase4-{key}"},
                "parent_step": "live-smoke",
                "idea": IDEA,
                "profile": PROFILES.get(key, PROFILES["portfolio"]),
                "evidence": evidence,
            }).model_dump(mode="json")
            timings = []
            for _ in range(3):
                start = time.perf_counter()
                payload = validation.post("/validate", json=request).raise_for_status().content
                timings.append((time.perf_counter() - start) * 1000)
            result = ValidationResponse.model_validate_json(payload)
            assert result.index_revision == view["index_revision"]
            assert {item.dimension for item in result.verdict_request.scores} == set(Dimension)
            for citation in result.verdict_request.evidence:
                if citation.evidence_id in checked:
                    continue
                linked = SearchHit.model_validate_json(kb.get(
                    f"/evidence/{citation.evidence_id}",
                ).raise_for_status().content)
                assert linked.evidence == citation
                checked.add(citation.evidence_id)
            counts = result.coverage
            assert counts.platforms == len({item.source for item in result.verdict_request.evidence})
            assert counts.independent_sources == len(
                {item.independent_source_id for item in result.verdict_request.evidence},
            )
            if key != "thin":
                assert counts.retrieval_calls == 2 and counts.status == "verified"
                assert counts.trends_status == "available"
            else:
                assert len(result.additional_evidence) == 6 and not result.verdict_request.evidence
            measured[key] = {
                "response": result.model_dump(mode="json"), "median_ms": round(statistics.median(timings), 2),
            }
        print(json.dumps({"cases": measured, "verified_unique_citations": len(checked),
                          "metrics": validation.get("/metrics").raise_for_status().json()}, indent=2))


def replay(path: Path) -> None:
    # Use the existing M11 HTTP application through its ASGI test transport.
    from fastapi.testclient import TestClient

    from services.verdict.main import app

    report = json.loads(path.read_text(encoding="utf-8-sig"))
    overview = {}
    with TestClient(app) as engine:
        for name, case in report["cases"].items():
            scoring = ValidationResponse.model_validate(case["response"])
            body = scoring.verdict_request.model_dump(mode="json")
            result = VerdictResponse.model_validate_json(
                engine.post("/verdict", json=body).raise_for_status().content,
            )
            assert scoring.idea_version == result.version
            assert scoring.profile_version == result.profile_version
            assert scoring.verdict_request.evidence == result.evidence
            overview[name] = {
                "scores": {item.dimension: item.score if isinstance(item, ScoredDimension) else "abstained"
                           for item in scoring.verdict_request.scores},
                "effort_hours": scoring.verdict_request.estimated_effort.hours
                if scoring.verdict_request.estimated_effort else None,
                "worker_ms": {item.worker: item.latency_ms for item in scoring.workers},
                "coverage": scoring.coverage.model_dump(mode="json"),
                "evidence": [(item.evidence_id, str(item.url)) for item in scoring.verdict_request.evidence],
                "median_ms": case["median_ms"],
                "verdict": result.verdict.value,
                "reason": result.reason,
                "gates": {gate.gate: gate.status for gate in result.gates},
            }
    assert overview["portfolio"]["scores"]["feasibility"] > overview["time_constrained"]["scores"]["feasibility"]
    assert overview["portfolio"]["scores"]["learning"] > overview["time_constrained"]["scores"]["learning"]
    print(json.dumps({"cases": overview, "verified_unique_citations": report["verified_unique_citations"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay:
        replay(args.replay)
    else:
        capture()
