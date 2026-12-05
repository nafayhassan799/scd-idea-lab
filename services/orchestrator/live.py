"""Coordinate bounded public search and real evidence scoring for a saved run."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from os import environ
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import httpx2

from contracts.guidance import GuidedBudget, Usage
from contracts.scouting import BudgetRequest, BudgetStatus, FetchResponse, NpmSearch
from contracts.validation import ValidateInput
from contracts.validation_scoring import (
    DETERMINISTIC_SCORER,
    ClaimAudit,
    EvidenceRequest,
    Proposal,
    RevisionScoring,
    ValidationRequest,
    ValidationResponse,
    WorkerResponse,
)
from contracts.verdict import (
    Abstention,
    Dimension,
    DimensionResult,
    ScoredDimension,
    VerdictRequest,
)
from services.kb.discussion_policy import DiscussionPolicy
from services.source_api import valid_token

if TYPE_CHECKING:
    from services.orchestrator.repository import Claim, PostgresRuns

LIVE_BUDGET = GuidedBudget(
    version="live-npm-v1",
    limit=Usage(pages=0, steps=0, tokens=0, cost_cents=0),
    search=Usage(pages=2, steps=1, tokens=0, cost_cents=0),
)
DISCUSSION_COLLECTION_SECONDS = 90


@dataclass(frozen=True)
class LiveServices:
    scorer: str
    score_token: str
    tools: str
    budget_token: str
    fetch_token: str
    score_seconds: float = 15
    discussion_write_token: str = ""
    kb_url: str = "http://kb:8000"
    discussion_policy: DiscussionPolicy | None = None

    @property
    def lease_seconds(self) -> float:
        # Allow the optional M5 search, the M11 call and persistence within one lease.
        collection = DISCUSSION_COLLECTION_SECONDS if self.discussion_policy is not None else 0
        return max(60, self.score_seconds + 45) + collection

    @classmethod
    def configured(cls) -> LiveServices | None:
        scorer = environ.get("VALIDATION_SCORER_URL")
        if not scorer:
            return None
        worker_seconds = environ.get("VALIDATION_MODEL_WORKER_SECONDS")
        score_seconds = 15.0
        if worker_seconds is not None:
            worker_deadline = float(worker_seconds)
            if not 5 <= worker_deadline <= 120:
                raise ValueError("Live model scoring requires a worker deadline of 5 to 120 seconds.")
            # Allow evidence verification, including a retry if the index changes.
            score_seconds = worker_deadline + 20
        discussion_enabled = environ.get("DISCUSSION_COLLECTION_ENABLED") == "1"
        policy = None
        if discussion_enabled:
            policy_path = environ.get("DISCUSSION_POLICY", "")
            if not policy_path:
                raise ValueError("Discussion collection requires a reviewed source policy.")
            policy = DiscussionPolicy.load(Path(policy_path))
        settings = cls(
            scorer, environ.get("VALIDATION_API_TOKEN", ""), environ.get("TOOLS_API_URL", "http://tools:8000"),
            environ.get("TOOLS_BUDGET_TOKEN", ""), environ.get("TOOLS_FETCH_TOKEN", ""),
            score_seconds=score_seconds,
            discussion_write_token=environ.get("KB_DISCUSSION_TOKEN", "") if discussion_enabled else "",
            kb_url=environ.get("KB_API_URL", "http://kb:8000"),
            discussion_policy=policy,
        )
        if not all(valid_token(token) for token in (settings.score_token, settings.budget_token, settings.fetch_token)):
            raise ValueError("Live validation requires scorer, budget and fetch credentials.")
        if settings.discussion_write_token and (
            not valid_token(settings.discussion_write_token)
            or settings.discussion_write_token in {settings.score_token, settings.budget_token, settings.fetch_token}
        ):
            raise ValueError("Discussion ingestion requires a distinct M6 write credential.")
        if discussion_enabled and not settings.discussion_write_token:
            raise ValueError("Discussion collection is enabled but its M6 credential is missing.")
        if discussion_enabled:
            for endpoint, host in ((settings.kb_url, "kb"), (settings.tools, "tools")):
                route = urlsplit(endpoint)
                if (route.scheme != "http" or route.hostname not in {host, "127.0.0.1"} or route.username
                        or route.password or route.path not in {"", "/"} or route.query or route.fragment):
                    raise ValueError("Discussion collection requires internal M5 and M6 endpoints.")
        return settings

    async def scout(
        self, client: httpx2.AsyncClient, repository: PostgresRuns, claim: Claim,
    ) -> None:
        assert claim.live and claim.live.public_search
        scope = claim.live.scoring_request.scope
        auth = {"Authorization": f"Bearer {self.budget_token}"}
        message = "The public search did not return usable records. Scoring proceeds from the knowledge index."
        usage = None
        approved = BudgetRequest(
            scope=scope, approval_id=scope.id,
            pages=LIVE_BUDGET.search.pages, steps=LIVE_BUDGET.search.steps,
        )
        issued = False
        try:
            async with asyncio.timeout(16):
                response = await client.put(
                    f"{self.tools}/budgets", headers=auth,
                    json=BudgetRequest(scope=scope, pages=0, steps=0).model_dump(mode="json"),
                )
                response.raise_for_status()
                response = await client.put(
                    f"{self.tools}/budgets", headers=auth, json=approved.model_dump(mode="json"),
                )
                response.raise_for_status()
                admitted = BudgetStatus.model_validate_json(response.content)
                if admitted.scope != scope or admitted.approval_id != scope.id:
                    raise ValueError("M5 did not confirm the approved limits.")
                issued = True
                operation = NpmSearch(
                    operation="npm_search", scope=scope, parent_step="live-validate",
                    query=claim.live.public_search, limit=6, tier="deep",
                )
                response = await client.post(
                    f"{self.tools}/fetch", headers={"Authorization": f"Bearer {self.fetch_token}"},
                    json=operation.model_dump(mode="json"),
                )
                response.raise_for_status()
                records = FetchResponse.model_validate_json(response.content)
                if records.scope != scope or records.source != "npm":
                    raise ValueError("M5 returned an unexpected public search result.")
                message = f"Public npm search returned {len(records.records)} {records.status} records. Scoring uses the knowledge index."
        except (httpx2.HTTPError, TimeoutError, ValueError):
            pass
        if issued:
            try:
                async with asyncio.timeout(3):
                    response = await client.put(
                        f"{self.tools}/budgets", headers=auth, json=approved.model_dump(mode="json"),
                    )
                response.raise_for_status()
                counters = BudgetStatus.model_validate_json(response.content)
                if counters.scope == scope and counters.approval_id == scope.id:
                    usage = Usage(pages=counters.pages_used, steps=counters.steps_used, tokens=0, cost_cents=0)
            except (httpx2.HTTPError, TimeoutError, ValueError):
                message += " Tool counters could not be read."
        await repository.live_event(claim, "tool_layer", message, "POST /fetch", usage)

    async def score(self, client: httpx2.AsyncClient, request: ValidationRequest,
                    previous: ValidationResponse | None = None) -> ValidationResponse:
        path = "/validate"
        body = request.model_dump(mode="json")
        if previous is not None:
            path = "/revise"
            body = RevisionScoring(
                request=request, previous_workers=previous.workers,
                previous_model_revision=previous.evidence_model_revision,
            ).model_dump(mode="json")
        async with asyncio.timeout(self.score_seconds):
            for attempt in range(2):
                response = await client.post(
                    f"{self.scorer}{path}", headers={"Authorization": f"Bearer {self.score_token}"},
                    json=body,
                    timeout=httpx2.Timeout(self.score_seconds, connect=5),
                )
                if response.status_code != 409 or attempt:
                    response.raise_for_status()
                    break
        result = ValidationResponse.model_validate_json(response.content)
        scores = result.verdict_request
        if (
            result.scope != request.scope or scores.run_id != request.scope.id
            or scores.idea_id != request.idea.idea_id or scores.version != request.idea.version
            or scores.profile != request.profile
        ):
            raise ValueError("Scoring identifiers do not match the saved run.")
        return result

    async def audit(
        self, client: httpx2.AsyncClient, request: ValidationRequest, previous: ValidationResponse,
        score: ScoredDimension,
    ) -> DimensionResult | None:
        if previous.index_revision is None or previous.backend != DETERMINISTIC_SCORER or score.model != previous.backend:
            return None
        worker = next(item for item in previous.workers if any(slot.dimension == score.dimension for slot in item.scores))
        pinned = request.model_copy(update={"evidence": request.evidence.model_copy(
            update={"index_revision": previous.index_revision},
        )})
        response = await client.post(
            f"{self.scorer}/audit", headers={"Authorization": f"Bearer {self.score_token}"},
            json=ClaimAudit(request=pinned, dimension=score.dimension, as_of=previous.as_of).model_dump(mode="json"),
        )
        if response.status_code in {409, 422}:
            return None
        response.raise_for_status()
        audit = WorkerResponse.model_validate_json(response.content)
        if (
            audit.scope != request.scope or audit.idea_id != request.idea.idea_id
            or audit.idea_version != request.idea.version or audit.profile_version != request.profile.version
            or audit.as_of != previous.as_of or audit.backend != previous.backend
            or audit.rubric_version != previous.rubric_version or audit.index_revision != previous.index_revision
            or audit.evidence_model_revision != previous.evidence_model_revision
            or audit.result.basis != worker.basis or audit.result.status != "completed"
        ):
            return None
        return next(slot for slot in audit.result.scores if slot.dimension == score.dimension)


def requests(body: ValidateInput, run_id: str) -> tuple[VerdictRequest, ValidationRequest]:
    assert body.live is not None
    idea = Proposal(
        idea_id=f"idea-{run_id}", version=1, title=body.title, summary=body.idea,
        audience=body.live.audience, core_features=[body.live.feature],
    )
    queries = list(dict.fromkeys([body.live.feature, body.live.public_search or body.title]))
    scoring = ValidationRequest.model_validate({
        "scope": {"kind": "run", "id": run_id}, "parent_step": "live-validate",
        "idea": idea, "profile": body.profile, "evidence": EvidenceRequest(retrieval_queries=queries),
    })
    placeholder = VerdictRequest(
        run_id=run_id, idea_id=idea.idea_id, version=1, profile=body.profile, evidence=[],
        scores=[Abstention(status="abstained", dimension=d, reason="Live scoring is pending.",
                            rubric_version="pending") for d in Dimension],
    )
    return placeholder, scoring
