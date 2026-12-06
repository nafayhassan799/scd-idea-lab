"""Authenticated M9/M10 transport with explicit deployment and actual model identity."""

from urllib.parse import urlsplit

import httpx2

from contracts.inference import ABSTENTION_MODEL, HOSTED_MODEL
from contracts.validation_scoring import BackendDecision, RubricTask


class M10Backend:
    def __init__(self, client: httpx2.AsyncClient, deployment: str, expected_model: str, hosted: bool):
        if not deployment or not expected_model or len(deployment) + len(expected_model) > 120:
            raise ValueError("M9 requires both a deployment release and its expected model identity.")
        self.http = client
        self.deployment = deployment
        self.expected_model = expected_model
        self.version = f"{deployment}@{expected_model}"
        self.hosted = hosted
        self.accepted_models = {expected_model, ABSTENTION_MODEL}
        if hosted:
            self.accepted_models.add(HOSTED_MODEL)

    async def score(self, task: RubricTask) -> BackendDecision:
        response = await self.http.post("/score", json=task.model_dump(mode="json"))
        response.raise_for_status()
        if response.headers.get("x-m10-deployment") != self.deployment:
            raise ValueError("Unexpected M10 deployment.")
        decision = BackendDecision.model_validate_json(response.content)
        route = response.headers.get("x-m10-route")
        if route == "local_tuned" and decision.model == self.expected_model:
            return decision
        if route == "hosted" and self.hosted and decision.model == HOSTED_MODEL:
            return decision
        if route == "abstention" and decision.model == ABSTENTION_MODEL and decision.score is None:
            return decision
        raise ValueError("M10 reported a model outside the allowed scoring route.")


def internal_model_url(value: str) -> str:
    route = urlsplit(value)
    if (
        route.scheme != "http" or route.hostname not in {"model", "127.0.0.1"}
        or route.username is not None or route.password is not None
        or route.path not in ("", "/") or route.query or route.fragment
    ):
        raise ValueError("M9 requires the internal M10 address.")
    return value
