"""Scheduled-job entry point for a job already admitted by the M5 budget issuer."""

import argparse
import os
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from contracts.scouting import SOURCES, BudgetRequest, ScoutRequest
from services.scouts.client import ToolClient
from services.scouts.collect import Scouts
from services.source_api import valid_token


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--admit-scheduled-budget", action="store_true")
    parser.add_argument("--source", action="append", choices=SOURCES)
    parser.add_argument("--query", default="developer tools")
    parser.add_argument("--limit", default=3, type=int)
    parser.add_argument("--npm-offset", default=0, type=int)
    args = parser.parse_args(argv)
    try:
        request = ScoutRequest.model_validate({
            "scope": {"kind": "job", "id": args.job_id},
            "sources": args.source or list(SOURCES),
            "query": args.query, "limit_per_source": args.limit, "npm_offset": args.npm_offset,
        })
        client = ToolClient.from_env()
    except (ValidationError, ValueError):
        parser.error("Invalid job options or missing Tool Layer configuration.")
    try:
        if args.admit_scheduled_budget:
            token = os.getenv("TOOLS_BUDGET_TOKEN", "")
            if not valid_token(token):
                parser.error("Configure the scheduled Job budget token.")
            budget = BudgetRequest(scope=request.scope, pages=8, steps=8)
            reply = client.http.put(
                "/budgets", json=budget.model_dump(mode="json"),
                headers={"Authorization": f"Bearer {token}"}, timeout=8,
            )
            if reply.status_code != 200:
                print(f"Scheduled budget admission failed (HTTP {reply.status_code}).", file=sys.stderr)
                return 2
        result = Scouts(client).collect(request)
    finally:
        client.http.close()
    print(result.model_dump_json())
    return 0 if any(source.status != "unavailable" for source in result.sources) else 2


if __name__ == "__main__":
    sys.exit(main())
