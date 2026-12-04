import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from os import environ
from time import perf_counter
from typing import Annotated
from uuid import UUID

import httpx2
from fastapi import FastAPI, Header, HTTPException
from psycopg import OperationalError, ProgrammingError
from psycopg_pool import PoolTimeout

from contracts.agentops import MetricsDashboard, ReplayResult, RunTrace
from contracts.verdict import VerdictRequest, VerdictResponse
from services.agentops.repository import OperationalReads, fingerprint

Owner = Annotated[UUID, Header(alias="X-Run-Owner")]


def create_app(
    database_url: str | None = None,
    verdict_url: str | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        database = database_url or environ.get("DATABASE_URL")
        if not database and not environ.get("PGHOST"):
            raise RuntimeError("DATABASE_URL or PGHOST is required for AgenticOps.")
        reads = OperationalReads(database or "")
        url = verdict_url or environ.get("VERDICT_API_URL", "http://127.0.0.1:8000")
        async with (
            reads.pool,
            httpx2.AsyncClient(
                base_url=url, transport=transport, timeout=5, trust_env=False
            ) as client,
        ):
            await reads.pool.wait(timeout=10)
            application.state.reads = reads
            application.state.verdict_client = client
            yield

    application = FastAPI(title="Idea Generator AgenticOps", lifespan=lifespan)

    def store() -> OperationalReads:
        return application.state.reads

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/ready")
    async def ready() -> dict[str, str]:
        try:
            await store().ready()
        except (OperationalError, ProgrammingError, PoolTimeout) as error:
            raise HTTPException(
                status_code=503, detail="AgenticOps trace storage is unavailable."
            ) from error
        return {"status": "ready"}

    @application.get("/metrics")
    async def metrics(owner: Owner) -> MetricsDashboard:
        return await store().metrics(owner)

    @application.get("/runs/{run_id}/trace")
    async def trace(run_id: UUID, owner: Owner) -> RunTrace:
        captured = await store().trace(run_id, owner)
        if captured is None:
            raise HTTPException(status_code=404, detail="Run not found.")
        return captured

    @application.post("/runs/{run_id}/replay")
    async def replay(run_id: UUID, owner: Owner) -> ReplayResult:
        saved = await store().saved_inputs(run_id, owner)
        if saved is None:
            raise HTTPException(status_code=404, detail="Run not found.")
        if saved["result"] is None:
            raise HTTPException(
                status_code=409,
                detail="Only runs with a saved verdict can be replayed.",
            )
        request = VerdictRequest.model_validate(saved["request"])
        original = VerdictResponse.model_validate(saved["result"])
        client: httpx2.AsyncClient = application.state.verdict_client
        started = perf_counter()
        try:
            async with asyncio.timeout(8):
                response = await client.post(
                    "/verdict",
                    params={"recompute": "true"},
                    json=request.model_dump(mode="json"),
                )
            response.raise_for_status()
            replayed = VerdictResponse.model_validate_json(response.content)
            if (
                replayed.run_id != request.run_id
                or replayed.idea_id != request.idea_id
                or replayed.version != request.version
                or replayed.profile_version != request.profile.version
            ):
                raise ValueError("Replay identifiers differ from the recorded request.")
        except (httpx2.HTTPError, TimeoutError, ValueError) as error:
            raise HTTPException(
                status_code=503, detail="The Verdict Engine could not replay this run."
            ) from error
        after = replayed.model_dump()
        changed = [
            key for key, value in original.model_dump().items() if value != after[key]
        ]
        return ReplayResult(
            run_id=run_id.hex,
            original=fingerprint(original),
            replayed=fingerprint(replayed),
            matches=not changed,
            changed_fields=changed,
            duration_ms=(perf_counter() - started) * 1000,
        )

    return application


app = create_app()
