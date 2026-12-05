"""Internal FastAPI entry point for on-demand M4 collection."""

import os
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import Depends, FastAPI

from contracts.scouting import ScoutRequest, ScoutResponse
from services.scouts.client import ToolClient
from services.scouts.collect import Scouts
from services.source_api import (
    ERROR_RESPONSES,
    Credential,
    SourceFailure,
    add_error_handlers,
    authorize,
    bearer,
    valid_token,
)


def create_app(client: ToolClient | None = None, api_token: str | None = None) -> FastAPI:
    if api_token is None:
        api_token = os.getenv("SCOUTS_API_TOKEN", "")
    capacity = BoundedSemaphore(4)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        internal = client
        if internal is None:
            try:
                internal = ToolClient.from_env()
            except ValueError:
                pass
        application.state.tools = internal
        try:
            yield
        finally:
            if internal is not None and client is None:
                internal.http.close()

    application = FastAPI(title="Idea Lab Scouts", version="1", lifespan=lifespan)
    add_error_handlers(application)

    def configured() -> ToolClient:
        tools: ToolClient | None = getattr(application.state, "tools", None)
        if tools is None or not valid_token(api_token):
            raise SourceFailure("not_ready")
        return tools

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/ready", responses={503: ERROR_RESPONSES[503]})
    def ready() -> dict[str, str]:
        if not configured().ready():
            raise SourceFailure("not_ready")
        return {"status": "ready"}

    @application.post("/scout", responses=ERROR_RESPONSES)
    def scout(body: ScoutRequest, auth: Annotated[Credential, Depends(bearer)]) -> ScoutResponse:
        authorize(api_token, auth)
        tools = configured()
        if not capacity.acquire(blocking=False):
            raise SourceFailure("not_ready")
        try:
            return Scouts(tools).collect(body)
        finally:
            capacity.release()

    return application


app = create_app()
