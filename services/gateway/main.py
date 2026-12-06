from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from os import environ
from typing import Annotated
from uuid import UUID

import httpx2
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis

from contracts.accounts import Account, Credentials, Session
from contracts.agentops import MetricsDashboard, ReplayResult, RunTrace
from contracts.challenge import ChallengeDraft, ChallengeHistory, CompletedChallenge
from contracts.discovery import (
    DiscoverDraft,
    DiscoverInput,
    DiscoverResults,
    DiscoverStarted,
)
from contracts.guidance import BudgetDecision, ClarificationAnswer
from contracts.validation import (
    IDEA_ID_PATTERN,
    ApplyIdeaWhatIf,
    IdeaWhatIf,
    RunComparison,
    RunHistory,
    RunSnapshot,
    RunStarted,
    ValidateInput,
    ValidationDraft,
)
from contracts.verdict import ProfileDetails, StudentProfile
from services.gateway.rate_limits import RateLimits
from services.request_errors import redact_invalid_input

bearer = HTTPBearer(auto_error=False)


def authorization(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict[str, str]:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Sign in first.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"Authorization": f"Bearer {credentials.credentials}"}


AuthHeaders = Annotated[dict[str, str], Depends(authorization)]
IdeaPath = Annotated[str, PathParam(pattern=IDEA_ID_PATTERN)]


