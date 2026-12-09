"""Check corpus-v2 scoring evidence against the same parser used by M10."""
import json
from unittest import TestCase

from contracts.verdict import Dimension
from jobs.evaluation.corpus_v2 import case_scope, verified_prediction


class CorpusOutputTests(TestCase):
    def test_raw_generation_and_saved_prediction_must_agree(self):
        dimension = Dimension.DEMAND
        version = "m9-validation-v1"
        messages = [
            {"role": "system", "content": f"Score only {dimension.value} using {version}."},
            {"role": "user", "content": json.dumps({
                "evidence": [{"evidence_id": "allowed"}, {"evidence_id": "excluded"}],
                "qualifying_ids": ["allowed"],
            })},
            {"role": "assistant", "content": "{}"},
        ]
        scope = case_scope(messages, dimension, version)
        model = "local-test-model"
        output = {"dimension": dimension.value, "rubric_version": version, "score": 2,
                  "confidence": 0.6, "reason": "One qualifying source.", "evidence_ids": ["allowed"]}
        stored = {**output, "schema_version": "1", "model": model}
        base = {"json_valid": True, "raw": json.dumps(output), "prediction": stored}
        self.assertEqual(verified_prediction(base, scope, model).score, 2)
        self.assertIsNone(verified_prediction({"raw": None, "json_valid": False, "prediction": None}, scope, model))
        for name, changes in (
            ("malformed raw", {"raw": "not JSON"}),
            ("wrong rubric", {"raw": json.dumps({**output, "rubric_version": "wrong"})}),
            ("inadmissible citation", {"raw": json.dumps({**output, "evidence_ids": ["excluded"]})}),
            ("stored score differs", {"prediction": {**stored, "score": 4}}),
            ("valid output omitted", {"prediction": None}),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                verified_prediction({**base, **changes}, scope, model)
