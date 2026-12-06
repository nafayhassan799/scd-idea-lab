"""Real corpus contributions must be pinned to both source and M6 evidence."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pydantic import ValidationError

from contracts.verdict import EvidenceItem
from jobs.ingestion.normalize import chunks, normalize
from jobs.scoring_model.contributions import audit
from jobs.scoring_model.corpus_provenance import (
    CorpusManifest,
    load_snapshot,
    verify_corpus_evidence,
)
from jobs.scoring_model.dataset import Example
from tests.test_knowledge import sample
from tests.test_scoring_model import candidate

REVISION = "11111111-2222-3333-4444-555555555555:7"


class CorpusContributionProvenanceTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        record = sample("npm", "student-scheduler")
        normalized = normalize(record)
        assert normalized is not None
        evidence_id, quote = chunks(normalized)[0]
        self.item = EvidenceItem(
            evidence_id=evidence_id, card_id="card-fixture", quote=quote,
            source="npm", independent_source_id="origin-fixture", url=str(normalized.card.url),
        )
        self.path = Path(self.temp.name) / "snapshot.jsonl"
        self.path.write_text(json.dumps({"response": {"sources": [{"records": [
            record.model_dump(mode="json"),
        ]}]}}) + "\n", encoding="utf-8")
        self.digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.manifest = CorpusManifest(index_revision=REVISION, evidence=[self.item])

    def test_snapshot_and_m6_manifest_both_match(self):
        snapshot = load_snapshot(self.path, self.digest)
        verify_corpus_evidence([self.item], REVISION, snapshot, self.manifest)
        for altered in (
            self.item.model_copy(update={"quote": "Altered source text."}),
            self.item.model_copy(update={"card_id": "card-other"}),
            self.item.model_copy(update={"independent_source_id": "other-origin"}),
        ):
            with self.assertRaises(ValueError):
                verify_corpus_evidence([altered], REVISION, snapshot, self.manifest)
        with self.assertRaises(ValueError):
            verify_corpus_evidence([self.item], "11111111-2222-3333-4444-555555555555:8", snapshot, self.manifest)
        with self.assertRaises(ValueError):
            verify_corpus_evidence([], REVISION, snapshot, self.manifest)

    def test_wrong_snapshot_hash_and_duplicate_manifest_fail(self):
        with self.assertRaises(ValueError):
            load_snapshot(self.path, "0" * 64)
        manifest = CorpusManifest(index_revision=REVISION, evidence=[self.item, self.item])
        with self.assertRaises(ValueError):
            verify_corpus_evidence([self.item], REVISION, load_snapshot(self.path, self.digest), manifest)

    def test_candidate_dataset_remains_synthetic(self):
        row = candidate().model_dump(mode="json")
        row["evidence_provenance"] = "corpus_snapshot"
        with self.assertRaises(ValidationError):
            Example.model_validate(row)

    def test_real_contribution_requires_snapshot_and_manifest(self):
        row = candidate().model_dump(mode="json")
        family = "family-new-student-fixture"
        row.update(
            example_id=f"{family}-demand_pain", family_id=family,
            dataset_version="m10-student-contributions-v1", split="train",
            label_provenance="student_authored", evidence_provenance="corpus_snapshot", author="Irtaza Abid",
        )
        row["task"]["idea_id"] = family
        row["task"]["idea"]["idea_id"] = family
        row["task"]["index_revision"] = REVISION
        row["task"]["evidence"] = [self.item.model_dump(mode="json")]
        row["task"]["qualifying_ids"] = [self.item.evidence_id]
        row["target"].update(model="student-rubric-label", evidence_ids=[self.item.evidence_id])
        path = Path(self.temp.name) / "student.jsonl"
        path.write_text((json.dumps(row) + "\n") * 150, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "pinned snapshot and trusted M6"):
            audit({"Irtaza Abid": path})

    def test_verified_real_contributions_produce_provenance_receipt(self):
        template = candidate().model_dump(mode="json")
        entries = []
        for i in range(150):
            row = json.loads(json.dumps(template))
            family = f"family-real-fixture-{i}"
            row.update(
                example_id=f"{family}-demand_pain", family_id=family,
                dataset_version="m10-student-contributions-v1", split="train",
                label_provenance="ai_assisted_student_judgment", evidence_provenance="corpus_snapshot",
                author="Irtaza Abid",
            )
            row["task"]["idea_id"] = family
            row["task"]["idea"]["idea_id"] = family
            row["task"]["index_revision"] = REVISION
            row["task"]["evidence"] = [self.item.model_dump(mode="json")]
            row["task"]["qualifying_ids"] = [self.item.evidence_id]
            row["target"].update(model="student-rubric-label", evidence_ids=[self.item.evidence_id])
            entries.append(json.dumps(row))
        path = Path(self.temp.name) / "student.jsonl"
        path.write_text("\n".join(entries) + "\n", encoding="utf-8")
        manifest = Path(self.temp.name) / "m6-manifest.json"
        # PowerShell exports may include a UTF-8 BOM.
        manifest.write_text(self.manifest.model_dump_json(), encoding="utf-8-sig")
        with (
            patch("jobs.scoring_model.contributions.load", return_value=[]),
            patch("jobs.scoring_model.contributions.scenarios", return_value=[]),
            patch("jobs.scoring_model.contributions.check_similarity"),
        ):
            receipt = audit(
                {"Irtaza Abid": path}, corpus_snapshot=self.path, snapshot_sha256=self.digest,
                corpus_manifest=manifest,
            )["Irtaza Abid"]
            self.assertTrue(receipt["complete"])
            self.assertEqual(receipt["completion_scope"], "record_count_only")
            self.assertFalse(receipt["quality_approved"])
            path.write_text(entries[0] + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must contribute 150"):
                audit({"Irtaza Abid": path})
            partial = audit(
                {"Irtaza Abid": path}, corpus_snapshot=self.path, snapshot_sha256=self.digest,
                corpus_manifest=manifest, allow_partial=True,
            )["Irtaza Abid"]
            self.assertEqual(partial["examples"], 1)
            self.assertFalse(partial["complete"])
        self.assertEqual(receipt["corpus_examples"], 150)
        self.assertEqual(receipt["ai_assisted_examples"], 150)
        self.assertEqual(receipt["corpus_index_revision"], REVISION)
        self.assertEqual(receipt["corpus_snapshot_sha256"], self.digest)

    def test_ai_generated_labels_are_not_student_judgments(self):
        from jobs.scoring_model.contributions import Contribution

        row = candidate().model_dump(mode="json")
        row.update(dataset_version="m10-student-contributions-v1", split="train",
                   label_provenance="ai_generated", author="Irtaza Abid")
        row["target"]["model"] = "codex-rubric-draft"
        self.assertEqual(Contribution.model_validate(row).label_provenance, "ai_generated")
        row["target"]["model"] = "student-rubric-label"
        with self.assertRaises(ValidationError):
            Contribution.model_validate(row)

    def test_verdict_tuning_and_final_families_cannot_enter_training(self):
        from jobs.evaluation.verdict import load_scenarios

        cases = load_scenarios()
        for partition in ("tuning", "final"):
            family = next(case.family_id for case in cases if case.partition == partition)
            row = candidate().model_dump(mode="json")
            row.update(example_id=f"{family}-probe", family_id=family,
                       dataset_version="m10-student-contributions-v1", split="train",
                       label_provenance="student_authored", author="Irtaza Abid")
            row["task"]["idea_id"] = family
            row["task"]["idea"]["idea_id"] = family
            row["target"]["model"] = "student-rubric-label"
            path = Path(self.temp.name) / f"{partition}.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            with self.subTest(partition=partition), self.assertRaisesRegex(ValueError, "overlaps a pinned partition"):
                audit({"Irtaza Abid": path}, allow_partial=True)

    def test_renamed_verdict_scenario_is_flagged_for_similarity(self):
        from jobs.evaluation.verdict import load_scenarios

        case = next(item for item in load_scenarios() if item.partition == "final")
        family = "family-renamed-verdict-test"
        row = candidate().model_dump(mode="json")
        row.update(example_id=f"{family}-probe", family_id=family,
                   dataset_version="m10-student-contributions-v1", split="train",
                   label_provenance="student_authored", author="Irtaza Abid")
        row["task"]["idea_id"] = family
        idea = row["task"]["idea"]
        idea["idea_id"] = family
        idea["audience"] = case.title
        idea["core_features"] = [case.brief]
        idea["differentiators"] = []
        row["target"]["model"] = "student-rubric-label"
        path = Path(self.temp.name) / "renamed-verdict.jsonl"
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Near duplicate idea families"):
            audit({"Irtaza Abid": path}, allow_partial=True)
