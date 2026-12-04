from fractions import Fraction
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from contracts.verdict import (
    Confidence,
    Contract,
    Dimension,
    Goal,
    NonEmpty,
    Score,
    WeightedScore,
)

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / "config" / "verdict-rules.json"


class VerdictRules(Contract):
    version: NonEmpty
    weights: dict[Goal, dict[Dimension, WeightedScore]]
    t_go: WeightedScore
    t_no: WeightedScore
    floor: Score
    confidence_minimum: Confidence
    weight_change: Annotated[float, Field(gt=0, lt=1)]
    score_change: Annotated[float, Field(gt=0, le=5)]

    @model_validator(mode="after")
    def validate_rules(self) -> "VerdictRules":
        if self.t_no >= self.t_go:
            raise ValueError("The NO-GO threshold must be lower than the GO threshold.")
        if set(self.weights) != set(Goal):
            raise ValueError("Weights must include all three goals.")
        for weights in self.weights.values():
            if set(weights) != set(Dimension):
                raise ValueError("Each goal must assign all six weights.")
            if any(weight <= 0 for weight in weights.values()):
                raise ValueError("Weights must be positive.")
            if sum(Fraction(str(weight)) for weight in weights.values()) != 100:
                raise ValueError("Weights for each goal must total 100.")
            if max(weights.values()) * (1 + self.weight_change) >= 100:
                raise ValueError("Weight changes must leave room for the other dimensions.")
        return self


def load_rules(path: Path = DEFAULT_RULES_PATH) -> VerdictRules:
    return VerdictRules.model_validate_json(path.read_text(encoding="utf-8"))
