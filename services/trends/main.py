"""Internal M7 API backed by an atomic analysis snapshot."""

import json
import os
import tempfile
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Any
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query

from contracts.scouting import Scope
from contracts.trends import (
    AnalysisReport,
    GapQuery,
    GapResponse,
    NicheDetail,
    NicheList,
    NicheListQuery,
    RefreshRequest,
    TrendResponse,
    TrendsQuery,
)
from services.source_api import (
    ERROR_RESPONSES,
    Credential,
    SourceFailure,
    add_error_handlers,
    authorize,
    bearer,
    valid_token,
)
from services.trends.activity import interval
from services.trends.analysis import View, build
from services.trends.client import AnalyticsClient, IndexChanged, UpstreamUnavailable
from services.trends.models import (
    ANALYSIS_VERSION,
    TAXONOMY_VERSION,
    Settings,
    Snapshot,
)

MAX_ANALYSIS_SECONDS = 90


def save(path: Path, data: Snapshot) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data.model_dump_json().encode())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def create_app(
    client: AnalyticsClient | None = None, *, path: Path | None = None, api_token: str | None = None,
    refresh_token: str | None = None, settings: Settings | None = None,
) -> FastAPI:
    api_key = api_token if api_token is not None else os.getenv("TRENDS_API_TOKEN", "")
    refresh_key = refresh_token if refresh_token is not None else os.getenv("TRENDS_REFRESH_TOKEN", "")
    kb_token = os.getenv("KB_ANALYTICS_TOKEN", "")
    state_file = path if path is not None else Path(os.getenv("TRENDS_STATE_FILE", ".idea-lab-data/trends.json"))
    policy = settings or Settings.model_validate_json(os.getenv("TRENDS_SETTINGS_JSON") or "{}")
    limit = int(os.getenv("TRENDS_MAX_RECORDS", "6000"))
    if not 1 <= limit <= 20000:
        raise ValueError("TRENDS_MAX_RECORDS must be between 1 and 20000.")
    gate = Lock()
    metrics_guard = Lock()
    counters: Counter[str] = Counter()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if not (valid_token(api_key) and valid_token(refresh_key) and api_key != refresh_key):
            raise ValueError("Provide distinct M7 read and refresh credentials.")
        if client is None and not valid_token(kb_token):
            raise ValueError("Provide the KB analytics credential.")
        api = client or AnalyticsClient(os.getenv("TRENDS_KB_URL", "http://kb:8000"), kb_token)
        application.state.kb = api
        existing = Snapshot.model_validate_json(state_file.read_bytes()) if state_file.is_file() else None
        application.state.snapshot = existing if existing is not None and (
            existing.analysis_version == ANALYSIS_VERSION and existing.taxonomy_version == TAXONOMY_VERSION
            and existing.settings == policy
        ) else None
        try:
            yield
        finally:
            if client is None:
                api.http.close()

    app = FastAPI(title="Idea Lab Trends", version="1", lifespan=lifespan)
    add_error_handlers(app)

    def read_auth(credentials: Annotated[Credential, Depends(bearer)]) -> None:
        authorize(api_key, credentials)

    def write_auth(credentials: Annotated[Credential, Depends(bearer)]) -> None:
        authorize(refresh_key, credentials)

    def trace(view: View, tool: str, started: float) -> None:
        elapsed = round((time.monotonic() - started) * 1000)
        context = view.context
        with metrics_guard:
            counters.update({"requests": 1, "latency_ms": elapsed, "refreshes": int(tool == "refresh")})
        print(json.dumps({
            "schema_version": "1", "scope": context["scope"], "parent_step": context["parent_step"],
            "step_id": uuid4().hex, "agent": "trends", "kind": "tool_call", "tool": tool,
            "analysis_id": context["analysis_id"], "index_revision": context["index_revision"],
            "model_revision": view.snapshot.model_revision, "taxonomy_version": context["taxonomy_version"],
            "status": "completed", "evidence_count": view.snapshot.manifest.records,
            "latency_ms": elapsed, "ts": datetime.now(UTC).isoformat(),
        }), flush=True)

    def current() -> Snapshot:
        snapshot: Snapshot | None = app.state.snapshot
        if snapshot is None:
            raise SourceFailure("not_ready")
        try:
            state = app.state.kb.state()
        except UpstreamUnavailable as exc:
            raise SourceFailure("not_ready") from exc
        if state.index_revision != snapshot.index_revision or state.model_revision != snapshot.model_revision:
            raise HTTPException(409, "Knowledge revision changed. Refresh trends before use.")
        if state.coverage_revision != snapshot.coverage_revision:
            raise HTTPException(409, "Source coverage changed. Refresh trends before use.")
        return snapshot

    def view(query: TrendsQuery) -> View:
        snapshot = current()
        if query.analysis_id is not None and query.analysis_id != snapshot.analysis_id:
            raise HTTPException(409, "Analysis changed. Restart the set of reads.")
        try:
            interval(query, snapshot.as_of)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        scope = Scope(kind=query.scope_kind, id=query.scope_id) if query.scope_id else Scope(kind="job", id=uuid4().hex)
        return View(snapshot, scope, query.parent_step)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", responses=ERROR_RESPONSES)
    def ready() -> dict[str, str]:
        try:
            current()
        except HTTPException as exc:
            raise SourceFailure("not_ready") from exc
        return {"status": "ready"}

    @app.post("/refresh", responses=ERROR_RESPONSES, dependencies=[Depends(write_auth)])
    def refresh(request: RefreshRequest) -> AnalysisReport:
        started = time.monotonic()
        today = datetime.now(UTC).date()
        as_of = request.as_of or today
        if not date(1900, 1, 1) <= as_of <= today:
            raise HTTPException(422, "Analysis date must lie between 1900-01-01 and the current UTC date.")
        if not gate.acquire(blocking=False):
            raise HTTPException(409, "An analysis refresh is already running.")
        try:
            api: AnalyticsClient = app.state.kb
            for attempt in range(2):
                try:
                    state, manifest, records = api.snapshot(limit, started + MAX_ANALYSIS_SECONDS)
                    snapshot = build(state, manifest, records, as_of, policy, started)
                    if api.state() != state:
                        raise IndexChanged
                    if time.monotonic() - started > MAX_ANALYSIS_SECONDS:
                        raise UpstreamUnavailable("The analysis exceeded its time budget.")
                    save(state_file, snapshot)
                    app.state.snapshot = snapshot
                    projection = View(snapshot, request.scope, request.parent_step)
                    report = projection.report()
                    trace(projection, "refresh", started)
                    return report
                except IndexChanged as exc:
                    if attempt:
                        raise HTTPException(409, "Knowledge changed during both export attempts.") from exc
            raise AssertionError("Unreachable refresh state")
        except (UpstreamUnavailable, OSError) as exc:
            raise SourceFailure("not_ready") from exc
        finally:
            gate.release()

    @app.get("/niches", responses=ERROR_RESPONSES, dependencies=[Depends(read_auth)])
    def niches(query: Annotated[NicheListQuery, Query()]) -> NicheList:
        started = time.monotonic()
        projection = view(query)
        result = projection.list(query)
        trace(projection, "niches", started)
        return result

    @app.get("/niches/{niche_id}", responses=ERROR_RESPONSES, dependencies=[Depends(read_auth)])
    def detail(niche_id: str, query: Annotated[TrendsQuery, Query()]) -> NicheDetail:
        started = time.monotonic()
        projection = view(query)
        try:
            result = projection.detail(niche_id, query)
        except KeyError as exc:
            raise HTTPException(404, "No niche with this ID in the current analysis.") from exc
        trace(projection, "niche_detail", started)
        return result

    @app.get("/niches/{niche_id}/trends", responses=ERROR_RESPONSES, dependencies=[Depends(read_auth)])
    def trend(niche_id: str, query: Annotated[TrendsQuery, Query()]) -> TrendResponse:
        started = time.monotonic()
        projection = view(query)
        try:
            result = projection.trend(niche_id, query)
        except KeyError as exc:
            raise HTTPException(404, "No niche with this ID in the current analysis.") from exc
        trace(projection, "trend_series", started)
        return result

    @app.get("/niches/{niche_id}/gaps", responses=ERROR_RESPONSES, dependencies=[Depends(read_auth)])
    def gaps(niche_id: str, query: Annotated[GapQuery, Query()]) -> GapResponse:
        started = time.monotonic()
        projection = view(query)
        try:
            result = projection.gaps(niche_id, query)
        except KeyError as exc:
            raise HTTPException(404, "No niche with this ID in the current analysis.") from exc
        trace(projection, "gap_signals", started)
        return result

    @app.get("/metrics", responses=ERROR_RESPONSES, dependencies=[Depends(read_auth)])
    def metrics() -> dict[str, Any]:
        snapshot = current()
        report = View(snapshot, Scope(kind="job", id="trends-metrics"), None).report()
        with metrics_guard:
            stats = dict(counters)
            stats["mean_latency_ms"] = counters["latency_ms"] // max(1, counters["requests"])
        return {**report.model_dump(), "requests": stats, "coverage": snapshot.manifest.coverage}

    return app


app = create_app()
