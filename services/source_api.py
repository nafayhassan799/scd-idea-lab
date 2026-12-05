"""Authentication, structured errors, and JSON-line traces for M4 and M5."""

import asyncio
import hmac
import sys

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from contracts.scouting import ErrorCode, ServiceError, SourceTrace

bearer = HTTPBearer(auto_error=False)
ERRORS: dict[ErrorCode, tuple[int, str]] = {
    "invalid_request": (422, "The request does not match the version-one contract."),
    "unauthorized": (401, "A valid service credential is required."),
    "not_ready": (503, "The service is not ready."),
    "budget_unregistered": (403, "The run or job does not have a Tool Layer budget."),
    "budget_conflict": (409, "The budget update conflicts with its stored limits or approval."),
    "approval_required": (403, "This operation needs a recorded approval."),
    "budget_exhausted": (429, "The run or job has reached its fetch budget."),
    "source_rate_limited": (429, "The source is rate limited."),
    "destination_denied": (403, "The destination is outside the source policy."),
    "redirect_denied": (502, "The source returned a redirect that the Tool Layer cannot follow."),
    "robots_denied": (502, "The source robots policy could not be confirmed."),
    "source_timeout": (504, "The source request timed out."),
    "source_unavailable": (502, "The source is temporarily unavailable."),
    "invalid_upstream": (502, "The source response did not match the expected public format."),
    "tool_unavailable": (503, "The Tool Layer is unavailable."),
}
ERROR_RESPONSES: dict[int | str, dict[str, type[ServiceError]]] = {
    status: {"model": ServiceError} for status, _ in ERRORS.values()
}
Credential = HTTPAuthorizationCredentials | None
MAX_BODY = 128 * 1024


class BoundedBody:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        buffer = bytearray()
        try:
            async with asyncio.timeout(10):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(buffer) + len(chunk) > MAX_BODY:
                        await JSONResponse({"schema_version": "1", "code": "request_too_large"}, 413)(scope, receive, send)
                        return
                    buffer.extend(chunk)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            await JSONResponse({"schema_version": "1", "code": "request_timeout"}, 408)(scope, receive, send)
            return

        async def replay() -> Message:
            return {"type": "http.request", "body": bytes(buffer), "more_body": False}

        await self.app(scope, replay, send)


class SourceFailure(Exception):
    def __init__(self, code: ErrorCode, retry_after: int | None = None):
        self.status, message = ERRORS[code]
        self.error = ServiceError(code=code, message=message, retry_after_seconds=retry_after)
        super().__init__(code)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(SourceFailure)
    async def failed(_: Request, exc: SourceFailure) -> JSONResponse:
        delay = exc.error.retry_after_seconds
        headers = {"Retry-After": str(delay)} if delay is not None else {}
        if exc.status == 401:
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse(exc.error.model_dump(mode="json"), exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _: RequestValidationError) -> JSONResponse:
        return await failed(request, SourceFailure("invalid_request"))


def valid_token(token: str) -> bool:
    return len(token) >= 32 and token.isascii() and all(33 <= ord(char) <= 126 for char in token)


def authorize(expected: str, credential: Credential) -> None:
    if (
        not valid_token(expected)
        or credential is None
        or not hmac.compare_digest(expected.encode(), credential.credentials.encode())
    ):
        raise SourceFailure("unauthorized")


def emit_trace(trace: SourceTrace) -> None:
    print(trace.model_dump_json(), file=sys.stderr, flush=True)
