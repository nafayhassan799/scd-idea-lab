"""Acquire bounded evidence from authenticated M6 and optional M7 APIs."""

import asyncio
from dataclasses import dataclass, field
from typing import Literal, TypeVar
from urllib.parse import quote, urlsplit

import httpx2
from pydantic import BaseModel, ValidationError

from contracts.knowledge import SearchHit, SearchRequest, SearchResponse
from contracts.trends import GapResponse, KnowledgeRevision, TrendResponse
from contracts.validation_scoring import EvidenceSummary, ValidationRequest
from contracts.verdict import EvidenceItem
from services.validation_scorers.features import mentions, passages, terms

Schema = TypeVar("Schema", bound=BaseModel)


class KnowledgeUnavailable(Exception):
    pass


class InvalidCitation(Exception):
    pass


class RevisionChanged(Exception):
    pass


def internal_url(url: str, service: str) -> str:
    target = urlsplit(url)
    if (
        target.scheme != "http" or target.hostname not in {service, "127.0.0.1"}
        or target.username is not None or target.password is not None
        or target.path not in {"", "/"} or target.fragment or target.query
    ):
        raise ValueError(f"Use the internal {service} service or a loopback test address.")
    return url


@dataclass
class Observation:
    state: KnowledgeRevision | None = None
    hits: list[SearchHit] = field(default_factory=list)
    status: Literal["verified", "partial", "unavailable"] = "unavailable"
    searches: int = 0
    checks: int = 0
    retries: int = 0
    trend: TrendResponse | None = None
    gaps: GapResponse | None = None
    trends_status: Literal["not_requested", "available", "unavailable"] = "not_requested"

    def coverage(self) -> EvidenceSummary:
        return EvidenceSummary(
            status=self.status,
            independent_sources=len({hit.evidence.independent_source_id for hit in self.hits}),
            platforms=len({hit.evidence.source.casefold() for hit in self.hits}),
            retrieval_calls=self.searches, citation_checks=self.checks, retries=self.retries,
            trends_status=self.trends_status,
            trends_analysis_id=self.trend.analysis_id if self.trend else None,
            trend_classification=self.trend.comparison.classification if self.trend else None,
            gap_status=self.gaps.status if self.gaps else None,
        )

    def unavailable(self) -> None:
        self.state = None
        self.hits.clear()
        self.status = "unavailable"
        self.trend = None
        self.gaps = None
        if self.trends_status != "not_requested":
            self.trends_status = "unavailable"


