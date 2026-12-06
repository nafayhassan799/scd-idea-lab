import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from os import environ
from pathlib import Path
from time import monotonic, perf_counter
from typing import Annotated
from uuid import UUID, uuid4

import httpx2
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import StreamingResponse
from psycopg import OperationalError
from psycopg_pool import PoolTimeout

from contracts.challenge import ChallengeDraft, ChallengeHistory, CompletedChallenge
from contracts.discovery import DiscoverInput, DiscoverResults, DiscoverStarted
from contracts.discussion_approval import DiscussionPlan
from contracts.guidance import BudgetDecision, ClarificationAnswer, Usage
from contracts.scouting import Scope
from contracts.validation import (
    IDEA_ID_PATTERN,
    ApplyIdeaWhatIf,
    DimensionComparison,
    IdeaWhatIf,
    RunComparison,
    RunHistory,
    RunSnapshot,
    RunStarted,
    RunStatus,
    RunWhatIfContext,
    ValidateInput,
    VerdictCacheStatus,
)
from contracts.verdict import Dimension, VerdictRequest, VerdictResponse
from services.orchestrator import challenges as claim_review
from services.orchestrator.discovery import discover as plan_discovery
from services.orchestrator.discussion import collect_and_index, discussion_budget
from services.orchestrator.guidance import recorded_budget
from services.orchestrator.live import (
    DISCUSSION_COLLECTION_SECONDS,
    LIVE_BUDGET,
    LiveServices,
)
from services.orchestrator.live import requests as live_requests
from services.orchestrator.live_discovery import discover as plan_live_discovery
from services.orchestrator.repository import Claim, GuidanceConflict, PostgresRuns
from services.orchestrator.revisions import (
    RecordedRevision,
    apply_live_change,
    apply_recorded_change,
    available_changes,
    live_option,
)
from services.source_api import valid_token

FIXTURES = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
FIXTURE_NAMES = ("portfolio", "thin-evidence", "test-triage")
STREAM_CHECKPOINTS = (
    RunStatus.COMPLETED,
    RunStatus.FAILED,
    RunStatus.WAITING_CLARIFICATION,
    RunStatus.WAITING_APPROVAL,
)
GUIDED_BUDGET = recorded_budget()
OwnerId = Annotated[UUID, Header(alias="X-Run-Owner")]
IdeaPath = Annotated[str, PathParam(pattern=IDEA_ID_PATTERN)]
LOGGER = logging.getLogger(__name__)


async def evaluate_claim(
    repository: PostgresRuns,
    client: httpx2.AsyncClient,
    claim: Claim,
    live_services: LiveServices | None = None,
    live_client: httpx2.AsyncClient | None = None,
) -> None:
    if claim.attempts > 3:
        await repository.finish(claim, "Validation was interrupted three times.")
        return
    request = claim.request
    if claim.live:
        if live_services is None or live_client is None:
            await repository.finish(claim, "Live validation is unavailable.")
            return
        if claim.live.approval == "approve" and claim.live.public_search and await repository.start_live_scout(claim):
            await live_services.scout(live_client, repository, claim)
        if (claim.live.approval == "approve" and live_services.discussion_write_token
                and await repository.start_discussion(claim)):
            try:
                async with asyncio.timeout(DISCUSSION_COLLECTION_SECONDS):
                    outcome = await collect_and_index(
                        repository, claim, live_client, tools_url=live_services.tools, kb_url=live_services.kb_url,
                        budget_token=live_services.budget_token, fetch_token=live_services.fetch_token,
                        write_token=live_services.discussion_write_token,
                    )
                if outcome is None:
                    raise ValueError("The discussion approval or lease is unavailable.")
                indexed, usage = outcome
                await repository.live_event(
                    claim, "tool_layer", f"Reviewed discussion collection completed; indexed changes: {indexed.changed if indexed else 0}.",
                    "M5 /fetch and M6 /internal/discussions",
                    Usage(pages=usage.pages_used, steps=usage.steps_used, tokens=0, cost_cents=0),
                )
            except (httpx2.HTTPError, TimeoutError, ValueError, GuidanceConflict):
                await repository.live_event(
                    claim, "tool_layer", "Reviewed discussion collection was unavailable; using existing indexed evidence.",
                    "M5 /fetch and M6 /internal/discussions",
                )
        if claim.live.scoring_result is None:
            scoring_tool = "M9 POST /revise" if claim.live.previous_result else "M9 POST /validate"
            try:
                await repository.live_event(
                    claim, "validation_scorers", "Retrieving and scoring verified indexed evidence.", scoring_tool,
                )
                scored = await live_services.score(live_client, claim.live.scoring_request, claim.live.previous_result)
            except (httpx2.HTTPError, TimeoutError, ValueError):
                await repository.finish(claim, "The live scorer did not return a usable result.")
                return
            request = scored.verdict_request.model_copy(update={"idea_fingerprint": claim.request.idea_fingerprint})
            if not await repository.save_live_scores(claim, scored, request):
                return
            await repository.live_event(
                claim, "validation_scorers", f"M9 verified {len(request.evidence)} indexed citations.", scoring_tool,
            )
    if not await repository.record_tool_call(claim):
        return
    started = perf_counter()
    try:
        async with asyncio.timeout(12):
            response = await client.post(
                "/verdict", json=request.model_dump(mode="json")
            )
        response.raise_for_status()
        result = VerdictResponse.model_validate_json(response.content)
        if (
            result.run_id != request.run_id
            or result.idea_id != request.idea_id
            or result.version != request.version
            or result.profile_version != request.profile.version
        ):
            raise ValueError("Verdict identifiers do not match the run.")
    except (httpx2.HTTPError, TimeoutError, ValueError):
        await repository.finish(
            claim,
            "The Verdict Engine did not return a usable result.",
            duration_ms=(perf_counter() - started) * 1000,
        )
        return
    try:
        cache_status = VerdictCacheStatus(response.headers.get("X-Verdict-Cache", ""))
    except ValueError:
        cache_status = None
    await repository.finish(
        claim,
        "Verdict ready.",
        result,
        duration_ms=(perf_counter() - started) * 1000,
        verdict_cache=cache_status,
    )


