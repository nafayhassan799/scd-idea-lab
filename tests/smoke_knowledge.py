"""Opt-in smoke against the running internal M6 API and the local live corpus."""

import argparse
import os
from uuid import uuid4

import httpx2

from contracts.knowledge import SearchHit, SearchResponse


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="track household spending and recurring budget expenses")
    parser.add_argument("--min-cards", type=int, default=1500)
    parser.add_argument("--min-sources", type=int, default=3)
    args = parser.parse_args()
    authenticated = {"Authorization": "Bearer " + os.environ["KB_API_TOKEN"]}
    with httpx2.Client(
        base_url="http://127.0.0.1:8000", timeout=12, trust_env=False, headers=authenticated,
    ) as client:
        for path in ("/health", "/ready"):
            client.get(path).raise_for_status()
        payload = {
            "scope": {"kind": "job", "id": f"knowledge-smoke-{uuid4().hex}"},
            "query": args.query, "limit": 5,
        }
        first = SearchResponse.model_validate_json(client.post("/search", json=payload).raise_for_status().content)
        second = SearchResponse.model_validate_json(client.post("/search", json=payload).raise_for_status().content)
        assert first.hits and first.hits == second.hits and second.cache_hit
        for hit in first.hits:
            stored = SearchHit.model_validate_json(
                client.get(f"/evidence/{hit.evidence.evidence_id}").raise_for_status().content,
            )
            assert stored.evidence == hit.evidence
            print(f"{hit.evidence.evidence_id} {hit.evidence.card_id} {hit.evidence.source} {hit.evidence.url}")
        metrics = client.get("/metrics").raise_for_status().json()
        assert metrics["counts"]["cards"] >= args.min_cards
        assert len(metrics["source_coverage"]) >= args.min_sources
        assert first.index_revision == metrics["index_revision"]
        print(
            f"{first.index_revision} first={first.latency_ms}ms cache_hit={first.cache_hit}, "
            f"repeat={second.latency_ms}ms cache_hit={second.cache_hit}"
        )
        print(metrics["counts"])
        print(metrics["source_coverage"])
        print(metrics["source_health"])


if __name__ == "__main__":
    main()
