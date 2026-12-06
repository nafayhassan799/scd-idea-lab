"""Evaluate the unchanged M11 engine against blinded verdict scenarios."""

import json
from collections import Counter
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import Field, model_validator

from contracts.verdict import (
    Contract,
    Decision,
    Dimension,
    GateName,
    VerdictRequest,
    VerdictResponse,
)
from jobs.scoring_model.dataset import DATA, load
from services.verdict.engine import evaluate
from services.verdict.rules import load_rules

ROOT = DATA.parents[1]
DATASET = ROOT / "data" / "evaluation" / "verdict-v1.json"
Students = Literal["irtaza", "nafay"]


class Scenario(Contract):
    case_id: str
    family_id: str
    title: str
    brief: str
    partition: Literal["tuning", "final"]
    platforms: list[str] = Field(min_length=1, max_length=3)
    evidence: list[str] = Field(min_length=1, max_length=3)
    scores: list[float | None] = Field(min_length=6, max_length=6)
    confidence: float = Field(ge=0, le=1, default=0.9)
    hours: float = Field(ge=0, default=40)
    effort: float | None = Field(ge=0, default=24)
    goal: Literal["portfolio", "course_project", "startup"] = "portfolio"
    blocker: str | None = None
    duplicate: str | None = None
    fixture_verdict: Decision
    fixture_gate: GateName | None = None

    @model_validator(mode="after")
    def complete(self) -> "Scenario":
        if len(self.platforms) != len(self.evidence) or not self.family_id.startswith("verdict-"):
            raise ValueError("Each synthetic evidence fact needs its platform and a reserved verdict family.")
        return self

    def request(self) -> VerdictRequest:
        facts = [
            {"evidence_id": f"ev-{i}", "card_id": f"{self.family_id}-{i}", "source": source,
             "independent_source_id": f"{self.family_id}-origin-{i}", "quote": fact,
             "url": f"https://evidence.example/{quote(self.case_id)}/{i}"}
            for i, (source, fact) in enumerate(zip(self.platforms, self.evidence, strict=True), 1)
        ]
        pointers = [fact["evidence_id"] for fact in facts]
        slots = []
        for dimension, value in zip(Dimension, self.scores, strict=True):
            common = {"dimension": dimension, "rubric_version": "m9-validation-v1"}
            slots.append({**common, "status": "abstained", "reason": "This fixture supplies no score for the dimension."}
                         if value is None else {**common, "status": "scored", "score": value,
                                               "confidence": self.confidence, "model": "m13-rule-fixture-v1",
                                               "reason": self.brief, "evidence_ids": pointers})
        return VerdictRequest.model_validate({
            "run_id": self.case_id, "idea_id": self.family_id, "version": 1,
            "profile": {"user_id": "synthetic-student", "version": 1, "skills": ["Python", "testing"],
                        "hours_per_week": self.hours, "weeks_available": 1, "team_size": 1,
                        "compute": "laptop", "goal": self.goal},
            "evidence": facts, "scores": slots,
            "estimated_effort": {"hours": self.effort, "evidence_ids": pointers[:1]} if self.effort is not None else None,
            "risk_blockers": [{"reason": self.blocker, "evidence_ids": pointers[-1:]}] if self.blocker else [],
            "same_user_duplicates": [{"name": self.duplicate, "evidence_ids": pointers[-1:]}] if self.duplicate else [],
        })


class Judgments(Contract):
    case_id: str
    independent: dict[Students, Decision]
    reference: Decision
    reconciliation: str = Field(min_length=1)

    @model_validator(mode="after")
    def two_reviewers(self) -> "Judgments":
        if set(self.independent) != {"irtaza", "nafay"}:
            raise ValueError("A reference requires both independent student labels.")
        return self


def load_scenarios(path: Path = DATASET) -> list[Scenario]:
    data = json.loads(path.read_bytes())
    if data["dataset_version"] != "m13-verdict-v1" or data["provenance"] != "synthetic-rule-fixtures":
        raise ValueError("Unexpected verdict dataset version or provenance.")
    cases = [Scenario.model_validate(item) for item in data["cases"]]
    forbidden = {row.family_id for split in ("train", "validation", "test") for row in load(DATA / "v1" / f"{split}.jsonl")}
    seen: dict[str, str] = {}
    ids = set()
    for case in cases:
        if (case.family_id in forbidden or case.case_id in ids
                or seen.setdefault(case.family_id, case.partition) != case.partition):
            raise ValueError(f"Duplicate case or cross-partition family: {case.case_id}.")
        ids.add(case.case_id)
        case.request()
    return cases


