"""Request validation responses omit values that may contain credentials."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def redact_invalid_input(application: FastAPI) -> None:
    @application.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        issues = [
            {"loc": issue["loc"], "type": issue["type"], "msg": issue["msg"]}
            for issue in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": issues})
