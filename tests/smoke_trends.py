"""Refresh M7 twice and resolve its live representative and gap citations through M6."""

import json
import os
import statistics
import time

import httpx2

from contracts.knowledge import SearchHit
from contracts.trends import AnalysisReport, GapResponse, NicheDetail, NicheList
from contracts.verdict import EvidenceItem


def main() -> None:
    with (
        httpx2.Client(base_url="http://127.0.0.1:8000", timeout=105, trust_env=False) as trends,
        httpx2.Client(base_url="http://kb:8000", timeout=8, trust_env=False) as kb,
    ):
        reader = {"Authorization": "Bearer " + os.environ["TRENDS_API_TOKEN"]}
        writer = {"Authorization": "Bearer " + os.environ["TRENDS_REFRESH_TOKEN"]}
        evidence_auth = {"Authorization": "Bearer " + os.environ["KB_API_TOKEN"]}
        body = {"scope": {"kind": "job", "id": "phase3-trends-smoke"}}
        first = AnalysisReport.model_validate_json(
            trends.post("/refresh", json=body, headers=writer).raise_for_status().content,
        )
        second = AnalysisReport.model_validate_json(
            trends.post("/refresh", json=body, headers=writer).raise_for_status().content,
        )
        assert first.analysis_id == second.analysis_id
        assert first.niches == second.niches and first.classifications == second.classifications
        assert first.cards == first.assigned + first.unassigned
        trends.get("/ready").raise_for_status()
        times = []
        for _ in range(5):
            start = time.perf_counter()
            reply = trends.get("/niches", params={"limit": 40}, headers=reader).raise_for_status()
            times.append((time.perf_counter() - start) * 1000)
        listed = NicheList.model_validate_json(reply.content)
        citations: dict[str, EvidenceItem] = {}
        examples = []
        examples_gaps = []
        for item in listed.niches:
            detail = NicheDetail.model_validate_json(
                trends.get(f"/niches/{item.niche_id}", headers=reader).raise_for_status().content,
            )
            for example in detail.examples:
                if example.citation is not None:
                    citations[example.citation.evidence_id] = example.citation
            if detail.examples and detail.examples[0].citation:
                first_citation = detail.examples[0].citation
                examples.append((item.label, first_citation.evidence_id, str(first_citation.url)))
            offset = 0
            while True:
                gaps = GapResponse.model_validate_json(trends.get(
                    f"/niches/{item.niche_id}/gaps", params={"limit": 40, "offset": offset}, headers=reader,
                ).raise_for_status().content)
                for gap in gaps.gaps:
                    if len(examples_gaps) < 5:
                        examples_gaps.append((item.label, gap.gap_id, gap.kind, gap.description, gap.independent_sources))
                    for signal in [*gap.evidence, *gap.counterevidence]:
                        assert signal.claim_excerpt in signal.evidence.quote
                        citations[signal.evidence.evidence_id] = signal.evidence
                if gaps.next_offset is None:
                    break
                offset = gaps.next_offset
        for expected in citations.values():
            hit = SearchHit.model_validate_json(kb.get(
                f"/evidence/{expected.evidence_id}", headers=evidence_auth,
            ).raise_for_status().content)
            assert expected == hit.evidence, expected.evidence_id
        print(json.dumps({
            "report": first.model_dump(mode="json"), "repeat_elapsed_ms": second.elapsed_ms,
            "verified_citations": len(citations), "median_list_ms": round(statistics.median(times), 2),
            "examples": examples, "example_gaps": examples_gaps,
        }, indent=2))


if __name__ == "__main__":
    main()