class EvidenceReader:
    def __init__(self, kb: httpx2.AsyncClient, trends: httpx2.AsyncClient | None = None):
        self.kb = kb
        self.trends = trends
        self.lookups = asyncio.Semaphore(12)

    async def ready(self) -> bool:
        try:
            await self.state(Observation())
        except KnowledgeUnavailable:
            return False
        return True

    @staticmethod
    async def read(client: httpx2.AsyncClient, model: type[Schema], path: str, *,
                   body: dict | None = None, params: dict[str, str] | None = None) -> Schema | None:
        try:
            if body is None:
                response = await client.get(path, params=params)
            else:
                response = await client.post(path, json=body, params=params)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return model.model_validate_json(response.content)
        except (httpx2.HTTPError, ValidationError) as exc:
            raise KnowledgeUnavailable from exc

    async def state(self, result: Observation) -> KnowledgeRevision:
        for attempt in range(2):
            try:
                state = await self.read(self.kb, KnowledgeRevision, "/revision")
                if state is None:
                    raise KnowledgeUnavailable
                return state
            except KnowledgeUnavailable:
                if attempt:
                    raise
                result.retries += 1
        raise AssertionError("revision read exhausted")

    async def niche(self, request: ValidationRequest, result: Observation) -> list[EvidenceItem]:
        wanted = request.evidence.niche_id
        if wanted is None:
            return []
        result.trends_status = "unavailable"
        state = result.state
        if self.trends is None or state is None:
            return []
        params = {"scope_id": request.scope.id, "scope_kind": request.scope.kind}
        if request.parent_step:
            params["parent_step"] = request.parent_step
        try:
            trend = await self.read(self.trends, TrendResponse, f"/niches/{wanted}/trends", params=params)
            if trend is None or trend.index_revision != state.index_revision:
                return []
            gaps = await self.read(
                self.trends, GapResponse, f"/niches/{wanted}/gaps",
                params={**params, "analysis_id": trend.analysis_id, "limit": "4"},
            )
        except KnowledgeUnavailable:
            return []
        if gaps is None or gaps.index_revision != state.index_revision or gaps.analysis_id != trend.analysis_id:
            return []
        result.trend, result.gaps, result.trends_status = trend, gaps, "available"
        return [item.evidence for gap in gaps.gaps for item in (*gap.evidence, *gap.counterevidence)][:6]

    async def collect(self, request: ValidationRequest, result: Observation) -> None:
        if request.evidence.niche_id:
            result.trends_status = "unavailable"
        try:
            async with asyncio.timeout(7):
                await self._collect(request, result)
        except (TimeoutError, KnowledgeUnavailable):
            result.unavailable()

    async def _collect(self, request: ValidationRequest, result: Observation) -> None:
        supplied = {item.evidence_id: item for item in request.evidence.citations}
        result.state = await self.state(result)
        expected = request.evidence.index_revision
        if expected is not None and expected != result.state.index_revision:
            raise RevisionChanged
        result.status = "verified"
        candidates = dict(supplied)
        source_conflict = False

        def capture(expected_evidence: EvidenceItem) -> None:
            nonlocal source_conflict
            previous = candidates.setdefault(expected_evidence.evidence_id, expected_evidence)
            source_conflict |= previous != expected_evidence and expected_evidence.evidence_id not in supplied

        async def search(text: str) -> SearchResponse | None:
            query = SearchRequest(
                scope=request.scope, parent_step=request.parent_step, query=text, limit=request.evidence.retrieval_limit,
            )
            result.searches += 1
            try:
                return await self.read(self.kb, SearchResponse, "/search", body=query.model_dump(mode="json"))
            except KnowledgeUnavailable:
                return None

        jobs = [asyncio.create_task(search(text)) for text in request.evidence.retrieval_queries]
        niche = asyncio.create_task(self.niche(request, result))
        try:
            readings = await asyncio.gather(*jobs)
            niche_evidence = await niche
        finally:
            for task in [*jobs, niche]:
                if not task.done():
                    task.cancel()
        for found in readings:
            if found is None:
                result.status = "partial"
            elif found.index_revision != result.state.index_revision or found.model_revision != result.state.model_revision:
                raise RevisionChanged
            else:
                for hit in found.hits[:request.evidence.retrieval_limit]:
                    capture(hit.evidence)
        for item in niche_evidence:
            capture(item)

        async def verify(expected_evidence: EvidenceItem) -> tuple[SearchHit | None, bool]:
            async with self.lookups:
                result.checks += 1
                try:
                    hit = await self.read(
                        self.kb, SearchHit, f"/evidence/{quote(expected_evidence.evidence_id, safe='')}",
                    )
                except KnowledgeUnavailable:
                    # A timeout means unresolved dependency, not a proven invalid citation.
                    return None, False
            return hit, True

        checked = await asyncio.gather(*(verify(item) for item in candidates.values()))
        if await self.state(result) != result.state or source_conflict:
            raise RevisionChanged
        for expected_evidence, (resolved_hit, resolved) in zip(candidates.values(), checked, strict=True):
            if not resolved:
                result.status = "partial"
                continue
            if resolved_hit is None or resolved_hit.evidence != expected_evidence:
                if expected_evidence.evidence_id in supplied:
                    raise InvalidCitation
                result.status = "partial"
                continue
            text = " ".join(passages(resolved_hit.evidence.quote))
            relevant = any(mentions(text, label) for label in [request.idea.audience, *request.idea.core_features])
            dependency = any(terms(resolved_hit.name) == terms(value) for value in request.idea.dependencies)
            if text and (relevant or dependency):
                result.hits.append(resolved_hit)
