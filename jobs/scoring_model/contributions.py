"""Check attributed M10 contributions against each other and the pinned families."""

import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import model_validator

from jobs.evaluation.verdict import load_scenarios as load_verdict_assessments
from jobs.scoring_model.artifacts import sha256
from jobs.scoring_model.corpus_provenance import (
    CorpusManifest,
    load_snapshot,
    verify_corpus_evidence,
)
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
    label_provenance: Literal["student_authored", "ai_assisted_student_judgment", "ai_generated"] = "student_authored"
    author: Literal["Irtaza Abid", "Nafay Hassan"]

    @model_validator(mode="after")
    def label_matches_provenance(self) -> "Contribution":
        expected = "codex-rubric-draft" if self.label_provenance == "ai_generated" else "student-rubric-label"
        if self.target.model != expected:
            raise ValueError("Label model does not match its declared provenance.")
        return self


def audit(
    files: dict[str, Path | None], root: Path = DATA, *, corpus_snapshot: Path | None = None,
    snapshot_sha256: str | None = None, corpus_manifest: Path | None = None, allow_partial: bool = False,
) -> dict:
    candidates = [row for split in ("train", "validation", "test") for row in load(root / "v1" / f"{split}.jsonl")]
    verdict = scenarios(root / "verdict-families-v1.txt")
    signatures = {item.family: f"{item.audience} {item.feature} {item.extra}" for item in verdict}
    # Both the verdict-tuning and final-evaluation ideas must remain outside
    # scoring training, including when their IDs differ from the older seed set.
    for item in load_verdict_assessments(root.parent / "evaluation" / "verdict-v1.json"):
        signatures[item.family_id] = f"{item.title} {item.brief}"
    for candidate in candidates:
        idea = candidate.task.idea
        signatures[candidate.family_id] = " ".join((idea.audience, *idea.core_features, *idea.differentiators))
    occupied = set(signatures)
    ids = {row.example_id for row in candidates}
    family_author: dict[str, str] = {}
    receipt = {}
    corpus = None
    manifest = None
    for author, path in files.items():
        if path is None:
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        rows = [Contribution.model_validate_json(line) for line in lines if line.strip()]
        slots = set()
        if len(rows) != 150 and not (allow_partial and 1 <= len(rows) < 150):
            raise ValueError(f"{author} must contribute 150 examples; received {len(rows)}.")
        for row in rows:
            idea = row.task.idea
            expected_model = "codex-rubric-draft" if row.label_provenance == "ai_generated" else "student-rubric-label"
            if row.author != author or row.target.model != expected_model:
                raise ValueError(f"Incorrect authorship metadata for {row.example_id}.")
            if row.example_id in ids or row.family_id in occupied:
                raise ValueError(f"Example or family overlaps a pinned partition: {row.example_id}.")
            if family_author.setdefault(row.family_id, author) != author:
                raise ValueError(f"The same family was submitted by both students: {row.family_id}.")
            if row.evidence_provenance == "synthetic_scenario":
                if any(item.url.host != "evidence.example" for item in row.task.evidence):
                    raise ValueError(f"Use synthetic evidence URLs for {row.example_id}.")
            else:
                if not corpus_snapshot or not snapshot_sha256 or not corpus_manifest:
                    raise ValueError("Corpus evidence requires a pinned snapshot and trusted M6 evidence manifest.")
                if corpus is None:
                    corpus = load_snapshot(corpus_snapshot, snapshot_sha256)
                    manifest = CorpusManifest.model_validate_json(corpus_manifest.read_text(encoding="utf-8-sig"))
                assert manifest is not None
                verify_corpus_evidence(row.task.evidence, row.task.index_revision, corpus, manifest)
            signature = " ".join((idea.audience, *idea.core_features, *idea.differentiators))
            if signatures.setdefault(row.family_id, signature) != signature:
                raise ValueError(f"Family description changed within {row.family_id}.")
            slot = row.family_id, row.task.dimension
            if slot in slots:
                raise ValueError(f"Repeated dimension within {row.family_id}.")
            slots.add(slot)
            ids.add(row.example_id)
        receipt[author] = {
            "examples": len(rows), "sha256": sha256(path), "review_status": "unreviewed",
            "complete": len(rows) == 150,
            "completion_scope": "record_count_only", "quality_approved": False,
            "corpus_examples": sum(row.evidence_provenance == "corpus_snapshot" for row in rows),
            "ai_assisted_examples": sum(row.label_provenance == "ai_assisted_student_judgment" for row in rows),
            "ai_generated_examples": sum(row.label_provenance == "ai_generated" for row in rows),
        }
        if any(row.evidence_provenance == "corpus_snapshot" for row in rows):
            assert manifest is not None and corpus_manifest is not None and snapshot_sha256 is not None
            receipt[author]["corpus_snapshot_sha256"] = snapshot_sha256.lower()
            receipt[author]["corpus_manifest_sha256"] = sha256(corpus_manifest)
            receipt[author]["corpus_index_revision"] = manifest.index_revision
    check_similarity(signatures)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--irtaza", type=Path)
    parser.add_argument("--nafay", type=Path)
    parser.add_argument("--corpus-snapshot", type=Path)
    parser.add_argument("--snapshot-sha256")
    parser.add_argument("--corpus-manifest", type=Path, help="Trusted M6 citation export pinned to one revision.")
    parser.add_argument("--allow-partial", action="store_true", help="Validate 1-149 entries as incomplete progress.")
    args = parser.parse_args()
    if args.irtaza is None and args.nafay is None:
        parser.error("Supply at least one attributed contribution JSONL file.")
    print(json.dumps(audit(
        {"Irtaza Abid": args.irtaza, "Nafay Hassan": args.nafay}, corpus_snapshot=args.corpus_snapshot,
        snapshot_sha256=args.snapshot_sha256, corpus_manifest=args.corpus_manifest, allow_partial=args.allow_partial,
    ), indent=2))


if __name__ == "__main__":
    main()
