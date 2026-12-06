"""Check independently authored M10 examples against each other and the pinned families."""

import argparse
import json
from pathlib import Path
from typing import Literal

from jobs.scoring_model.artifacts import sha256
from jobs.scoring_model.dataset import (
    DATA,
    ScoringExample,
    check_similarity,
    load,
    scenarios,
)


class Contribution(ScoringExample):
    dataset_version: Literal["m10-student-contributions-v1"] = "m10-student-contributions-v1"
    split: Literal["train"] = "train"
    label_provenance: Literal["student_authored"] = "student_authored"
    author: Literal["Irtaza Abid", "Nafay Hassan"]


def audit(files: dict[str, Path | None], root: Path = DATA) -> dict:
    candidates = [row for split in ("train", "validation", "test") for row in load(root / "v1" / f"{split}.jsonl")]
    verdict = scenarios(root / "verdict-families-v1.txt")
    signatures = {item.family: f"{item.audience} {item.feature} {item.extra}" for item in verdict}
    for candidate in candidates:
        idea = candidate.task.idea
        signatures[candidate.family_id] = " ".join((idea.audience, *idea.core_features, *idea.differentiators))
    occupied = set(signatures)
    ids = {row.example_id for row in candidates}
    family_author: dict[str, str] = {}
    receipt = {}
    for author, path in files.items():
        if path is None:
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        rows = [Contribution.model_validate_json(line) for line in lines if line.strip()]
        slots = set()
        if len(rows) != 150:
            raise ValueError(f"{author} must contribute 150 examples; received {len(rows)}.")
        for row in rows:
            idea = row.task.idea
            if row.author != author or row.target.model != "student-rubric-label":
                raise ValueError(f"Incorrect authorship metadata for {row.example_id}.")
            if row.example_id in ids or row.family_id in occupied:
                raise ValueError(f"Example or family overlaps a pinned partition: {row.example_id}.")
            if family_author.setdefault(row.family_id, author) != author:
                raise ValueError(f"The same family was submitted by both students: {row.family_id}.")
            if any(item.url.host != "evidence.example" for item in row.task.evidence):
                raise ValueError(f"Use synthetic evidence URLs for {row.example_id}.")
            signature = " ".join((idea.audience, *idea.core_features, *idea.differentiators))
            if signatures.setdefault(row.family_id, signature) != signature:
                raise ValueError(f"Family description changed within {row.family_id}.")
            slot = row.family_id, row.task.dimension
            if slot in slots:
                raise ValueError(f"Repeated dimension within {row.family_id}.")
            slots.add(slot)
            ids.add(row.example_id)
        receipt[author] = {"examples": len(rows), "sha256": sha256(path), "review_status": "unreviewed"}
    check_similarity(signatures)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--irtaza", type=Path)
    parser.add_argument("--nafay", type=Path)
    args = parser.parse_args()
    if args.irtaza is None and args.nafay is None:
        parser.error("Supply at least one independently authored JSONL file.")
    print(json.dumps(audit({"Irtaza Abid": args.irtaza, "Nafay Hassan": args.nafay}), indent=2))


if __name__ == "__main__":
    main()
