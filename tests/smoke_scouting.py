"""Opt-in smoke against running M4/M5 and their live providers."""

import argparse
import json
import os
import subprocess
import sys
from uuid import uuid4

import httpx2

from contracts.scouting import (
    BudgetRequest,
    BudgetStatus,
    Scope,
    ScoutRequest,
    ScoutResponse,
)

INSIDE_SCOUTS = """
import json
import os
import sys
import httpx2

with httpx2.Client(base_url="http://127.0.0.1:8000", timeout=55, trust_env=False) as client:
    probes = {path: client.get(path).status_code for path in ("/health", "/ready")}
    auth = {"Authorization": "Bearer " + os.environ["SCOUTS_API_TOKEN"]}
    result = client.post("/scout", headers=auth, json=json.load(sys.stdin))
    result.raise_for_status()
    print(json.dumps({"probes": probes, "result": result.json()}))
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="task scheduling")
    parser.add_argument("--limit", default=2, type=int, choices=range(1, 5))
    parser.add_argument("--scouts-container", help="Run M4 requests inside its isolated Docker container.")
    args = parser.parse_args()
    scope = Scope(kind="job", id=f"smoke-{uuid4().hex}")
    budget = BudgetRequest(scope=scope).model_dump(mode="json")
    scout = ScoutRequest(scope=scope, query=args.query, limit_per_source=args.limit).model_dump(mode="json")
    print(f"Smoke job {scope.id}")

    with httpx2.Client(trust_env=False, timeout=55) as client:
        for probe in ("/health", "/ready"):
            response = client.get(f"http://127.0.0.1:8008{probe}")
            response.raise_for_status()
            print(f"M5 {probe} {response.status_code}", flush=True)

        budget_auth = {"Authorization": "Bearer " + os.environ["TOOLS_BUDGET_TOKEN"]}
        budget_url = "http://127.0.0.1:8008/budgets"
        client.put(budget_url, headers=budget_auth, json=budget).raise_for_status()
        if args.scouts_container:
            command = ["docker", "exec", "-i", args.scouts_container, "python", "-c", INSIDE_SCOUTS]
            collected = subprocess.run(
                command, input=json.dumps(scout), text=True, capture_output=True, check=True, timeout=65,
            )
            data = json.loads(collected.stdout)
            for path, status in data["probes"].items():
                print(f"M4 {path} {status}")
                if status != 200:
                    return 2
            result = ScoutResponse.model_validate(data["result"])
        else:
            scout_url = "http://127.0.0.1:8009"
            for probe in ("/health", "/ready"):
                response = client.get(scout_url + probe)
                response.raise_for_status()
                print(f"M4 {probe} {response.status_code}")
            scout_auth = {"Authorization": "Bearer " + os.environ["SCOUTS_API_TOKEN"]}
            reply = client.post(scout_url + "/scout", headers=scout_auth, json=scout)
            reply.raise_for_status()
            result = ScoutResponse.model_validate_json(reply.content)
        remaining = client.put(budget_url, headers=budget_auth, json=budget)
        remaining.raise_for_status()
        usage = BudgetStatus.model_validate_json(remaining.content)

    print(f"Recorded {usage.pages_used} upstream attempts and {usage.steps_used} M5 fetch steps")
    for source in result.sources:
        errors = ", ".join(error.code for error in source.errors) or "none"
        print(f"{source.source}: {source.status}, {len(source.records)} records, errors={errors}")
        for record in source.records:
            print(f"  {record.record_id} {record.url} fetched={record.fetched_at.isoformat()}")
    return 0 if usage.pages_used and all(
        source.status == "fresh" and source.records and not source.errors for source in result.sources
    ) else 2


if __name__ == "__main__":
    sys.exit(main())
