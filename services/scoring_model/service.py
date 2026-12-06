"""Strict score validation, a corrective retry, then budgeted hosted fallback."""

import asyncio
import hashlib
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Literal
from urllib.parse import urlsplit

import httpx2

from contracts.inference import ABSTENTION_MODEL, HostedInference, HostedResponse
from contracts.validation_scoring import BackendDecision, RubricTask
from jobs.scoring_model.prompts import (
    PROMPT_VERSION,
    PromptTooLong,
    messages,
    parse_output,
)
from services.scoring_model.engine import Generation, Generator

PRIVATE = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|\b(?:\+?\d[\d .()-]{8,}\d)\b|"
    r"\b(?:password|secret|api[ _-]?key)\s*[:=]\s*[^\s,]{6,}", re.IGNORECASE,
)
Route = Literal["local_tuned", "hosted", "abstention"]


@dataclass
class Result:
    decision: BackendDecision
    route: Route
    retries: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    usd_micros: int | None = None
    fallback_status: str = "not_attempted"
    abstention_code: str | None = None
    local_input_tokens: int | None = None
    local_output_tokens: int | None = None


class ToolClient:
    def __init__(self, http: httpx2.AsyncClient):
        self.http = http

    async def request(self, body: HostedInference) -> HostedResponse:
        response = await self.http.post("/inference", json=body.model_dump(mode="json"))
        response.raise_for_status()
        return HostedResponse.model_validate_json(response.content)


def tool_url(value: str) -> str:
    route = urlsplit(value)
    if (
        route.scheme != "http" or route.hostname not in {"tools", "127.0.0.1"}
        or route.username is not None or route.password is not None
        or route.path not in ("", "/") or route.query or route.fragment
    ):
        raise ValueError("M10 requires the internal Tool Layer address.")
    return value


def hosted_request(task: RubricTask, prompt: list[dict[str, str]]) -> HostedInference:
    data = json.loads(prompt[-1]["content"])
    # Exclude free-text profile and proposal fields unless the rubric needs precisely these scoped inputs.
    idea = data["idea"]
    data["idea"] = {field: value for field, value in idea.items() if field not in {"title", "summary"}}
    profile = data["profile"]
    data["profile"] = {field: value for field, value in profile.items()
                       if field in {"skills", "hours_per_week", "weeks_available", "compute", "goal", "interests"}}
    origins: dict[str, str] = {}
    for record in data["records"]:
        record["origin"] = origins.setdefault(record["origin"], f"origin-{len(origins) + 1}")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")
    if PRIVATE.search(payload):
        raise ValueError("Personal or credential-like text cannot be sent to hosted inference.")
    fingerprint = hashlib.sha256(
        f"{task.scope.kind}/{task.scope.id}/{task.idea_id}/{task.idea_version}/{task.profile_version}/"
        f"{task.dimension.value}/{task.rubric_version}/{prompt[0]['content']}/{payload}".encode()
    ).hexdigest()
    return HostedInference(
        scope=task.scope, parent_step=task.parent_step, request_id="score-" + fingerprint[:48],
        system=prompt[0]["content"], context=payload, max_output_tokens=160,
    )


class Scoring:
    def __init__(self, engine: Generator | None, fallback: ToolClient | None, *, local_seconds: float = 35,
                 hosting_seconds: float = 12):
        self.engine = engine
        self.prompt_version = getattr(engine, "prompt_version", PROMPT_VERSION)
        self.fallback = fallback
        self.local_seconds = local_seconds
        self.hosting_seconds = hosting_seconds
        self.local_slot = asyncio.Semaphore(1)

    async def local(self, effect: Callable[[float], Generation], timeout: float) -> Generation:
        started = time.monotonic()
        await asyncio.wait_for(self.local_slot.acquire(), timeout=timeout)
        remaining = timeout - (time.monotonic() - started)
        if remaining <= 0:
            self.local_slot.release()
            raise TimeoutError
        job = asyncio.get_running_loop().run_in_executor(None, effect, remaining)

        def finished(future: asyncio.Future) -> None:
            self.local_slot.release()
            if not future.cancelled():
                future.exception()

        # A cancelled waiter cannot release the inference slot while the model still runs.
        job.add_done_callback(finished)
        return await asyncio.wait_for(asyncio.shield(job), timeout=remaining)

    async def score(self, task: RubricTask, rubric: dict) -> Result:
        total_input = total_output = retries = 0

        def abstain(reason: str, code: str, status: str = "not_attempted") -> Result:
            return Result(BackendDecision(
                dimension=task.dimension, rubric_version=task.rubric_version, model=ABSTENTION_MODEL,
                reason=reason,
            ), "abstention", retries=retries, fallback_status=status, abstention_code=code,
                          local_input_tokens=total_input or None, local_output_tokens=total_output or None)

        if task.rubric_version != rubric["version"]:
            raise ValueError("Unsupported rubric version.")
        if not task.qualifying_ids:
            return abstain("No qualifying evidence supports this dimension.", "no_admissible_evidence")
        try:
            initial = messages(task, rubric, version=self.prompt_version)
        except PromptTooLong:
            return abstain("The verified evidence exceeds the scoring context budget.", "context_budget")
        local_context_exceeded = False
        engine = self.engine
        if engine is not None:
            deadline = time.monotonic() + self.local_seconds
            for attempt in range(2):
                timeout = deadline - time.monotonic()
                if timeout <= 0.05:
                    break
                try:
                    prompt = messages(task, rubric, corrective=True, version=self.prompt_version) if attempt else initial
                    retries += attempt
                    generated = await self.local(partial(engine.generate, prompt), timeout)
                    total_input += generated.input_tokens
                    total_output += generated.output_tokens
                    checked = parse_output(generated.text, task, engine.model_id)
                    return Result(checked, "local_tuned", retries=retries, input_tokens=total_input,
                                  output_tokens=total_output, local_input_tokens=total_input,
                                  local_output_tokens=total_output,
                                  abstention_code="model_abstained" if checked.score is None else None)
                except PromptTooLong:
                    local_context_exceeded = True
                    break
                except ValueError:
                    continue
                except (RuntimeError, TimeoutError, OSError, TypeError):
                    break
        if self.fallback is None:
            if local_context_exceeded:
                return abstain("The verified evidence exceeds the scoring context budget.", "context_budget")
            return abstain("A valid local score was unavailable and hosted inference is disabled.", "no_valid_local_score")
        try:
            body = hosted_request(task, initial)
            reply = await asyncio.wait_for(self.fallback.request(body), timeout=self.hosting_seconds)
        except httpx2.HTTPStatusError as exc:
            status = "budget_or_approval_denied" if exc.response.status_code in {403, 409, 429} else "unavailable"
            return abstain("Hosted inference was unavailable or lacked budget authorization.", status, status)
        except (ValueError, httpx2.HTTPError, TimeoutError):
            return abstain("Hosted inference was unavailable or its input was unsuitable.", "hosted_unavailable", "unavailable")
        try:
            agreed = parse_output(reply.text, task, reply.model)
        except ValueError:
            result = abstain("Hosted inference returned an invalid rating or citation.", "invalid_hosted_score", "invalid_response")
            result.input_tokens, result.output_tokens = reply.input_tokens, reply.output_tokens
            result.usd_micros = reply.accounted_usd_micros
            return result
        return Result(agreed, "hosted", retries, reply.input_tokens, reply.output_tokens,
                      reply.accounted_usd_micros, "succeeded",
                      abstention_code="model_abstained" if agreed.score is None else None,
                      local_input_tokens=total_input or None, local_output_tokens=total_output or None)
