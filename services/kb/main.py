"""Internal M6 read API and revision-scoped Redis result caching."""

import json
import os
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Any
from uuid import uuid4

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import TypeAdapter, ValidationError
from redis import Redis
from redis.exceptions import RedisError

from contracts.discussion_ingest import DiscussionIngest, DiscussionIngestResult
from contracts.knowledge import IdeaCard, SearchHit, SearchRequest, SearchResponse
from contracts.trends import (
    AnalyticsPage,
    AnalyticsQuery,
    AnalyticsState,
    KnowledgeRevision,
)
from jobs.ingestion.discussion_index import index_discussions
from services.kb.analytics import RevisionConflict, export_page, get_state
from services.kb.database import migrate
from services.kb.discussion_policy import DiscussionPolicy
from services.kb.embeddings import MiniLM
from services.kb.search import RETRIEVAL_VERSION, SearchIndex, cache_key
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

HitList = TypeAdapter(list[SearchHit])


def create_app(
    index: SearchIndex | None = None, *, cache: Redis | None = None,
    token: str | None = None, ttl: int | None = None, analytics_token: str | None = None,
    discussion_token: str | None = None, discussion_policy: DiscussionPolicy | None = None,
) -> FastAPI:
    expected = token if token is not None else os.getenv("KB_API_TOKEN", "")
    export_token = analytics_token if analytics_token is not None else os.getenv("KB_ANALYTICS_TOKEN", "")
    write_token = discussion_token if discussion_token is not None else os.getenv("KB_DISCUSSION_TOKEN", "")
    cache_ttl = ttl if ttl is not None else int(os.getenv("KB_CACHE_TTL", "300"))
    if cache_ttl < 1:
        raise ValueError("KB_CACHE_TTL must be positive.")
    stats: Counter[str] = Counter()
    lock = Lock()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        runtime = index
        if runtime is None:
            model = MiniLM()
            migrate(None, model.version)
            runtime = SearchIndex(None, model)
        redis = cache if cache is not None else Redis.from_url(
            os.getenv("KB_REDIS_URL", "redis://kb-cache:6379/0"),
            socket_timeout=1, socket_connect_timeout=1,
        )
        application.state.index = runtime
        application.state.cache = redis
        policy = discussion_policy
        policy_path = os.getenv("KB_DISCUSSION_POLICY", "")
        if policy is None and policy_path:
            try:
                policy = DiscussionPolicy.load(Path(policy_path))
            except (OSError, ValueError, KeyError, TypeError):
                policy = None
        application.state.discussion_policy = policy
        try:
            yield
        finally:
            if cache is None:
                redis.close()

    app = FastAPI(title="Idea Lab Knowledge Base", version="1", lifespan=lifespan)
    app.add_middleware(BoundedBody)
    add_error_handlers(app)

    def authenticate(credentials: Annotated[Credential, Depends(bearer)]) -> None:
        authorize(expected, credentials)

    def authenticate_export(credentials: Annotated[Credential, Depends(bearer)]) -> None:
        authorize(export_token, credentials)

    @app.post("/internal/discussions", responses=ERROR_RESPONSES)
    def ingest_discussion(body: DiscussionIngest, credentials: Annotated[Credential, Depends(bearer)]) -> DiscussionIngestResult:
        if not valid_token(write_token) or write_token in {expected, export_token}:
            raise SourceFailure("not_ready")
        authorize(write_token, credentials)
        policy: DiscussionPolicy | None = app.state.discussion_policy
        if policy is None:
            raise SourceFailure("not_ready")
        try:
            affiliations = policy.authorize(body.plan, body.evidence)
            runtime: SearchIndex = app.state.index
            state, changed = index_discussions(runtime.dsn, runtime.embedder,
                                               [(item, body.plan.card_id) for item in body.evidence],
                                               affiliations=affiliations)
        except ValueError as exc:
            raise HTTPException(422, "Discussion scope or identity is invalid.") from exc
        except psycopg.Error as exc:
            raise SourceFailure("not_ready") from exc
        return DiscussionIngestResult(index_revision=state, changed=changed)

    @app.get("/analytics/state", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate_export)])
    def analytics_state() -> AnalyticsState:
        runtime: SearchIndex = app.state.index
        try:
            return get_state(runtime.dsn, runtime.embedder.version)
        except (psycopg.Error, ValueError) as exc:
            raise SourceFailure("not_ready") from exc

    @app.get("/revision", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate)])
    def index_revision() -> KnowledgeRevision:
        state = analytics_state()
        return KnowledgeRevision(index_revision=state.index_revision, model_revision=state.model_revision)

    @app.get("/analytics/records", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate_export)])
    def analytics_records(query: Annotated[AnalyticsQuery, Query()]) -> AnalyticsPage:
        runtime: SearchIndex = app.state.index
        try:
            return export_page(runtime.dsn, runtime.embedder.version, query)
        except RevisionConflict as exc:
            raise HTTPException(409, "Index changed. Restart the analytics export.") from exc
        except (psycopg.Error, ValueError) as exc:
            raise SourceFailure("not_ready") from exc

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", responses=ERROR_RESPONSES)
    def ready() -> dict[str, str]:
        try:
            app.state.index.state()
        except (psycopg.Error, ValueError) as exc:
            raise SourceFailure("not_ready") from exc
        return {"status": "ready"}

    @app.post("/search", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate)])
    def search(request: SearchRequest) -> SearchResponse:
        started = time.monotonic()
        runtime: SearchIndex = app.state.index
        redis: Redis = app.state.cache
        hit = False
        cache_error = False
        try:
            state = runtime.state()
            key = cache_key(request, state, runtime.embedder.version)
            cached_hits = None
            try:
                cached = redis.get(key)
                if isinstance(cached, (bytes, str)):
                    cached_hits = HitList.validate_json(cached)
                    hit = True
            except (RedisError, ValidationError):
                cache_error = True
            if cached_hits is None:
                state, cached_hits = runtime.query(request)
                try:
                    redis.set(cache_key(request, state, runtime.embedder.version), HitList.dump_json(cached_hits), ex=cache_ttl)
                except RedisError:
                    cache_error = True
        except (psycopg.Error, ValueError) as exc:
            raise SourceFailure("not_ready") from exc
        now = datetime.now(UTC)
        elapsed = round((time.monotonic() - started) * 1000)
        with lock:
            stats.update({
                "searches": 1, "cache_hits": int(hit), "cache_errors": int(cache_error),
                "total_latency_ms": elapsed,
            })
        print(json.dumps({
            "schema_version": "1", "scope": request.scope.model_dump(), "parent_step": request.parent_step,
            "step_id": uuid4().hex, "agent": "kb", "kind": "tool_call", "tool": "search",
            "mode": request.mode, "index_revision": state, "latency_ms": elapsed, "cache_hit": hit,
            "model_revision": runtime.embedder.version, "retrieval_version": RETRIEVAL_VERSION, "status": "completed",
            "hits": len(cached_hits), "ts": now.isoformat(),
        }), flush=True)
        return SearchResponse(
            scope=request.scope, parent_step=request.parent_step, index_revision=state,
            model_revision=runtime.embedder.version, retrieval_version=RETRIEVAL_VERSION,
            mode=request.mode, hits=cached_hits, retrieved_at=now, latency_ms=elapsed, cache_hit=hit,
        )

    @app.get("/evidence/{evidence_id}", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate)])
    def evidence(evidence_id: str) -> SearchHit:
        result: SearchHit | None = app.state.index.evidence(evidence_id)
        if result is None:
            raise HTTPException(404, "Evidence unavailable.")
        return result

    @app.get("/cards/{card_id}", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate)])
    def cards(card_id: str) -> dict[str, Any]:
        matches = app.state.index.card(card_id)
        if not matches:
            raise HTTPException(404, "Card unavailable.")
        card = IdeaCard.model_validate({"id": matches[0]["card_id"], **matches[0]["article"]})
        return {"card": card, "sources": [{
            "record_id": match["id"], "url": match["url"], "source": match["article"]["source"],
            "independent_source_id": match["independent_id"],
        } for match in matches]}

    @app.get("/metrics", responses=ERROR_RESPONSES, dependencies=[Depends(authenticate)])
    def metrics() -> dict[str, Any]:
        runtime: SearchIndex = app.state.index
        with lock:
            counters = dict(stats)
            counters["mean_latency_ms"] = stats["total_latency_ms"] // max(1, stats["searches"])
        return {**runtime.coverage(), "retrieval": counters}

    return app


app = create_app()
