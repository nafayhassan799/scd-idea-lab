from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from os import environ
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from redis.asyncio import Redis

from contracts.verdict import VerdictRequest, VerdictResponse, WhatIfResponse
from services.verdict.cache import CACHE_HEADER, cached_verdict
from services.verdict.engine import evaluate
from services.verdict.rules import DEFAULT_RULES_PATH, VerdictRules, load_rules


def create_app(rules_path: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configured = Path(environ.get("VERDICT_RULES_PATH", str(DEFAULT_RULES_PATH)))
        application.state.rules = load_rules(
            rules_path if rules_path is not None else configured
        )
        url = environ.get("VERDICT_CACHE_REDIS_URL")
        cache = (
            Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
            if url
            else None
        )
        application.state.cache = cache
        try:
            yield
        finally:
            if cache is not None:
                await cache.aclose()
            application.state.rules = None

    application = FastAPI(
        title="Idea Generator Verdict Engine", version="1.0.0", lifespan=lifespan
    )

    def get_rules(request: Request) -> VerdictRules:
        rules = getattr(request.app.state, "rules", None)
        if not isinstance(rules, VerdictRules):
            raise HTTPException(
                status_code=503, detail="Verdict rules are unavailable."
            )
        return rules

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/ready")
    def ready(request: Request) -> dict[str, str]:
        return {"status": "ready", "rules_version": get_rules(request).version}

    @application.post("/verdict")
    async def verdict(
        body: VerdictRequest,
        request: Request,
        response: Response,
        recompute: bool = False,
    ) -> VerdictResponse:
        result, status = await cached_verdict(
            body, get_rules(request), request.app.state.cache, recompute
        )
        response.headers[CACHE_HEADER] = status
        return result

    @application.post("/whatif")
    def what_if(body: VerdictRequest, request: Request) -> WhatIfResponse:
        result = evaluate(body, get_rules(request))
        return WhatIfResponse(
            idea_id=result.idea_id,
            version=result.version,
            verdict=result.verdict,
            options=result.what_would_make_go,
        )

    return application


app = create_app()
