"""Private M5 hosted inference protocol with an explicit spend admission."""

from typing import Annotated, Literal

from pydantic import Field

from contracts.scouting import Correlated, ScopeId
from contracts.verdict import Contract

GROQ_MODEL = "qwen/qwen3.8-27b"
HOSTED_MODEL = "groq/" + GROQ_MODEL
ABSTENTION_MODEL = "m10-abstention-v1"


class HostedBudget(Correlated):
    approval_id: ScopeId
    requests: Annotated[int, Field(strict=True, ge=1, le=30)]
    tokens: Annotated[int, Field(strict=True, ge=1, le=100_000)]
    usd_micros: Annotated[int, Field(strict=True, ge=0, le=100_000)]


class HostedBudgetStatus(HostedBudget):
    requests_used: int
    tokens_reserved_or_used: int
    usd_micros_reserved_or_used: int


class HostedInference(Correlated):
    request_id: ScopeId
    system: Annotated[str, Field(min_length=1, max_length=2000)]
    context: Annotated[str, Field(min_length=2, max_length=12000)]
    max_output_tokens: Annotated[int, Field(strict=True, ge=8, le=256)]


class HostedResponse(Contract):
    schema_version: Literal["1"] = "1"
    model: Literal["groq/llama-3.1-8b-instant", "groq/qwen/qwen3.8-27b"] = "groq/qwen/qwen3.8-27b"
    text: Annotated[str, Field(min_length=1, max_length=8192)]
    input_tokens: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] | None
    output_tokens: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] | None
    accounted_usd_micros: Annotated[int, Field(strict=True, ge=0)]
