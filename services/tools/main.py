"""Internal FastAPI entry point for M5."""

import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI

from contracts.inference import (
    HostedBudget,
    HostedBudgetStatus,
    HostedInference,
    HostedResponse,
)
from contracts.scouting import BudgetRequest, BudgetStatus, FetchRequest, FetchResponse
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
from services.tools.discussion_allowlist import load_reviewed
from services.tools.fetcher import Fetcher
from services.tools.hosted import HostedLedger, HostedProvider, PriceCeilings
from services.tools.state import Store
from services.tools.transport import PublicTransport


def create_app(
    fetcher: Fetcher | None = None, *, fetch_token: str | None = None, budget_token: str | None = None,
    hosted: HostedProvider | None = None, inference_token: str | None = None,
) -> FastAPI:
    if fetch_token is None:
        fetch_token = os.getenv("TOOLS_FETCH_TOKEN", "")
    if budget_token is None:
        budget_token = os.getenv("TOOLS_BUDGET_TOKEN", "")
    github_token = os.getenv("TOOLS_GITHUB_TOKEN", "")
    inference_key = inference_token if inference_token is not None else os.getenv("TOOLS_INFERENCE_TOKEN", "")
    state_db = Path(os.getenv("TOOLS_STATE_DB", ".scd-tools/state.sqlite3"))

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.hosted = hosted
        if fetcher is not None:
            application.state.fetcher = fetcher
            yield
            return
        transport: PublicTransport | None = None
        try:
            store = Store(state_db)
            transport = PublicTransport()
            allowlist_path = os.getenv("TOOLS_DISCUSSION_ALLOWLIST", "")
            discussion_allowlist = load_reviewed(Path(allowlist_path)) if allowlist_path else frozenset()
            application.state.fetcher = Fetcher(store, transport, github_token, discussion_allowlist=discussion_allowlist)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            application.state.fetcher = None
        if hosted is None and transport is not None and os.getenv("TOOLS_HOSTED_ENABLED", "0") == "1":
            key = os.getenv("TOOLS_GROQ_API_KEY", "")
            try:
                inputs = int(os.environ["TOOLS_HOSTED_INPUT_MICROS_PER_MILLION"])
                outputs = int(os.environ["TOOLS_HOSTED_OUTPUT_MICROS_PER_MILLION"])
                if valid_token(key) and valid_token(inference_key) and 0 < min(inputs, outputs) <= max(inputs, outputs) <= 10_000_000:
                    application.state.hosted = HostedProvider(HostedLedger(store), transport, key, PriceCeilings(inputs, outputs))
            except (KeyError, ValueError, sqlite3.Error):
                application.state.hosted = None
        try:
            yield
        finally:
            if transport:
                transport.executor.shutdown(wait=False, cancel_futures=True)

    application = FastAPI(title="Idea Lab Tool Layer", version="1", lifespan=lifespan)
    application.add_middleware(BoundedBody)
    add_error_handlers(application)

    def configured() -> Fetcher:
        service: Fetcher | None = getattr(application.state, "fetcher", None)
        if (
            service is None or not valid_token(fetch_token) or not valid_token(budget_token)
            or fetch_token == budget_token or (github_token and not valid_token(github_token))
        ):
            raise SourceFailure("not_ready")
        return service

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/ready", responses={503: ERROR_RESPONSES[503]})
    def ready() -> dict[str, str]:
        try:
            configured().store.ready()
        except sqlite3.Error as exc:
            raise SourceFailure("not_ready") from exc
        return {"status": "ready"}

    @application.put("/budgets", responses=ERROR_RESPONSES)
    def budget(body: BudgetRequest, auth: Annotated[Credential, Depends(bearer)]) -> BudgetStatus:
        authorize(budget_token, auth)
        try:
            return configured().store.budget(body)
        except sqlite3.Error as exc:
            raise SourceFailure("not_ready") from exc

    @application.post("/fetch", responses=ERROR_RESPONSES)
    def fetch(body: FetchRequest, auth: Annotated[Credential, Depends(bearer)]) -> FetchResponse:
        authorize(fetch_token, auth)
        return configured().fetch(body)

    def hosted_service() -> HostedProvider:
        service: HostedProvider | None = application.state.hosted
        if service is None or not valid_token(inference_key) or inference_key in {fetch_token, budget_token}:
            raise SourceFailure("not_ready")
        return service

    @application.put("/inference/budgets", responses=ERROR_RESPONSES)
    def inference_budget(body: HostedBudget, auth: Annotated[Credential, Depends(bearer)]) -> HostedBudgetStatus:
        authorize(budget_token, auth)
        try:
            return hosted_service().ledger.budget(body)
        except sqlite3.Error as exc:
            raise SourceFailure("not_ready") from exc

    @application.post("/inference", responses=ERROR_RESPONSES)
    def inference(body: HostedInference, auth: Annotated[Credential, Depends(bearer)]) -> HostedResponse:
        authorize(inference_key, auth)
        try:
            return hosted_service().inference(body)
        except sqlite3.Error as exc:
            raise SourceFailure("not_ready") from exc

    return application


app = create_app()
