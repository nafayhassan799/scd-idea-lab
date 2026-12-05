"""Authenticated M10 API with a truthful offline readiness probe."""

import asyncio
import json
import os
import time
from collections import Counter
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import httpx2
from fastapi import Depends, FastAPI, Response

from contracts.validation_scoring import BackendDecision, RubricTask
from jobs.scoring_model.prompts import rubrics
from services.scoring_model.engine import Generator, LocalEngine
from services.scoring_model.service import Scoring, ToolClient, tool_url
from services.source_api import (
    ERROR_RESPONSES,
    BoundedBody,
    Credential,
    SourceFailure,
    add_error_handlers,
    authorize,
    bearer,
    valid_token,
)


def create_app(engine: Generator | None = None, fallback: ToolClient | None = None, *,
               token: str | None = None, deployment: str | None = None, local_seconds: float | None = None) -> FastAPI:
    credential = token if token is not None else os.getenv("MODEL_API_TOKEN", "")
    release = deployment if deployment is not None else os.getenv("MODEL_DEPLOYMENT_ID", "m10-service-v1")
    deadline = local_seconds if local_seconds is not None else float(os.getenv("MODEL_LOCAL_SECONDS", "35"))
    if not 0 < deadline <= 90:
        raise ValueError("M10 local deadline must be positive and at most 90 seconds.")
    if not release or len(release) > 128 or not all(character.isascii() and (character.isalnum() or character in "-._")
                                                   for character in release):
        raise ValueError("The M10 deployment ID must be a bounded identifier.")
    stats: Counter[str] = Counter()
    capacity = asyncio.Semaphore(6)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if not valid_token(credential):
            raise ValueError("Configure the M10 service token.")
        application.state.rubrics = rubrics()
        async with AsyncExitStack() as lifecycle:
            runtime = engine
            artifact = os.getenv("MODEL_ARTIFACT_DIR", "")
            if runtime is None and artifact:
                try:
                    runtime = await asyncio.to_thread(
                        LocalEngine.load, Path(artifact), Path(os.getenv("MODEL_BASE_DIR", "/model/base")),
                        os.getenv("MODEL_DEVICE", "auto"),
                        cpu_dtype=os.getenv("MODEL_CPU_DTYPE", "float32"),
                    )
                    expected = os.getenv("MODEL_EXPECTED_ID")
                    if not expected or runtime.model_id != expected:
                        runtime = None
                        print(json.dumps({"agent": "model", "artifact_status": "identity_mismatch"}), flush=True)
                except (OSError, ValueError, RuntimeError, ImportError, KeyError):
                    print(json.dumps({"agent": "model", "artifact_status": "unavailable"}), flush=True)
            hosted = fallback
            if hosted is None and os.getenv("MODEL_HOSTED_ENABLED", "0") == "1":
                secret = os.getenv("TOOLS_INFERENCE_TOKEN", "")
                if not valid_token(secret) or secret == credential:
                    raise ValueError("Configure a distinct hosted inference credential.")
                http = await lifecycle.enter_async_context(httpx2.AsyncClient(
                    base_url=tool_url(os.getenv("MODEL_TOOLS_URL", "http://tools:8000")),
                    headers={"Authorization": "Bearer " + secret}, timeout=11, trust_env=False, follow_redirects=False,
                ))
                hosted = ToolClient(http)
            application.state.scoring = Scoring(runtime, hosted, local_seconds=deadline)
            yield

    app = FastAPI(title="Idea Lab M10 Scoring Model", version="1", lifespan=lifespan)
    app.add_middleware(BoundedBody)
    add_error_handlers(app)

    def authenticated(auth: Annotated[Credential, Depends(bearer)]) -> None:
        authorize(credential, auth)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", responses=ERROR_RESPONSES)
    def ready() -> dict[str, str]:
        generator = app.state.scoring.engine
        if generator is None:
            raise SourceFailure("not_ready")
        return {"status": "ready", "model": generator.model_id, "deployment": release}

    @app.get("/metrics", dependencies=[Depends(authenticated)], responses=ERROR_RESPONSES)
    def metrics() -> dict:
        engine_state = app.state.scoring.engine
        return {"schema_version": "1", "deployment": release, "model": engine_state.model_id if engine_state else None,
                "prompt_version": app.state.scoring.prompt_version, "counts": dict(stats)}

    @app.post("/score", dependencies=[Depends(authenticated)], responses=ERROR_RESPONSES)
    async def score(task: RubricTask, response: Response) -> BackendDecision:
        if capacity.locked():
            raise SourceFailure("not_ready", retry_after=1)
        async with capacity:
            started = time.monotonic()
            rubric = app.state.rubrics[task.dimension]
            try:
                result = await app.state.scoring.score(task, rubric)
            except ValueError as exc:
                raise SourceFailure("invalid_request") from exc
            latency = round((time.monotonic() - started) * 1000)
            stats.update({"requests": 1, result.route: 1, "latency_ms": latency, "retries": result.retries,
                          "abstentions": int(result.decision.score is None)})
            response.headers["X-M10-Deployment"] = release
            response.headers["X-M10-Route"] = result.route
            print(json.dumps({
                "schema_version": "1", "scope": task.scope.model_dump(), "parent_step": task.parent_step,
                "step_id": uuid4().hex, "agent": "model", "kind": "model_call", "tool": "score",
                "dimension": task.dimension.value, "model": result.decision.model, "deployment": release,
                "route": result.route, "fallback_status": result.fallback_status, "rubric_version": task.rubric_version,
                "evidence_count": len(task.qualifying_ids), "abstentions": int(result.decision.score is None),
                "abstention_code": (None if result.decision.score is not None else
                                    ("no_admissible_evidence" if not task.qualifying_ids else result.route)),
                "prompt_version": app.state.scoring.prompt_version, "latency_ms": latency, "retries": result.retries,
                "tokens_in": result.input_tokens, "tokens_out": result.output_tokens,
                "accounted_usd_micros": result.usd_micros, "ts": datetime.now(UTC).isoformat(),
            }), flush=True)
            return result.decision

    return app


app = create_app()
