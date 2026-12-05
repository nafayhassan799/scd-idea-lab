"""Read independently checked M10 held-out labels without changing training data."""

import json
from pathlib import Path
from typing import Literal

from pydantic import Field

from contracts.validation_scoring import BackendDecision
from contracts.verdict import Confidence, Contract, Score
from jobs.scoring_model.dataset import Example


class Review(Contract):
    example_id: str
    reviewer: Literal["irtaza", "nafay"]
    score: Score | None
    confidence: Confidence | None
    evidence_ids: list[str]
    notes: str = Field(min_length=1, max_length=900)


def assigned(index: int) -> str:
    return "irtaza" if index % 2 == (index // 6) % 2 else "nafay"


def load_reviews(rows: list[Example], path: Path) -> list[Example]:
    if any(row.split != "test" for row in rows):
        raise ValueError("Human labels may replace held-out references only.")
    reviews = [Review.model_validate(item) for item in json.loads(path.read_bytes())]
    by_id = {review.example_id: review for review in reviews}
    if len(by_id) != len(reviews) or by_id.keys() != {item.example_id for item in rows}:
        raise ValueError("Supply exactly one blind review for every held-out example.")
    result = []
    for index, row in enumerate(rows):
        review = by_id[row.example_id]
        if (review.reviewer != assigned(index) or not review.notes.strip()
                or not set(review.evidence_ids) <= set(row.task.qualifying_ids)):
            raise ValueError(f"Wrong assigned reviewer or unverifiable evidence for {row.example_id}.")
        target = BackendDecision(dimension=row.task.dimension, rubric_version=row.task.rubric_version,
                                 model="student-checked-reference", score=review.score, confidence=review.confidence,
                                 evidence_ids=review.evidence_ids, reason=review.notes)
        result.append(row.model_copy(update={"target": target}))
    return result


def template(rows: list[Example]) -> list[dict]:
    return [{"example_id": row.example_id, "reviewer": assigned(index),
             "score": None, "confidence": None, "evidence_ids": [], "notes": ""}
            for index, row in enumerate(rows)]
