"""Bounded parallel worker execution and selective input fingerprints."""

import asyncio
import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from contracts.knowledge import SearchHit
from contracts.validation_scoring import (
    WORKER_DIMENSIONS,
    RubricTask,
    ValidationRequest,
    Worker,
    WorkerResult,
)
from contracts.verdict import Abstention, DimensionResult, ScoredDimension
from services.validation_scorers import competition, demand, feasibility, risk
from services.validation_scorers.evidence import Observation
from services.validation_scorers.model import (
    BASELINE_VERSION,
    RUBRIC_VERSION,
    Assessment,
    Plan,
    ScoringBackend,
)

WorkerFunction = Callable[[ValidationRequest, list[SearchHit], date], Assessment]
WORKERS: dict[Worker, WorkerFunction] = {
    "demand": demand.assess,
    "competition": competition.assess,
    "feasibility": feasibility.assess,
    "risk": risk.assess,
}
FIELDS = {
    "demand": {"audience", "core_features"},
    "competition": {"audience", "core_features", "differentiators"},
    "feasibility": {"core_features", "required_skills", "learning_targets", "dependencies",
                    "complexity", "compute", "delivery"},
    "risk": {"dependencies", "delivery", "sensitive_data", "commercial_use"},
}


def basis(worker: Worker, request: ValidationRequest, evidence: Observation, as_of: date, backend: str) -> str:
    local = backend == BASELINE_VERSION
    idea = request.idea.model_dump(mode="json", include=FIELDS[worker] if local else None)
    profile = (
        request.profile.model_dump(mode="json", exclude={"version"}) if local and worker == "feasibility"
        else request.profile.model_dump(mode="json") if not local else None
    )
    material = {
        "owner": request.profile.user_id, "idea_id": request.idea.idea_id, "worker": worker,
        "idea": idea, "profile": profile, "as_of": as_of.isoformat(), "rubric": RUBRIC_VERSION,
        "backend": backend, "status": evidence.status,
        "revision": evidence.state.index_revision if evidence.state else None,
        "evidence": [item.model_dump(mode="json", exclude={"score"}) for item in evidence.hits],
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def can_reuse(previous: WorkerResult, replacement: WorkerResult) -> bool:
    return previous.status == replacement.status == "completed" and all(
        item.status == "scored" for item in previous.scores
    ) and (
        previous.worker, previous.basis
    ) == (replacement.worker, replacement.basis)


def context(request: ValidationRequest, observation: Observation, backend: str, as_of: date) -> dict[str, Any]:
    return {
        "scope": request.scope, "parent_step": request.parent_step, "idea_id": request.idea.idea_id,
        "idea_version": request.idea.version, "profile_version": request.profile.version,
        "index_revision": observation.state.index_revision if observation.state else None,
        "evidence_model_revision": observation.state.model_revision if observation.state else None,
        "as_of": as_of, "rubric_version": RUBRIC_VERSION, "backend": backend,
    }


async def score(plan: Plan, request: ValidationRequest, observation: Observation,
                backend: ScoringBackend, as_of: date) -> DimensionResult:
    task = RubricTask(
        **context(request, observation, backend.version, as_of),
        dimension=plan.dimension, idea=request.idea, profile=request.profile,
        evidence=[item.evidence for item in observation.hits], qualifying_ids=list(plan.ids),
        features=dict(plan.features), suggested_score=plan.score, suggested_confidence=plan.confidence,
        rationale=plan.reason,
    )
    result = await backend.score(task)
    allowed_models = getattr(backend, "accepted_models", {backend.version})
    if (result.dimension, result.rubric_version) != (plan.dimension, RUBRIC_VERSION) or result.model not in allowed_models:
        raise ValueError("Backend returned incompatible scoring metadata.")
    if not set(result.evidence_ids) <= set(task.qualifying_ids):
        raise ValueError("Backend cited evidence outside the admissible excerpt set.")
    if result.score is None or result.confidence is None:
        return Abstention(
            status="abstained", dimension=plan.dimension, reason=result.reason, rubric_version=RUBRIC_VERSION,
        )
    return ScoredDimension(
        status="scored", dimension=plan.dimension, score=result.score, confidence=result.confidence,
        reason=result.reason, evidence_ids=result.evidence_ids, rubric_version=RUBRIC_VERSION,
        model=result.model, features=dict(plan.features),
    )


class Runner:
    def __init__(self, backend: ScoringBackend, *, timeout: float = 2.5,
                 workers: dict[Worker, WorkerFunction] | None = None):
        self.backend = backend
        self.timeout = timeout
        self.workers = workers if workers is not None else WORKERS

    async def run_worker(self, worker: Worker, request: ValidationRequest, data: Observation,
                         as_of: date, previous: WorkerResult | None = None) -> WorkerResult:
        start = time.monotonic()
        fingerprint = basis(worker, request, data, as_of, self.backend.version)

        def elapsed() -> int:
            return round((time.monotonic() - start) * 1000)

        def unavailable(status: str, detail: str) -> WorkerResult:
            return WorkerResult.model_validate({
                "worker": worker, "basis": fingerprint, "status": status, "latency_ms": elapsed(),
                "scores": [
                    Abstention(status="abstained", dimension=dimension, reason=detail, rubric_version=RUBRIC_VERSION)
                    for dimension in WORKER_DIMENSIONS[worker]
                ],
            })

        if data.status == "unavailable":
            return unavailable("unavailable", "The knowledge base could not verify evidence.")
        if previous is not None and (
            previous.status == "completed" and previous.worker == worker and previous.basis == fingerprint
            and all(item.status == "scored" for item in previous.scores)
        ):
            return previous
        completed: list[DimensionResult] = []
        outcome: Assessment | None = None

        def partial(status: str, detail: str) -> WorkerResult:
            if not completed or outcome is None:
                return unavailable(status, detail)
            remaining = WORKER_DIMENSIONS[worker][len(completed):]
            return WorkerResult(
                worker=worker, basis=fingerprint, status="completed", latency_ms=elapsed(),
                scores=[*completed, *[Abstention(status="abstained", dimension=dimension, reason=detail,
                                                  rubric_version=RUBRIC_VERSION) for dimension in remaining]],
                effort=outcome.effort, blockers=outcome.blockers, duplicates=outcome.duplicates,
            )

        try:
            async with asyncio.timeout(self.timeout):
                outcome = await asyncio.to_thread(self.workers[worker], request, data.hits, as_of)
                facts = ([outcome.effort] if outcome.effort is not None else []) + outcome.blockers + outcome.duplicates
                verified = {item.evidence.evidence_id for item in data.hits}
                if any(not set(item.evidence_ids) <= verified for item in facts):
                    raise ValueError("Worker returned unverified gate facts.")
                if tuple(plan.dimension for plan in outcome.plans) != WORKER_DIMENSIONS[worker]:
                    raise ValueError("Worker returned unexpected scoring dimensions.")
                for plan in outcome.plans:
                    completed.append(await score(plan, request, data, self.backend, as_of))
                return WorkerResult(
                    worker=worker, basis=fingerprint, status="completed", latency_ms=elapsed(), scores=completed,
                    effort=outcome.effort, blockers=outcome.blockers, duplicates=outcome.duplicates,
                )
        except TimeoutError:
            return partial("timeout", "The scoring worker exceeded its deadline.")
        except Exception:  # noqa: BLE001 - this boundary isolates independently failing workers.
            return partial("unavailable", "The scoring worker did not return a valid result.")

    async def run(self, request: ValidationRequest, data: Observation, as_of: date | None = None,
                  previous: list[WorkerResult] | None = None) -> list[WorkerResult]:
        day = as_of or datetime.now(UTC).date()
        saved = {result.worker: result for result in previous or []}
        return list(await asyncio.gather(*(
            self.run_worker(worker, request, data, day, saved.get(worker)) for worker in WORKER_DIMENSIONS
        )))