async def process_queue(
    repository: PostgresRuns, client: httpx2.AsyncClient,
    live_services: LiveServices | None = None, live_client: httpx2.AsyncClient | None = None,
) -> None:
    while True:
        try:
            claim = await repository.claim(live_lease_seconds=live_services.lease_seconds if live_services else 60)
            if claim:
                await evaluate_claim(repository, client, claim, live_services, live_client)
                continue
        except (OperationalError, PoolTimeout):
            LOGGER.warning("Run worker temporarily lost its database connection.")
        await asyncio.sleep(0.25)


def create_app(
    verdict_url: str | None = None,
    fixture_mode: bool | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    database_url: str | None = None,
) -> FastAPI:
    fixtures: dict[str, VerdictRequest] = {}
    revision: RecordedRevision | None = None

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        nonlocal revision
        enabled = (
            fixture_mode
            if fixture_mode is not None
            else environ.get("VALIDATION_FIXTURE_MODE") == "1"
        )
        if enabled:
            fixtures.update(
                {
                    name: VerdictRequest.model_validate_json(
                        (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
                    )
                    for name in FIXTURE_NAMES
                }
            )
            revision = RecordedRevision.model_validate_json(
                (FIXTURES / "portfolio-narrowed.json").read_text(encoding="utf-8")
            )
        database = database_url or environ.get("DATABASE_URL")
        live_services = LiveServices.configured()
        trends_token = environ.get("TRENDS_API_TOKEN", "")
        if not database and not environ.get("PGHOST"):
            raise RuntimeError(
                "DATABASE_URL or PGHOST is required for the orchestrator."
            )
        repository = PostgresRuns(database or "")
        await repository.pool.open()
        try:
            await repository.pool.wait(timeout=10)
            await repository.migrate()
            url = verdict_url or environ.get("VERDICT_API_URL", "http://127.0.0.1:8000")
            critic_url = environ.get("CRITIC_API_URL", "http://127.0.0.1:8005")
            ideation_url = environ.get("IDEATION_API_URL", "http://127.0.0.1:8006")
            async with (
                httpx2.AsyncClient(
                    base_url=url, transport=transport, timeout=5, trust_env=False
                ) as client,
                httpx2.AsyncClient(
                    base_url=critic_url, timeout=5, trust_env=False
                ) as critic,
                httpx2.AsyncClient(
                    base_url=ideation_url, timeout=5, trust_env=False
                ) as ideation,
                httpx2.AsyncClient(timeout=14, trust_env=False) as live_client,
                httpx2.AsyncClient(
                    base_url=environ.get("DISCOVER_TRENDS_URL", "http://trends:8000"),
                    headers={"Authorization": f"Bearer {trends_token}"} if valid_token(trends_token) else {},
                    timeout=5, trust_env=False,
                ) as trends,
            ):
                application.state.verdict_client = client
                application.state.critic_client = critic
                application.state.ideation_client = ideation
                application.state.repository = repository
                application.state.live_services = live_services
                application.state.live_client = live_client
                application.state.discover_trends = trends if live_services and valid_token(trends_token) else None
                worker = (
                    asyncio.create_task(process_queue(repository, client, live_services, live_client))
                    if enabled or live_services
                    else None
                )
                try:
                    yield
                finally:
                    if worker is not None:
                        worker.cancel()
                        with suppress(asyncio.CancelledError):
                            await worker
        finally:
            await repository.pool.close()
            fixtures.clear()
            revision = None

    application = FastAPI(title="Idea Generator Orchestrator", lifespan=lifespan)

    def store() -> PostgresRuns:
        return application.state.repository

    async def find_run(run_id: UUID, owner: UUID) -> RunSnapshot:
        result = await store().snapshot(run_id, owner)
        if result is None:
            raise HTTPException(status_code=404, detail="Run not found.")
        return result

    async def find_idea(idea_id: str, owner: UUID) -> RunWhatIfContext:
        base = await store().latest(UUID(idea_id.removeprefix("idea-")), owner)
        if base is None:
            raise HTTPException(status_code=404, detail="Idea not found.")
        return base

    async def stream(run_id: UUID, cursor: int) -> AsyncIterator[str]:
        heartbeat = monotonic()
        while (batch := await store().events(run_id, cursor)) is not None:
            state, events = batch
            for event in events:
                cursor = event.sequence
                yield f"id: {cursor}\nevent: progress\ndata: {event.model_dump_json()}\n\n"
                heartbeat = monotonic()
            if state in STREAM_CHECKPOINTS:
                return
            if monotonic() - heartbeat >= 4:
                yield ": keepalive\n\n"
                heartbeat = monotonic()
            await asyncio.sleep(0.25)

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/ready")
    async def ready() -> dict[str, str]:
        if not fixtures and not application.state.live_services:
            raise HTTPException(
                status_code=503, detail="Validation is disabled."
            )
        client: httpx2.AsyncClient = application.state.verdict_client
        critic: httpx2.AsyncClient = application.state.critic_client
        ideation: httpx2.AsyncClient = application.state.ideation_client
        try:
            await store().ready()
            (await client.get("/ready")).raise_for_status()
            (await critic.get("/ready")).raise_for_status()
            (await ideation.get("/ready")).raise_for_status()
        except (httpx2.HTTPError, OperationalError, PoolTimeout) as error:
            raise HTTPException(
                status_code=503, detail="Validation is unavailable."
            ) from error
        return {"status": "ready", "mode": "recorded" if fixtures else "live"}

    @application.post("/validate", status_code=202)
    async def validate(body: ValidateInput, owner: OwnerId) -> RunStarted:
        if body.profile.user_id != str(owner):
            raise HTTPException(
                status_code=422, detail="Profile does not belong to the run owner."
            )
        run_id = uuid4().hex
        if body.fixture == "live":
            if not application.state.live_services or body.live is None:
                raise HTTPException(status_code=503, detail="Live validation is disabled.")
            try:
                request, scoring = live_requests(body, run_id)
            except ValueError as error:
                raise HTTPException(status_code=422, detail="The idea or saved profile exceeds live scoring limits.") from error
            plan = None
            if body.live.discussion is not None:
                settings = application.state.live_services
                if not settings.discussion_write_token or settings.discussion_policy is None:
                    raise HTTPException(status_code=503, detail="Discussion collection is disabled.")
                plan = DiscussionPlan(scope=Scope(kind="run", id=run_id), **body.live.discussion.model_dump())
                try:
                    settings.discussion_policy.authorize(plan, [])
                except ValueError as exc:
                    raise HTTPException(status_code=422, detail="The discussion scope is not reviewed.") from exc
            status = await store().enqueue_live(body.title, body.idea, request, scoring, body.live.public_search,
                                                discussion_budget(plan) if plan else LIVE_BUDGET,
                                                discussion_plan=plan)
            return RunStarted(run_id=run_id, idea_id=request.idea_id, version=1, status=status)
        if not fixtures:
            raise HTTPException(status_code=503, detail="Recorded validation is disabled.")
        guided = body.fixture == "guided-evidence"
        request = fixtures["thin-evidence" if guided else body.fixture].model_copy(
            update={
                "run_id": run_id,
                "idea_id": f"idea-{run_id}",
                "profile": body.profile,
            }
        )
        await store().enqueue(
            body.title,
            body.idea,
            request,
            body.fixture,
            budget=GUIDED_BUDGET if guided else None,
        )
        return RunStarted(
            run_id=run_id,
            idea_id=request.idea_id,
            version=1,
            status=RunStatus.WAITING_CLARIFICATION if guided else RunStatus.QUEUED,
        )

    @application.post("/discover", status_code=202)
    async def discover(body: DiscoverInput, owner: OwnerId) -> DiscoverStarted:
        if body.profile.user_id != str(owner):
            raise HTTPException(
                status_code=422, detail="Profile does not belong to the run owner."
            )
        trends = application.state.discover_trends
        if body.mode == "recorded" and not fixtures:
            raise HTTPException(status_code=503, detail="Recorded discovery is disabled.")
        if body.mode == "live" and trends is None:
            raise HTTPException(status_code=503, detail="Live Discover requires Trends and live validation.")
        run_id = uuid4()
        try:
            async with asyncio.timeout(8):
                if body.mode == "live":
                    record, candidates = await plan_live_discovery(
                        body, Scope(kind="run", id=run_id.hex), trends, application.state.critic_client,
                    )
                else:
                    record, candidates = await plan_discovery(
                        body, application.state.ideation_client, application.state.critic_client, fixtures,
                    )
        except (httpx2.HTTPError, TimeoutError, ValueError, KeyError) as error:
            raise HTTPException(
                status_code=503, detail="Discover is unavailable. Try again."
            ) from error
        await store().save_discovery(run_id, body, record, candidates)
        return DiscoverStarted(run_id=run_id.hex)

    @application.get("/discover/{run_id}")
    async def discovery(run_id: UUID, owner: OwnerId) -> DiscoverResults:
        result = await store().discovery(run_id, owner)
        if result is None:
            raise HTTPException(status_code=404, detail="Discover run not found.")
        return result

    @application.get("/runs")
    async def history(
        owner: OwnerId,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> RunHistory:
        return await store().history(owner, limit, offset)

    @application.get("/ideas")
    async def ideas(
        owner: OwnerId,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> RunHistory:
        return await store().ideas(owner, limit, offset)

    @application.get("/ideas/{idea_id}/versions")
    async def versions(
        idea_id: IdeaPath,
        owner: OwnerId,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> RunHistory:
        await find_idea(idea_id, owner)
        return await store().versions(
            UUID(idea_id.removeprefix("idea-")), owner, limit, offset
        )

    @application.get("/ideas/{idea_id}/whatif")
    async def what_if(idea_id: IdeaPath, owner: OwnerId) -> IdeaWhatIf:
        base = await find_idea(idea_id, owner)
        options = available_changes(base, revision) if revision is not None else []
        if base.fixture == "live" and base.status == RunStatus.COMPLETED and application.state.live_services:
            inputs = await store().live_inputs(UUID(base.run_id), owner)
            if inputs is not None:
                options = [live_option(inputs[0])]
        return IdeaWhatIf(
            idea_id=idea_id,
            base_version=base.version,
            options=options,
        )

    @application.post("/ideas/{idea_id}/whatif", status_code=202)
    async def apply(
        idea_id: IdeaPath, body: ApplyIdeaWhatIf, owner: OwnerId
    ) -> RunStarted:
        base = await find_idea(idea_id, owner)
        if base.version != body.base_version:
            raise HTTPException(
                status_code=409, detail="The idea changed. Refresh its latest version."
            )
        run_id = uuid4()
        if base.fixture == "live":
            if not application.state.live_services:
                raise HTTPException(status_code=503, detail="Live validation is unavailable.")
            inputs = await store().live_inputs(UUID(base.run_id), owner)
            if inputs is None or base.status != RunStatus.COMPLETED or body.live is None:
                raise HTTPException(status_code=409, detail="A completed live verdict and scope edit are required.")
            try:
                idea, request, scoring = apply_live_change(inputs[0], body.live, run_id)
            except ValueError as error:
                raise HTTPException(status_code=422, detail="Supply a changed audience or core feature.") from error
            if not await store().enqueue_live_revision(base, idea, request, scoring):
                raise HTTPException(status_code=409, detail="The idea changed. Refresh its latest version.")
            return RunStarted(run_id=run_id.hex, idea_id=idea_id, version=request.version)
        if revision is None:
            raise HTTPException(status_code=503, detail="Recorded validation is disabled.")
        if body.change_id not in {
            change.change_id for change in available_changes(base, revision)
        }:
            raise HTTPException(
                status_code=409,
                detail="This change is unavailable for the latest version.",
            )
        idea, request, fixture = apply_recorded_change(base, revision, run_id)
        if not await store().enqueue_revision(base.title, idea, request, fixture):
            raise HTTPException(
                status_code=409, detail="The idea changed. Refresh its latest version."
            )
        return RunStarted(run_id=run_id.hex, idea_id=idea_id, version=request.version)

    @application.get("/compare")
    async def compare(left: UUID, right: UUID, owner: OwnerId) -> RunComparison:
        first, second = await asyncio.gather(
            find_run(left, owner), find_run(right, owner)
        )
        if first.result is None or second.result is None:
            raise HTTPException(
                status_code=409, detail="Both runs need a verdict before comparison."
            )
        left_scores = {score.dimension: score for score in first.result.scores}
        right_scores = {score.dimension: score for score in second.result.scores}
        if set(left_scores) != set(Dimension) or set(right_scores) != set(Dimension):
            raise HTTPException(
                status_code=409, detail="A verdict is missing scoring dimensions."
            )
        return RunComparison(
            left=first,
            right=second,
            dimensions=[
                DimensionComparison(
                    dimension=d, left=left_scores[d], right=right_scores[d]
                )
                for d in Dimension
            ],
        )

    @application.post("/ideas/{idea_id}/challenge")
    async def challenge(
        idea_id: IdeaPath, body: ChallengeDraft, owner: OwnerId
    ) -> CompletedChallenge:
        base = await find_idea(idea_id, owner)
        stored = await store().challenge(
            UUID(idea_id.removeprefix("idea-")),
            owner,
            body.base_version,
            body.dimension,
        )
        if stored is not None:
            return stored
        if base.version != body.base_version:
            raise HTTPException(
                status_code=409, detail="The idea changed. Refresh its latest version."
            )
        payload = claim_review.check_input(base, body.dimension)
        if payload is None:
            raise HTTPException(
                status_code=409,
                detail="This dimension has no completed claim to review.",
            )
        started = perf_counter()
        live = base.fixture == "live"
        inputs = await store().live_inputs(UUID(base.run_id), owner) if live else None
        try:
            async with asyncio.timeout(8):
                reproduced = None
                if inputs is not None and application.state.live_services:
                    scoring, scored = inputs
                    reproduced = await application.state.live_services.audit(
                        application.state.live_client, scoring, scored, payload.score,
                    )
                review = await claim_review.review(
                    application.state.critic_client, payload, live=live, reproduced=reproduced,
                )
        except (httpx2.HTTPError, TimeoutError, ValueError) as error:
            raise HTTPException(
                status_code=503,
                detail="The Critic could not review this claim. Try again.",
            ) from error
        record, revision = claim_review.complete(base, payload.score, review)
        record.duration_ms = (perf_counter() - started) * 1000
        live_revision = None
        if live and revision is not None:
            if inputs is None:
                raise HTTPException(status_code=503, detail="The live scoring inputs could not be recovered.")
            live_revision = claim_review.revise_live(*inputs, revision, body.dimension)
        saved = await store().record_challenge(base, record, revision, live_revision)
        if saved is None:
            raise HTTPException(
                status_code=409, detail="The idea changed. Refresh its latest version."
            )
        return saved

    @application.get("/runs/{run_id}/challenges")
    async def challenges(run_id: UUID, owner: OwnerId) -> ChallengeHistory:
        await find_run(run_id, owner)
        return ChallengeHistory(items=await store().challenges(run_id, owner))

    @application.get("/runs/{run_id}")
    async def status(run_id: UUID, owner: OwnerId) -> RunSnapshot:
        return await find_run(run_id, owner)

    @application.post("/runs/{run_id}/answer")
    async def answer(
        run_id: UUID, owner: OwnerId, body: ClarificationAnswer
    ) -> RunSnapshot:
        if not fixtures:
            raise HTTPException(
                status_code=503, detail="Recorded validation is disabled."
            )
        try:
            if not await store().answer(run_id, owner, body.audience):
                raise HTTPException(status_code=404, detail="Run not found.")
        except GuidanceConflict as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        return await find_run(run_id, owner)

    @application.post("/runs/{run_id}/approve")
    async def approve(
        run_id: UUID, owner: OwnerId, body: BudgetDecision
    ) -> RunSnapshot:
        if not fixtures and not application.state.live_services:
            raise HTTPException(
                status_code=503, detail="Recorded validation is disabled."
            )
        try:
            if not await store().approve(
                run_id, owner, body.decision, fixtures.get("portfolio"), body.scope_hash
            ):
                raise HTTPException(status_code=404, detail="Run not found.")
        except GuidanceConflict as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        return await find_run(run_id, owner)

    @application.get("/runs/{run_id}/events")
    async def events(
        run_id: UUID,
        owner: OwnerId,
        cursor: Annotated[int, Header(alias="Last-Event-ID", ge=0, le=2147483647)] = 0,
    ) -> StreamingResponse:
        await find_run(run_id, owner)
        return StreamingResponse(stream(run_id, cursor), media_type="text/event-stream")

    return application


app = create_app()
