"""Separate computed assessment features from optional scoring judgment."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import JsonValue

from contracts.validation_scoring import (
    DETERMINISTIC_SCORER,
    BackendDecision,
    RubricTask,
)
from contracts.verdict import Dimension, DuplicateProduct, EffortEstimate, RiskBlocker

RUBRIC_VERSION = "m9-validation-v1"
BASELINE_VERSION = DETERMINISTIC_SCORER


@dataclass(frozen=True)
class Plan:
    dimension: Dimension
    reason: str
    ids: tuple[str, ...] = ()
    features: Mapping[str, JsonValue] = field(default_factory=dict)
    score: float | None = None
    confidence: float | None = None


@dataclass
class Assessment:
    plans: tuple[Plan, ...]
    effort: EffortEstimate | None = None
    blockers: list[RiskBlocker] = field(default_factory=list)
    duplicates: list[DuplicateProduct] = field(default_factory=list)


class ScoringBackend(Protocol):
    version: str

    async def score(self, task: RubricTask) -> BackendDecision: ...


class DeterministicRubric:
    version = BASELINE_VERSION

    async def score(self, task: RubricTask) -> BackendDecision:
        return BackendDecision(
            dimension=task.dimension,
            rubric_version=task.rubric_version,
            model=self.version,
            score=task.suggested_score,
            confidence=task.suggested_confidence,
            reason=task.rationale,
            evidence_ids=task.qualifying_ids if task.suggested_score is not None else [],
        )
