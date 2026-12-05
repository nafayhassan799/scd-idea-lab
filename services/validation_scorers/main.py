"""Authenticated M9 API with typed worker and aggregate operations."""

import asyncio
import json
import os
import time
from collections import Counter
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, date, datetime
from typing import Annotated
from uuid import uuid4

import httpx2
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from contracts.validation_scoring import (
    WORKER_DIMENSIONS,
    ClaimAudit,
    CompetitionRequest,
    CompetitionResult,
    DemandRequest,
    DemandResult,
    FeasibilityRequest,
    FeasibilityResult,
    RevisionScoring,
    RiskRequest,
    RiskResult,
    ValidationRequest,
    ValidationResponse,
    Worker,
    WorkerResponse,
    WorkerResult,
    verdict_payload,
)
from contracts.verdict import Abstention, ScoredDimension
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
from services.validation_scorers.evidence import (
    EvidenceReader,
    InvalidCitation,
    Observation,
    RevisionChanged,
    internal_url,
)
from services.validation_scorers.model import (
    RUBRIC_VERSION,
    DeterministicRubric,
    ScoringBackend,
)
from services.validation_scorers.remote_model import M10Backend, internal_model_url
from services.validation_scorers.runner import Runner, context

MAX_CONCURRENT_VALIDATIONS = 6
RESULTS: dict[Worker, type[DemandResult | CompetitionResult | FeasibilityResult | RiskResult]] = {
    "demand": DemandResult, "competition": CompetitionResult,
    "feasibility": FeasibilityResult, "risk": RiskResult,
}


def client(url: str, token: str) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        base_url=url, headers={"Authorization": "Bearer " + token}, follow_redirects=False,
        trust_env=False, timeout=1.75, limits=httpx2.Limits(max_connections=16, max_keepalive_connections=8),
    )


