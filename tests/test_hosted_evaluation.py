"""Controlled ledger fixtures test provenance checks; these are not hosted calls."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from contracts.inference import HostedResponse
from contracts.scouting import Scope
from jobs.evaluation.__main__ import read_scoring_report
from jobs.evaluation.hosted import verify_hosted
from jobs.scoring_model.artifacts import sha256
from jobs.scoring_model.human import template
from jobs.scoring_model.prompts import (
    NUMERIC_PROMPT_VERSION,
    messages,
    rubrics,
    target_text,
)
from jobs.scoring_model.train import check_split
from services.scoring_model.service import hosted_request

DATASET = Path(__file__).resolve().parents[1] / "data" / "m10" / "v1"


class HostedEvidenceTests(TestCase):
    def test_controlled_complete_ledger_and_malformed_evidence(self):
        rows = check_split(DATASET, "test")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reviews, ledger, traces = root / "reviews.json", root / "ledger.db", root / "traces.jsonl"
            labels = template(rows)
            for label, row in zip(labels, rows, strict=True):
                label.update(score=row.target.score, confidence=row.target.confidence,
                             evidence_ids=row.target.evidence_ids, notes="Controlled test label")
            reviews.write_text(json.dumps(labels), encoding="utf-8")
            samples, lines, specs = [], [], rubrics()
            with closing(sqlite3.connect(ledger)) as db:
                db.executescript("""
                    CREATE TABLE budgets(kind TEXT,id TEXT,approval_id TEXT);
                    CREATE TABLE inference_budget(kind TEXT,id TEXT,approval TEXT);
                    CREATE TABLE inference_attempt(kind TEXT,id TEXT,request TEXT,fingerprint TEXT,
                        tokens INTEGER,micros INTEGER,created REAL,state TEXT,result TEXT);
                """)
                for index, row in enumerate(rows):
                    scope = Scope(kind="job", id=f"controlled-{index}")
                    task = row.task.model_copy(update={"scope": scope})
                    req = hosted_request(task, messages(task, specs[task.dimension], version=NUMERIC_PROMPT_VERSION))
                    fingerprint = hashlib.sha256(req.model_dump_json(exclude={"parent_step"}).encode()).hexdigest()
                    reply = HostedResponse(text=target_text(row.target), input_tokens=100, output_tokens=20,
                                           accounted_usd_micros=2)
                    db.execute("INSERT INTO budgets VALUES(?,?,?)", (scope.kind, scope.id, "test-approval"))
                    db.execute("INSERT INTO inference_budget VALUES(?,?,?)", (scope.kind, scope.id, "test-approval"))
                    db.execute("INSERT INTO inference_attempt VALUES(?,?,?,?,?,?,?,?,?)", (
                        scope.kind, scope.id, req.request_id, fingerprint, 120, 2, 1767225600, "succeeded", reply.model_dump_json(),
                    ))
                    samples.append({"example_id": row.example_id, "scope": scope.model_dump(),
                                    "request_id": req.request_id})
                    lines.append({"scope": scope.model_dump(), "request_id": req.request_id, "agent": "tools",
                                  "tool": "hosted_inference", "status": "succeeded", "cache_hit": False,
                                  "budget_status": "reserved", "model": reply.model, "tokens_in": 100,
                                  "tokens_out": 20, "accounted_usd_micros": 2, "latency_ms": 12,
                                  "ts": "2026-01-01T00:00:01+00:00"})
                db.commit()
            cached = {**lines[0], "cache_hit": True, "tokens_in": None, "tokens_out": None}
            traces.write_text(''.join(json.dumps(line) + '\n' for line in [*lines, cached]), encoding="utf-8")
            split_hash = sha256(DATASET / "test.jsonl")
            report = {
                "reference": "student_checked_heldout", "split": "test",
                "review_sha256": sha256(reviews), "test_sha256": split_hash, "split_sha256": split_hash,
                "selected_ids": [row.example_id for row in rows],
                "models": {
                    "baseline": {"examples": len(rows)},
                    "hosted": {"prompt_version": NUMERIC_PROMPT_VERSION, "measurements": samples, "examples": 1},
                },
            }
            report_path = root / "report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = verify_hosted(report, DATASET, reviews, ledger, traces)
            self.assertEqual((result["examples"], result["accounted_usd_micros"]), (60, 120))
            scoring, passed = read_scoring_report(report_path, reviews, ledger, traces)
            self.assertTrue(passed)
            self.assertEqual(scoring["models"]["hosted"], result)
            samples[-1] = samples[0]
            with self.assertRaises(ValueError):
                verify_hosted(report, DATASET, reviews, ledger, traces)
            samples[-1] = {"example_id": rows[-1].example_id, "scope": lines[-1]["scope"],
                           "request_id": lines[-1]["request_id"]}
            with closing(sqlite3.connect(ledger)) as db:
                db.execute("UPDATE inference_budget SET approval='unapproved' WHERE id='controlled-0'")
                db.commit()
            with self.assertRaises(ValueError):
                verify_hosted(report, DATASET, reviews, ledger, traces)
            scoring, passed = read_scoring_report(report_path, reviews, ledger, traces)
            self.assertFalse(passed)
            self.assertNotIn("hosted", scoring["models"])
            with closing(sqlite3.connect(ledger)) as db:
                db.execute("UPDATE inference_budget SET approval='test-approval' WHERE id='controlled-0'")
                db.execute("UPDATE inference_attempt SET fingerprint='forged' WHERE id='controlled-0'")
                db.commit()
            with self.assertRaises(ValueError):
                verify_hosted(report, DATASET, reviews, ledger, traces)
            # Restore a valid ledger before checking trace-specific failures.
            scope = Scope.model_validate(samples[0]["scope"])
            task = rows[0].task.model_copy(update={"scope": scope})
            req = hosted_request(task, messages(task, specs[task.dimension], version=NUMERIC_PROMPT_VERSION))
            fingerprint = hashlib.sha256(req.model_dump_json(exclude={"parent_step"}).encode()).hexdigest()
            with closing(sqlite3.connect(ledger)) as db:
                db.execute("UPDATE inference_attempt SET fingerprint=? WHERE id='controlled-0'", (fingerprint,))
                db.commit()
            lines[0]["tokens_out"] = 21
            traces.write_text(''.join(json.dumps(line) + '\n' for line in lines), encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_hosted(report, DATASET, reviews, ledger, traces)
            traces.write_text('', encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_hosted(report, DATASET, reviews, ledger, traces)
