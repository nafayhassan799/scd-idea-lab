"""Request one authenticated refresh from the internal M7 service."""

import argparse
import os
from datetime import date
from urllib.parse import urlsplit
from uuid import uuid4

import httpx2

from contracts.scouting import Scope
from contracts.trends import AnalysisReport, RefreshRequest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", default=f"m7-{uuid4().hex}")
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    body = RefreshRequest(scope=Scope(kind="job", id=args.job_id), as_of=args.as_of)
    url = os.getenv("TRENDS_URL", "http://127.0.0.1:8000")
    target = urlsplit(url)
    if (
        target.scheme != "http" or target.hostname not in {"trends", "trends-refresh", "127.0.0.1"}
        or target.username is not None or target.password is not None
        or target.path not in {"", "/"} or target.query or target.fragment
    ):
        parser.error("Use the internal M7 service or a loopback address.")
    with httpx2.Client(
        base_url=url, timeout=105, trust_env=False, follow_redirects=False,
        headers={"Authorization": "Bearer " + os.environ["TRENDS_REFRESH_TOKEN"]},
    ) as client:
        response = client.post("/refresh", json=body.model_dump(mode="json"))
        response.raise_for_status()
        result = AnalysisReport.model_validate_json(response.content)
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
