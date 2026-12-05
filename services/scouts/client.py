"""M4's sole network client speaks to the internal M5 service."""

import os
from urllib.parse import urlsplit

import httpx2
from pydantic import ValidationError

from contracts.scouting import FetchRequest, FetchResponse, ServiceError
from services.source_api import SourceFailure, valid_token


class ToolClient:
    def __init__(self, url: str, token: str):
        target = urlsplit(url)
        if (
            target.scheme != "http" or target.netloc not in {
                "tools:8000", "127.0.0.1:8008",
            } or target.path not in {"", "/"} or target.query or target.fragment
            or not valid_token(token)
        ):
            raise ValueError("Configure the internal tools:8000 or local 127.0.0.1:8008 endpoint and fetch token.")
        self.http = httpx2.Client(
            base_url=url, headers={"Authorization": f"Bearer {token}"},
            trust_env=False, follow_redirects=False,
        )

    @classmethod
    def from_env(cls) -> "ToolClient":
        return cls(os.getenv("SCOUTS_TOOLS_URL", "http://127.0.0.1:8008"), os.getenv("TOOLS_FETCH_TOKEN", ""))

    def ready(self) -> bool:
        try:
            return self.http.get("/ready", timeout=2).status_code == 200
        except httpx2.HTTPError:
            return False

    def fetch(self, request: FetchRequest, timeout: float) -> FetchResponse:
        try:
            reply = self.http.post("/fetch", json=request.model_dump(mode="json"), timeout=timeout)
            if reply.status_code == 200:
                result = FetchResponse.model_validate_json(reply.content)
                if result.scope != request.scope:
                    raise SourceFailure("tool_unavailable")
                return result
            if not reply.is_error:
                raise SourceFailure("tool_unavailable")
            error = ServiceError.model_validate_json(reply.content)
            raise SourceFailure(error.code, error.retry_after_seconds)
        except httpx2.TimeoutException as exc:
            raise SourceFailure("source_timeout") from exc
        except (httpx2.HTTPError, ValidationError) as exc:
            raise SourceFailure("tool_unavailable") from exc
