"""Admit a finite source plan, then collect its snapshots through M4."""

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import httpx2

from contracts.scouting import (
    SOURCES,
    BudgetRequest,
    Scope,
    ScoutRequest,
    ScoutResponse,
    Source,
)

NICHES = (
    "accessibility testing", "annotation platform", "appointment scheduling", "asset management",
    "budget planner", "calendar automation", "collaborative editing", "community management",
    "content management", "customer support", "data catalog", "data visualization",
    "decision support", "design tools", "document collaboration", "ecommerce analytics",
    "education platform", "energy monitoring", "event registration", "expense tracking",
    "feedback collection", "file organization", "form builder", "inventory management",
    "issue tracking", "knowledge base", "language learning", "local search",
    "meeting scheduler", "project management", "research notebook", "workflow automation",
    "survey platform", "task scheduling", "translation management", "time tracking",
)
NPM_PAGES = 6
GAPS: dict[Source, float] = {"hackernews": 32, "github": 8.0, "npm": 2.15}


def plan(batch: str, sample: bool = False) -> list[tuple[str, ScoutRequest]]:
    size = 3 if sample else 20
    requests = [
        (f"hn-{offset}", ScoutRequest(
            scope=Scope(kind="job", id=f"{batch}-hn-{offset}"), sources=["hackernews"],
            limit_per_source=3 if sample else 12, hn_offset=offset,
        ))
        for offset in (range(1) if sample else range(0, 120, 12))
    ]
    for index, query in enumerate(NICHES[:1] if sample else NICHES):
        for source in ("github", "npm"):
            scope = Scope(kind="job", id=f"{batch}-{source}-{index}")
            for page in range(1 if sample or source == "github" else NPM_PAGES):
                requests.append((f"{source}-{index}-{page}", ScoutRequest.model_validate({
                    "scope": scope.model_dump(), "sources": [source], "query": query,
                    "limit_per_source": size, "npm_offset": page * size,
                })))
    return requests


def admit(batch: str, sample: bool) -> None:
    with httpx2.Client(
        base_url="http://127.0.0.1:8008", timeout=8, trust_env=False,
        headers={"Authorization": "Bearer " + os.environ["TOOLS_BUDGET_TOKEN"]},
    ) as client:
        scopes = {request.scope.id: request for _, request in plan(batch, sample)}
        for request in scopes.values():
            source = request.sources[0]
            pages = {"hackernews": 26, "github": 3, "npm": 14}[source]
            body = BudgetRequest(
                scope=request.scope, pages=pages, steps=pages * 2, approval_id=f"approved-{batch}",
            )
            client.put("/budgets", json=body.model_dump(mode="json")).raise_for_status()
    print(f"Admitted {len(scopes)} fixed scopes for {batch}", flush=True)


def collect(batch: str, snapshot: Path, sample: bool) -> None:
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    requests = plan(batch, sample)
    done: set[str] = set()
    if snapshot.exists():
        lines = snapshot.read_bytes().splitlines(keepends=True)
        if lines and not lines[-1].endswith(b"\n"):
            # Only a torn final append can be discarded on resume.
            with snapshot.open("r+b") as stream:
                stream.truncate(sum(map(len, lines[:-1])))
            lines.pop()
        for line in lines:
            item = json.loads(line)
            if item["batch"] != batch:
                raise ValueError("A snapshot belongs to one collection batch.")
            if item["complete"]:
                done.add(item["key"])
    lock = Lock()
    headers = {"Authorization": "Bearer " + os.environ["SCOUTS_API_TOKEN"]}

    def provider(source: Source) -> None:
        with httpx2.Client(
            base_url="http://scouts:8000", headers=headers, timeout=55, trust_env=False, follow_redirects=False,
        ) as client:
            next_request = 0.0
            for key, request in requests:
                if request.sources[0] != source or key in done:
                    continue
                time.sleep(max(0.0, next_request - time.monotonic()))
                next_request = time.monotonic() + (0 if sample else GAPS[source])
                reply = client.post("/scout", json=request.model_dump(mode="json"))
                reply.raise_for_status()
                response = ScoutResponse.model_validate_json(reply.content)
                if response.scope != request.scope or [item.source for item in response.sources] != [source]:
                    raise ValueError("Scout response does not match the planned scope and source.")
                status = response.sources[0]
                complete = status.status == "fresh" and not status.errors
                row = {
                    "batch": batch, "key": key, "complete": complete,
                    "request": request.model_dump(mode="json"), "response": response.model_dump(mode="json"),
                }
                with lock, snapshot.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                    error_codes = ",".join(error.code for error in status.errors)
                    print(f"{key} {status.status} {len(status.records)} {error_codes}", flush=True)
                if any(error.code in {"budget_exhausted", "budget_unregistered", "approval_required"}
                       for error in status.errors):
                    raise ValueError(f"Scope {request.scope.id} needs operator review.")
                if status.errors:
                    backoff = max((error.retry_after_seconds or 0) for error in status.errors)
                    if backoff > 120:
                        return  # Keep the failed checkpoint for a later resume.
                    next_request = max(next_request, time.monotonic() + backoff)
                if status.has_more is False and source == "hackernews" and complete:
                    break


    with ThreadPoolExecutor(max_workers=3) as executor:
        for result in executor.map(provider, SOURCES):
            assert result is None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["admit", "collect"])
    parser.add_argument("--batch", required=True)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    if not 1 <= len(args.batch) <= 48:
        parser.error("Choose a batch ID of at most 48 characters.")
    if args.action == "admit":
        admit(args.batch, args.sample)
    elif args.snapshot is None:
        parser.error("--snapshot is required for collection.")
    else:
        collect(args.batch, args.snapshot, args.sample)


if __name__ == "__main__":
    main()