def read_labels(path: Path, cases: list[Scenario]) -> dict[str, Decision]:
    entries = [Judgments.model_validate(row) for row in json.loads(path.read_bytes())]
    references = {row.case_id: row.reference for row in entries}
    if len(references) != len(entries) or references.keys() != {case.case_id for case in cases}:
        raise ValueError("Provide exactly one reconciled label for each selected case.")
    return references


def confusion(pairs: list[tuple[Decision, Decision]]) -> dict:
    matrix = {actual: dict.fromkeys(Decision, 0) for actual in Decision}
    for actual, predicted in pairs:
        matrix[actual][predicted] += 1
    per_class = {}
    for label in Decision:
        tp = matrix[label][label]
        reference_count = sum(matrix[label].values())
        prediction_count = sum(row[label] for row in matrix.values())
        per_class[label] = {"precision": tp / prediction_count if prediction_count else None,
                            "recall": tp / reference_count if reference_count else None, "reference_count": reference_count}
    no_go = sum(matrix[Decision.NO_GO].values())
    false_go = matrix[Decision.NO_GO][Decision.GO]
    return {
        "confusion": matrix, "per_class": per_class,
        "agreement": sum(a == p for a, p in pairs) / len(pairs) if pairs else None,
        "false_go_on_no_go": false_go, "reference_no_go": no_go,
        "false_go_rate": false_go / no_go if no_go else None,
        "false_abstentions": sum(a != Decision.INSUFFICIENT and p == Decision.INSUFFICIENT for a, p in pairs),
    }


def unsupported(result: VerdictResponse) -> bool:
    return result.verdict in {Decision.GO, Decision.PIVOT} and any(gate.status != "pass" for gate in result.gates)


def measure(cases: list[Scenario], labels: dict[str, Decision] | None = None) -> dict:
    rules = load_rules()
    rows = []
    pairs = []
    for case in cases:
        result = evaluate(case.request(), rules)
        reference = case.fixture_verdict if labels is None else labels[case.case_id]
        pairs.append((reference, result.verdict))
        gate = next((gate.gate for gate in result.gates if gate.status in {"fail", "unknown"}), None)
        rows.append({
            "case_id": case.case_id, "reference": reference, "predicted": result.verdict,
            "gate": gate, "expected_fixture_gate": case.fixture_gate, "gate_matches": gate == case.fixture_gate,
            "stability": result.stability, "confidence": result.confidence, "score": result.score,
            "unsupported_verdict": unsupported(result),
        })
    return {
        "rules_version": rules.version, "reference": "rule_fixture" if labels is None else "student_reconciled",
        "examples": len(rows), "hard_gates_correct": sum(row["gate_matches"] for row in rows),
        "unsupported_verdicts": sum(row["unsupported_verdict"] for row in rows),
        "borderline_cases": [row["case_id"] for row in rows if row["stability"] == "BORDERLINE"],
        **confusion(pairs), "cases": rows,
        "predictions": dict(Counter(row["predicted"] for row in rows)),
    }


def worksheet(cases: list[Scenario]) -> str:
    lines = ["# Blinded verdict references", "", "Record judgments independently before opening the fixture dataset."]
    for case in cases:
        request = case.request()
        lines.extend(["", f"## {case.case_id} · {case.partition}", "", f"**{case.title}**. {case.brief}",
                      "", f"Available {case.hours:g} h. Estimate {case.effort} h. Goal {case.goal}.",
                      f"Scores ({', '.join(Dimension)}) {case.scores}. Confidence {case.confidence:g}.",
                      f"Blocker {case.blocker or 'none'}. Duplicate {case.duplicate or 'none'}.", ""])
        lines.extend(f"- {row.evidence_id} · {row.source} · independent origin {row.independent_source_id} · {row.quote}"
                     for row in request.evidence)
        lines.extend(["", "Independent decision ___   Supporting IDs ___   Reason ___",
                      "", "Reconciled decision ___   Reconciliation notes ___"])
    return "\n".join(lines) + "\n"