def create_app(reader: EvidenceReader | None = None, runner: Runner | None = None,
               *, token: str | None = None, backend: ScoringBackend | None = None) -> FastAPI:
    access = token if token is not None else os.getenv("VALIDATION_API_TOKEN", "")
    worker_runner = runner if runner is not None else Runner(backend or DeterministicRubric())
    audit_runner = Runner(DeterministicRubric())
    counters: Counter[str] = Counter()
    capacity = asyncio.Semaphore(MAX_CONCURRENT_VALIDATIONS)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        active_runner = worker_runner
        if not valid_token(access):
            raise ValueError("Provide the M9 API credential.")
        async with AsyncExitStack() as resources:
            mode = os.getenv("VALIDATION_BACKEND", "deterministic")
            if runner is None and backend is None and mode == "m10":
                secret = os.getenv("MODEL_API_TOKEN", "")
                if not valid_token(secret) or secret == access:
                    raise ValueError("M9 requires a distinct M10 service token.")
                timeout = float(os.getenv("VALIDATION_MODEL_WORKER_SECONDS", "55"))
                if not 5 <= timeout <= 120:
                    raise ValueError("M10 worker deadline must be between 5 and 120 seconds.")
                http = await resources.enter_async_context(httpx2.AsyncClient(
                    base_url=internal_model_url(os.getenv("VALIDATION_MODEL_URL", "http://model:8000")),
                    headers={"Authorization": "Bearer " + secret}, timeout=timeout,
                    trust_env=False, follow_redirects=False, limits=httpx2.Limits(max_connections=12),
                ))
                active_runner = Runner(M10Backend(
                    http, os.getenv("MODEL_DEPLOYMENT_ID", "m10-service-v1"), os.environ["MODEL_EXPECTED_ID"],
                    os.getenv("VALIDATION_ALLOW_HOSTED_MODEL", "0") == "1",
                ), timeout=timeout)
            elif runner is None and backend is None and mode != "deterministic":
                raise ValueError("Unrecognized validation backend.")
            application.state.runner = active_runner
            runtime = reader
            if runtime is None:
                kb_secret = os.getenv("KB_API_TOKEN", "")
                trends_secret = os.getenv("TRENDS_API_TOKEN", "")
                if not valid_token(kb_secret) or access in {kb_secret, trends_secret}:
                    raise ValueError("Provide distinct M9 and upstream credentials.")
                kb = await resources.enter_async_context(client(
                    internal_url(os.getenv("VALIDATION_KB_URL", "http://kb:8000"), "kb"), kb_secret,
                ))
                trends = None
                if trends_secret:
                    if not valid_token(trends_secret):
                        raise ValueError("Provide a valid M7 read credential.")
                    trends = await resources.enter_async_context(client(
                        internal_url(os.getenv("VALIDATION_TRENDS_URL", "http://trends:8000"), "trends"),
                        trends_secret,
                    ))
                runtime = EvidenceReader(kb, trends)
            application.state.reader = runtime
            yield

    app = FastAPI(title="Idea Lab Validation Scorers", version="1", lifespan=lifespan)
    app.add_middleware(BoundedBody)
    add_error_handlers(app)

    def authenticate(credential: Annotated[Credential, Depends(bearer)]) -> None:
        authorize(access, credential)

    @app.exception_handler(InvalidCitation)
    async def invalid_evidence(_request, _exc):
        return JSONResponse({"schema_version": "1", "code": "invalid_evidence",
                             "message": "One or more supplied citations did not match M6."}, 422)

    @app.exception_handler(RevisionChanged)
    async def changed_revision(_request, _exc):
        return JSONResponse({"schema_version": "1", "code": "index_changed",
                             "message": "Restart scoring on the current M6 revision."}, 409)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", responses=ERROR_RESPONSES)
    async def ready() -> dict[str, str]:
        if not await app.state.reader.ready():
            raise SourceFailure("not_ready")
        return {"status": "ready"}

    def trace(request: ValidationRequest, data: Observation, worker: str, latency: int,
              status: str, abstentions: int = 0, models: list[str] | None = None) -> None:
        metadata = data.coverage()
        counters.update({
            f"{worker}_calls": 1, f"{worker}_latency_ms": latency,
            f"{worker}_abstentions": abstentions,
            f"{worker}_failures": int(status in {"timeout", "unavailable"}),
        })
        print(json.dumps({
            "schema_version": "1", "scope": request.scope.model_dump(), "parent_step": request.parent_step,
            "step_id": uuid4().hex, "agent": f"validation_{worker}", "kind": "tool_call",
            "tool": "m6_m7_evidence" if worker == "evidence" else "evaluate_rubric",
            "idea_version": request.idea.version, "profile_version": request.profile.version,
            "index_revision": data.state.index_revision if data.state else None,
            "scoring_backend": app.state.runner.backend.version if worker != "evidence" else None,
            "models": models or [],
            "model": models[0] if models and len(models) == 1 else None,
            "model_revision": data.state.model_revision if data.state else None,
            "rubric_version": RUBRIC_VERSION, "status": status, "latency_ms": latency,
            "evidence_count": len(data.hits), "independent_sources": metadata.independent_sources,
            "retrieval_calls": data.searches if worker == "evidence" else 0,
            "citation_checks": data.checks if worker == "evidence" else 0,
            "retries": data.retries if worker == "evidence" else 0,
            "abstentions": abstentions, "ts": datetime.now(UTC).isoformat(),
        }), flush=True)

    async def evaluate(request: ValidationRequest, worker: Worker | None = None, *,
                       audit_day: date | None = None, revision: RevisionScoring | None = None,
                       ) -> ValidationResponse | WorkerResponse:
        if capacity.locked():
            raise SourceFailure("not_ready", retry_after=1)
        async with capacity:
            started = time.monotonic()
            timestamp = datetime.now(UTC)
            evidence = Observation()
            status = "unavailable"
            try:
                await app.state.reader.collect(request, evidence)
                status = evidence.status
            except (InvalidCitation, RevisionChanged):
                status = "rejected"
                raise
            finally:
                trace(request, evidence, "evidence", round((time.monotonic() - started) * 1000), status)
            counters.update({"retrieval_calls": evidence.searches, "citation_checks": evidence.checks,
                             "evidence_retries": evidence.retries})
            runtime: Runner = audit_runner if audit_day else app.state.runner
            as_of = audit_day or timestamp.date()
            values = context(request, evidence, runtime.backend.version, as_of)
            verified = [item.evidence for item in evidence.hits]
            if worker:
                outcome = await runtime.run_worker(worker, request, evidence, as_of)
                if audit_day is None:
                    record_outcome(request, evidence, outcome)
                return WorkerResponse(
                    **values, observed_at=timestamp, evidence=verified, coverage=evidence.coverage(),
                    result=RESULTS[worker].model_validate(outcome.model_dump()),
                )
            saved = revision.previous_workers if (
                revision and evidence.state and evidence.state.model_revision == revision.previous_model_revision
            ) else []
            workers = await runtime.run(request, evidence, as_of, saved)
            for outcome in workers:
                if any(outcome is item for item in saved):
                    trace(request, evidence, outcome.worker, 0, "reused",
                          sum(isinstance(item, Abstention) for item in outcome.scores))
                else:
                    record_outcome(request, evidence, outcome)
            verdict = verdict_payload(request.scope, request.idea, request.profile, verified, workers)
            return ValidationResponse(
                **values, observed_at=timestamp, workers=workers, coverage=evidence.coverage(),
                additional_evidence=[score.dimension for score in verdict.scores if isinstance(score, Abstention)],
                verdict_request=verdict,
            )

    def record_outcome(request: ValidationRequest, data: Observation, result: WorkerResult) -> None:
        trace(request, data, result.worker, result.latency_ms, result.status,
              sum(isinstance(item, Abstention) for item in result.scores),
              sorted({item.model for item in result.scores if isinstance(item, ScoredDimension)}))

    @app.post("/validate", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def validate(request: ValidationRequest) -> ValidationResponse:
        result = await evaluate(request)
        assert isinstance(result, ValidationResponse)
        return result

    @app.post("/revise", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def revise(body: RevisionScoring) -> ValidationResponse:
        result = await evaluate(body.request, revision=body)
        assert isinstance(result, ValidationResponse)
        return result

    @app.post("/audit", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def audit(body: ClaimAudit) -> WorkerResponse:
        worker = next(name for name, dimensions in WORKER_DIMENSIONS.items() if body.dimension in dimensions)
        result = await evaluate(body.request, worker, audit_day=body.as_of)
        assert isinstance(result, WorkerResponse)
        return result

    async def one(request: ValidationRequest, worker: Worker) -> WorkerResponse:
        result = await evaluate(request, worker)
        assert isinstance(result, WorkerResponse)
        return result

    @app.post("/score/demand", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def score_demand(request: DemandRequest) -> WorkerResponse:
        return await one(request, "demand")

    @app.post("/score/competition", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def score_competition(request: CompetitionRequest) -> WorkerResponse:
        return await one(request, "competition")

    @app.post("/score/feasibility", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def score_feasibility(request: FeasibilityRequest) -> WorkerResponse:
        return await one(request, "feasibility")

    @app.post("/score/risk", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    async def score_risk(request: RiskRequest) -> WorkerResponse:
        return await one(request, "risk")

    @app.get("/metrics", dependencies=[Depends(authenticate)], responses=ERROR_RESPONSES)
    def metrics() -> dict[str, str | dict[str, int]]:
        return {"schema_version": "1", "backend": app.state.runner.backend.version,
                "rubric_version": RUBRIC_VERSION, "totals": dict(counters)}

    return app


app = create_app()
