"""Record hashes of the versioned rubric, prompt and verdict policy used by M13."""

import hashlib
from pathlib import Path

from contracts.verdict import Dimension
from jobs.scoring_model.artifacts import ROOT
from jobs.scoring_model.prompts import PROMPT_VERSIONS, rubrics
from services.verdict.rules import DEFAULT_RULES_PATH, load_rules


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def registry() -> dict:
    directory = ROOT / "rubrics" / "m9"
    specifications = rubrics(directory)
    return {
        "registry_version": "m13-policy-registry-v1",
        "rubrics": {
            dimension.value: {"version": specifications[dimension]["version"],
                              "sha256": digest(directory / f"{dimension.value}.yaml")}
            for dimension in Dimension
        },
        "scoring_prompt_versions": list(PROMPT_VERSIONS),
        "verdict_policy": {"version": load_rules().version, "sha256": digest(DEFAULT_RULES_PATH)},
    }
