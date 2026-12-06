"""Bounded M5 discussion dispatch after a separately persisted M3 approval."""

from urllib.parse import urlsplit

import httpx2

from contracts.discussion import DiscussionEvidence
from contracts.discussion_approval import (
    CommentTarget,
    DiscussionPlan,
    require_matching_approval,
)
from contracts.discussion_ingest import DiscussionIngest, DiscussionIngestResult
from contracts.guidance import GuidedBudget, Usage
from contracts.scouting import (
    BudgetRequest,
    BudgetStatus,
    FetchResponse,
    GitHubIssue,
    HackerNewsComment,
)
from services.orchestrator.repository import Claim, PostgresRuns
from services.source_api import valid_token


def discussion_budget(plan: DiscussionPlan) -> GuidedBudget:
    pages = len(plan.targets) + int(any(isinstance(target, CommentTarget) for target in plan.targets))
    return GuidedBudget(version="live-discussion-v1", limit=Usage(pages=0, steps=0, tokens=0, cost_cents=0),
                        search=Usage(pages=pages, steps=len(plan.targets), tokens=0, cost_cents=0))


async def collect(
    client: httpx2.AsyncClient, tools_url: str, budget_token: str, fetch_token: str,
    plan: DiscussionPlan, decision: str | None, approved_hash: str | None,
) -> tuple[list[DiscussionEvidence], BudgetStatus]:
    """Fetch exactly the approved items; M5 still enforces its reviewed allow-list.

    The decision and hash must come from the owner-scoped M3 repository, never
    directly from an untrusted request. This helper does not ingest results.
    """
    require_matching_approval(plan, decision, approved_hash)
    route = urlsplit(tools_url)
    if (route.scheme != "http" or route.hostname not in {"tools", "127.0.0.1"} or route.username
            or route.password or route.path not in {"", "/"} or route.query or route.fragment):
        raise ValueError("Discussion collection requires the internal M5 address.")
    tools_url = tools_url.rstrip("/")
    if not valid_token(budget_token) or not valid_token(fetch_token) or budget_token == fetch_token:
        raise ValueError("Distinct M5 budget and fetch credentials are required.")
    # HN robots.txt can require one extra page. Retrying upstream consumes this
    # same cap, so a failure cannot expand the approved budget.
    pages = len(plan.targets) + int(any(isinstance(target, CommentTarget) for target in plan.targets))
    requested = BudgetRequest(scope=plan.scope, approval_id=plan.scope.id, pages=pages, steps=len(plan.targets))
    auth = {"Authorization": f"Bearer {budget_token}"}
    response = await client.put(f"{tools_url}/budgets", headers=auth, json=requested.model_dump(mode="json"))
    response.raise_for_status()
    admitted = BudgetStatus.model_validate_json(response.content)
    if (admitted.scope != plan.scope or admitted.approval_id != plan.scope.id
            or (admitted.pages, admitted.steps) != (requested.pages, requested.steps)):
        raise ValueError("M5 did not confirm the approved discussion budget.")
    evidence: list[DiscussionEvidence] = []
    for target in plan.targets:
        request: HackerNewsComment | GitHubIssue
        if isinstance(target, CommentTarget):
            request = HackerNewsComment(operation="hn_comment", item_id=target.item_id, scope=plan.scope,
                                        parent_step="discussion-approval", tier="deep", topic=plan.topic)
            source, expected = "hackernews", f"hackernews:comment:{target.item_id}"
        else:
            request = GitHubIssue(operation="github_issue", repository=target.repository, number=target.number,
                                  scope=plan.scope, parent_step="discussion-approval", tier="deep", topic=plan.topic)
            source, expected = "github", f"github:issue:{target.repository}#{target.number}"
        response = await client.post(f"{tools_url}/fetch", headers={"Authorization": f"Bearer {fetch_token}"},
                                     json=request.model_dump(mode="json"))
        response.raise_for_status()
        result = FetchResponse.model_validate_json(response.content)
        if (result.scope != plan.scope or result.source != source or result.records or result.item_ids
                or len(result.discussions) > 1
                or any(item.record_id != expected or item.topic != plan.topic for item in result.discussions)):
            raise ValueError("M5 returned evidence outside the approved discussion scope.")
        evidence.extend(result.discussions)
    response = await client.put(f"{tools_url}/budgets", headers=auth, json=requested.model_dump(mode="json"))
    response.raise_for_status()
    used = BudgetStatus.model_validate_json(response.content)
    if (used.scope != plan.scope or used.approval_id != plan.scope.id
            or (used.pages, used.steps) != (requested.pages, requested.steps)
            or used.pages_used > used.pages or used.steps_used > used.steps):
        raise ValueError("M5 usage does not match the approved scope.")
    return evidence, used


async def collect_and_index(
    repository: PostgresRuns, claim: Claim, client: httpx2.AsyncClient, *,
    tools_url: str, kb_url: str, budget_token: str, fetch_token: str, write_token: str,
) -> tuple[DiscussionIngestResult | None, BudgetStatus] | None:
    """Use only a persisted, still-leased M3 decision; never authorize a caller's plan."""
    kb = urlsplit(kb_url)
    if (kb.scheme != "http" or kb.hostname not in {"kb", "127.0.0.1"} or kb.username or kb.password
            or kb.path not in {"", "/"} or kb.query or kb.fragment or not valid_token(write_token)
            or write_token in {budget_token, fetch_token}):
        raise ValueError("A distinct M6 write credential and internal address are required.")
    plan = await repository.approved_discussion_plan(claim)
    if plan is None:
        return None
    evidence, usage = await collect(client, tools_url, budget_token, fetch_token, plan, "approve", plan.fingerprint())
    if await repository.approved_discussion_plan(claim) != plan:
        raise ValueError("The run lease or approved scope changed during collection.")
    if not evidence:
        return None, usage
    body = DiscussionIngest(plan=plan, approval_hash=plan.fingerprint(), evidence=evidence)
    response = await client.post(f"{kb_url.rstrip('/')}/internal/discussions",
                                 headers={"Authorization": f"Bearer {write_token}"},
                                 json=body.model_dump(mode="json"))
    response.raise_for_status()
    return DiscussionIngestResult.model_validate_json(response.content), usage