def create_app(
    orchestrator_url: str | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    profiles_url: str | None = None,
    profiles_transport: httpx2.AsyncBaseTransport | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        url = orchestrator_url or environ.get(
            "ORCHESTRATOR_API_URL", "http://127.0.0.1:8001"
        )
        profiles_address = profiles_url or environ.get(
            "PROFILES_API_URL", "http://127.0.0.1:8003"
        )
        operations_address = environ.get("AGENTOPS_API_URL", "http://127.0.0.1:8007")
        async with (
            httpx2.AsyncClient(
                base_url=url, transport=transport, timeout=10, trust_env=False
            ) as client,
            httpx2.AsyncClient(
                base_url=profiles_address,
                transport=profiles_transport,
                timeout=10,
                trust_env=False,
            ) as profiles_client,
            httpx2.AsyncClient(
                base_url=operations_address, timeout=10, trust_env=False
            ) as operations_client,
            Redis.from_url(
                environ.get("REDIS_URL", "redis://127.0.0.1:6379/0"),
                socket_connect_timeout=1,
                socket_timeout=1,
            ) as redis,
        ):
            application.state.orchestrator_client = client
            application.state.profiles_client = profiles_client
            application.state.operations_client = operations_client
            application.state.rate_limits = RateLimits(redis)
            yield

    application = FastAPI(title="Idea Generator Gateway", lifespan=lifespan)
    redact_invalid_input(application)

    def client() -> httpx2.AsyncClient:
        return application.state.orchestrator_client

    def profiles() -> httpx2.AsyncClient:
        return application.state.profiles_client

    def operations() -> httpx2.AsyncClient:
        return application.state.operations_client

    def limits() -> RateLimits:
        return application.state.rate_limits

    async def limit_account_requests(
        request: Request, bucket: str, maximum: int
    ) -> None:
        peer = request.client.host if request.client else "unknown"
        await limits().check(bucket, peer, maximum)

    async def limit_work(user_id: str) -> str:
        await limits().check("work", user_id, 20)
        return user_id

    async def account_exchange(
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        body: BaseModel | None = None,
    ) -> httpx2.Response:
        payload = body.model_dump(mode="json") if body is not None else None
        if isinstance(body, Credentials):
            payload = {
                "email": body.email,
                "password": body.password.get_secret_value(),
            }
        try:
            response = await profiles().request(
                method, path, headers=headers, json=payload
            )
            if response.status_code in (401, 404, 409):
                detail = response.json().get("detail")
                if not isinstance(detail, str):
                    raise ValueError("Invalid profile service response.")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=detail,
                    headers={"WWW-Authenticate": "Bearer"}
                    if response.status_code == 401
                    else None,
                )
            response.raise_for_status()
            return response
        except (httpx2.HTTPError, ValueError, AttributeError) as error:
            raise HTTPException(
                status_code=502, detail="Profile service is unavailable."
            ) from error

    async def account_result[Result: BaseModel](
        method: str,
        path: str,
        shape: type[Result],
        *,
        headers: dict[str, str] | None = None,
        body: BaseModel | None = None,
    ) -> Result:
        response = await account_exchange(method, path, headers=headers, body=body)
        try:
            return shape.model_validate_json(response.content)
        except ValidationError as error:
            raise HTTPException(
                status_code=502, detail="Invalid profile service response."
            ) from error

    def check(response: httpx2.Response) -> None:
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="Run not found.")
        if response.status_code == 503:
            raise HTTPException(status_code=503, detail="Validation is unavailable.")
        response.raise_for_status()

    async def exchange[Response: BaseModel](
        method: str,
        path: str,
        shape: type[Response],
        owner: str,
        body: BaseModel | None = None,
        *,
        params: dict[str, int | str] | None = None,
        upstream: httpx2.AsyncClient | None = None,
    ) -> Response:
        try:
            response = await (upstream if upstream is not None else client()).request(
                method,
                path,
                headers={"X-Run-Owner": owner},
                params=params,
                json=body.model_dump(mode="json") if body else None,
            )
            if response.status_code == 409:
                detail = response.json().get("detail")
                if not isinstance(detail, str):
                    detail = (
                        "The requested operation conflicts with the latest saved run."
                    )
                raise HTTPException(status_code=409, detail=detail)
            check(response)
            return shape.model_validate_json(response.content)
        except (httpx2.HTTPError, ValueError, AttributeError) as error:
            raise HTTPException(
                status_code=502, detail="Validation service did not respond correctly."
            ) from error

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/ready")
    async def ready() -> dict[str, str]:
        try:
            (await profiles().get("/ready")).raise_for_status()
            (await client().get("/ready")).raise_for_status()
            (await operations().get("/ready")).raise_for_status()
        except httpx2.HTTPError as error:
            raise HTTPException(
                status_code=503, detail="Validation is unavailable."
            ) from error
        return {"status": "ready"}

    @application.post("/auth/register", status_code=201)
    async def register(body: Credentials, request: Request) -> Account:
        await limit_account_requests(request, "register", 30)
        return await account_result("POST", "/auth/register", Account, body=body)

    @application.post("/auth/login")
    async def login(body: Credentials, response: Response, request: Request) -> Session:
        await limit_account_requests(request, "login", 60)
        response.headers["Cache-Control"] = "no-store"
        return await account_result("POST", "/auth/login", Session, body=body)

    @application.post("/auth/logout", status_code=204)
    async def logout(headers: AuthHeaders) -> Response:
        await account_exchange("POST", "/auth/logout", headers=headers)
        return Response(status_code=204)

    @application.get("/profile")
    async def get_profile(headers: AuthHeaders) -> StudentProfile:
        return await account_result("GET", "/profile", StudentProfile, headers=headers)

    @application.put("/profile")
    async def put_profile(body: ProfileDetails, headers: AuthHeaders) -> StudentProfile:
        return await account_result(
            "PUT", "/profile", StudentProfile, headers=headers, body=body
        )

    @application.post("/validate", status_code=202)
    async def validate(body: ValidationDraft, headers: AuthHeaders) -> RunStarted:
        profile = await get_profile(headers)
        request = ValidateInput(**body.model_dump(), profile=profile)
        return await exchange(
            "POST", "/validate", RunStarted, await limit_work(profile.user_id), request
        )

    async def run_owner(headers: AuthHeaders) -> str:
        account = await account_result("GET", "/auth/session", Account, headers=headers)
        return str(account.user_id)

    async def limited_owner(headers: AuthHeaders) -> str:
        return await limit_work(await run_owner(headers))

    @application.post("/discover", status_code=202)
    async def discover(body: DiscoverDraft, headers: AuthHeaders) -> DiscoverStarted:
        profile = await get_profile(headers)
        return await exchange(
            "POST",
            "/discover",
            DiscoverStarted,
            await limit_work(profile.user_id),
            DiscoverInput(niche=body.niche, mode=body.mode, profile=profile),
        )

    @application.get("/discover/{run_id}")
    async def discovery(run_id: UUID, headers: AuthHeaders) -> DiscoverResults:
        return await exchange(
            "GET",
            f"/discover/{run_id.hex}",
            DiscoverResults,
            await run_owner(headers),
        )

    @application.get("/runs")
    async def history(
        headers: AuthHeaders,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> RunHistory:
        return await exchange(
            "GET",
            "/runs",
            RunHistory,
            await run_owner(headers),
            params={"limit": limit, "offset": offset},
        )

    @application.get("/ideas")
    async def ideas(
        headers: AuthHeaders,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> RunHistory:
        return await exchange(
            "GET",
            "/ideas",
            RunHistory,
            await run_owner(headers),
            params={"limit": limit, "offset": offset},
        )

    @application.get("/ideas/{idea_id}/versions")
    async def versions(
        idea_id: IdeaPath,
        headers: AuthHeaders,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> RunHistory:
        return await exchange(
            "GET",
            f"/ideas/{idea_id}/versions",
            RunHistory,
            await run_owner(headers),
            params={"limit": limit, "offset": offset},
        )

    @application.get("/ideas/{idea_id}/whatif")
    async def what_if(idea_id: IdeaPath, headers: AuthHeaders) -> IdeaWhatIf:
        return await exchange(
            "GET", f"/ideas/{idea_id}/whatif", IdeaWhatIf, await run_owner(headers)
        )

    @application.post("/ideas/{idea_id}/whatif", status_code=202)
    async def apply(
        idea_id: IdeaPath, body: ApplyIdeaWhatIf, headers: AuthHeaders
    ) -> RunStarted:
        return await exchange(
            "POST",
            f"/ideas/{idea_id}/whatif",
            RunStarted,
            await limited_owner(headers),
            body,
        )

    @application.get("/compare")
    async def compare(left: UUID, right: UUID, headers: AuthHeaders) -> RunComparison:
        return await exchange(
            "GET",
            "/compare",
            RunComparison,
            await run_owner(headers),
            params={"left": left.hex, "right": right.hex},
        )

    @application.post("/ideas/{idea_id}/challenge")
    async def challenge(
        idea_id: IdeaPath,
        body: ChallengeDraft,
        headers: AuthHeaders,
    ) -> CompletedChallenge:
        return await exchange(
            "POST",
            f"/ideas/{idea_id}/challenge",
            CompletedChallenge,
            await limited_owner(headers),
            body,
        )

    @application.get("/runs/{run_id}/challenges")
    async def challenges(run_id: UUID, headers: AuthHeaders) -> ChallengeHistory:
        return await exchange(
            "GET",
            f"/runs/{run_id.hex}/challenges",
            ChallengeHistory,
            await run_owner(headers),
        )

    @application.get("/runs/{run_id}")
    async def status(run_id: UUID, headers: AuthHeaders) -> RunSnapshot:
        return await exchange(
            "GET", f"/runs/{run_id.hex}", RunSnapshot, await run_owner(headers)
        )

    @application.post("/runs/{run_id}/answer")
    async def answer(
        run_id: UUID, body: ClarificationAnswer, headers: AuthHeaders
    ) -> RunSnapshot:
        return await exchange(
            "POST",
            f"/runs/{run_id.hex}/answer",
            RunSnapshot,
            await run_owner(headers),
            body,
        )

    @application.post("/runs/{run_id}/approve")
    async def approve(
        run_id: UUID, body: BudgetDecision, headers: AuthHeaders
    ) -> RunSnapshot:
        return await exchange(
            "POST",
            f"/runs/{run_id.hex}/approve",
            RunSnapshot,
            await run_owner(headers),
            body,
        )

    @application.get("/metrics")
    async def metrics(headers: AuthHeaders) -> MetricsDashboard:
        return await exchange(
            "GET",
            "/metrics",
            MetricsDashboard,
            await run_owner(headers),
            upstream=operations(),
        )

    @application.get("/runs/{run_id}/trace")
    async def trace(run_id: UUID, headers: AuthHeaders) -> RunTrace:
        return await exchange(
            "GET",
            f"/runs/{run_id.hex}/trace",
            RunTrace,
            await run_owner(headers),
            upstream=operations(),
        )

    @application.post("/runs/{run_id}/replay")
    async def replay(run_id: UUID, headers: AuthHeaders) -> ReplayResult:
        return await exchange(
            "POST",
            f"/runs/{run_id.hex}/replay",
            ReplayResult,
            await limited_owner(headers),
            upstream=operations(),
        )

    @application.get("/runs/{run_id}/events")
    async def events(
        run_id: UUID,
        headers: AuthHeaders,
        cursor: Annotated[int, Header(alias="Last-Event-ID", ge=0, le=2147483647)] = 0,
    ) -> StreamingResponse:
        owner = await run_owner(headers)
        upstream = client()
        request = upstream.build_request(
            "GET",
            f"/runs/{run_id.hex}/events",
            headers={"Last-Event-ID": str(cursor), "X-Run-Owner": owner},
        )
        try:
            response = await upstream.send(request, stream=True)
            try:
                check(response)
                if (
                    response.headers.get("content-type", "").split(";")[0]
                    != "text/event-stream"
                ):
                    raise HTTPException(
                        status_code=502, detail="Invalid validation event stream."
                    )
            except (httpx2.HTTPError, HTTPException):
                await response.aclose()
                raise
        except httpx2.HTTPError as error:
            raise HTTPException(
                status_code=502, detail="Validation event stream is unavailable."
            ) from error

        async def relay() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_bytes():
                    yield chunk
            finally:
                await response.aclose()

        return StreamingResponse(
            relay(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    return application


app = create_app()
