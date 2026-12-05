"""Internal FastAPI entry point for M5."""

import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI

from contracts.scouting import BudgetRequest, BudgetStatus, FetchRequest, FetchResponse
from services.source_api import (
    ERROR_RESPONSES,
    Credential,
    SourceFailure,
    add_error_handlers,
    authorize,
    bearer,
    valid_token,
)
from services.tools.fetcher import Fetcher
from services.tools.state import Store
from services.tools.transport import PublicTransport


def create_app(
    fetcher: Fetcher | None = None, *, fetch_token: str | None = None, budget_token: str | None = None,
) -> FastAPI:
    if fetch_token is None:
        fetch_token = os.getenv("TOOLS_FETCH_TOKEN", "")
    if budget_token is None:
        budget_token = os.getenv("TOOLS_BUDGET_TOKEN", "")
    github_token = os.getenv("TOOLS_GITHUB_TOKEN", "")
    state_db = Path(os.getenv("TOOLS_STATE_DB", ".scd-tools/state.sqlite3"))

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if fetcher is not None:
            application.state.fetcher = fetcher
            yield
            return
        transport: PublicTransport | None = None
        try:
            store = Store(state_db)
            transport = PublicTransport()
            application.state.fetcher = Fetcher(store, transport, github_token)
        except (OSError, sqlite3.Error):
            application.state.fetcher = None
        try:
            yield
        finally:
            if transport:
                transport.executor.shutdown(wait=False, cancel_futures=True)

    application = FastAPI(title="Idea Lab Tool Layer", version="1", lifespan=lifespan)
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

    return application


app = create_app()
