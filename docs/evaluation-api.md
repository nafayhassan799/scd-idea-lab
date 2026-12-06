# M13 evaluation and trace reports

Run the fixture suite from the repository root. The existing M6 evaluator writes only to the dedicated `kb_eval` database. The fixture suite reads that report, exercises deterministic M9 and M11, and runs the recorded behavior cases.

```powershell
python -m jobs.ingestion.evaluate --gate | Set-Content -Encoding ASCII retrieval.json
python -m jobs.evaluation fixture --retrieval-report retrieval.json --output .idea-lab-data/evaluation/fixture
```

Without a retrieval report the fixture Job still evaluates the other gates and marks retrieval pending. A failed executed gate exits 1 and writes the report. Invalid inputs fail before producing an acceptance report. The disposable verification changes one rule expectation and demonstrates the gate detecting an incorrect GO. It never changes the committed fixture or corpus.

| Gate class | Meaning |
| --- | --- |
| Deterministic CI | Pinned synthetic retrieval nDCG and citation integrity, M9 scored/abstained contract, M11 rule fixtures, and recorded behavior |
| Preliminary | Unreviewed M10 candidate labels, score coverage and model contract metrics |
| Academic | Independent student retrieval and scoring references, reconciled final verdict labels and a configured hosted comparison |
| Live | Authenticated M6 citation readback, revision-stable corpus capture and running service verification |

The M11 dataset has 18 labelled **rule fixtures** in six tuning and twelve final cases. These cover clear decisions, low confidence, borderline sensitivity, thin or single-platform evidence, excessive effort, policy blockers, duplicates and different profiles for the same family. Final cases remain locked out of tuning. The human input is a separate JSON array with `case_id`, `independent` (both `irtaza` and `nafay`), `reference`, and `reconciliation`. Every case in the selected final partition must appear exactly once. The engine, rubric, verdict rules and thresholds are retained. There is no modified configuration comparison before actual student labels and a joint integration decision.

The report includes agreement, a confusion matrix with reference rows and predicted columns, per-class precision and recall, GO on reference NO-GO with its denominator, false insufficient-evidence outcomes, hard gate correctness and unsupported GO/PIVOT. A class without predictions or references receives null precision or recall. Fixture agreement measures conformance to the declared rules. It gives no estimate of human agreement.

Full mode runs the two real query submissions against the named M6 endpoint, reads an independently reviewed scoring report, and compares M11 against the reconciled final labels. Exact references and commands are in the [student evaluation checklist](student-evaluation.md).

```powershell
python -m jobs.evaluation full --retrieval-input irtaza.json nafay.json --verdict-reviews verdict-reviewed.json --scoring-reviews scoring-hand-checks.json --scoring-report scoring-reviewed.json --output .idea-lab-data/evaluation/full
```

Supply the same completed scoring review file used to generate the report. Full mode validates the assigned reviews and binds the report to the reviewed file checksum, pinned test split, and exact case IDs. For a separately authorized hosted comparison, supply `--hosted-ledger <m5-snapshot.sqlite3> --hosted-traces <m5-traces.jsonl>`. The report's `models.hosted` entry must contain a supported `prompt_version` and 60 `measurements` with `example_id`, `scope`, and `request_id`. The verifier reconstructs each request, checks the approval, fingerprint, successful attempt and measured usage, and recomputes comparison metrics from the stored responses. Use a trusted SQLite backup and corresponding raw M5 traces. The verifier reads these exports locally. Missing or inconsistent evidence leaves the hosted gate pending.
python -m jobs.evaluation full --retrieval-input irtaza.json nafay.json --verdict-reviews verdict-reviewed.json --scoring-report scoring-reviewed.json --scoring-reviews student-reviews.json --output .idea-lab-data/evaluation/full
```

The academic scoring-reference gate rechecks the pinned test dataset, all 60 distinct held-out IDs, the actual review file's SHA-256, assigned reviewers, labels and citations. Missing or invalid reference material is pending. For a separately authorized hosted comparison, supply `--hosted-ledger <trusted-m5-snapshot.sqlite3> --hosted-traces <trusted-m5-traces.jsonl>`. The report's `models.hosted` entry must identify a supported `prompt_version` and contain 60 `measurements` with `example_id`, `scope` and `request_id`. The verifier reconstructs each M5 request, checks its fingerprint, approved budget, completed ledger entry, trace timestamp and token/cost fields, and recomputes scoring metrics from the actual returned text. It never calls a provider. Use a consistent SQLite backup of the real M5 database and the corresponding raw producer traces; treat these exports as sensitive. File-based evidence relies on the operator supplying authentic, untampered exports and is not a cryptographic identity guarantee. Empty, missing or inconsistent evidence remains pending. Neither requirement changes the deterministic fixture gate. Unit tests use explicitly controlled synthetic ledger fixtures, not student reviews or real hosted calls.

Real retrieval judges canonical card IDs. The API checks the cited evidence resolver against the same pinned corpus and rejects a revision mismatch. It reports precision@5, recall@5, MRR@5, nDCG@5, citation integrity, source diversity, independent origins, cache usage and median search request latency separately for keyword, vector and hybrid retrieval. Run `validate-retrieval` on both inputs before calling M6. Judgments must include a positive match and record why each pooled card is relevant or irrelevant. Preserve the frozen live comparison reports with their query hash and revision. The 20-query synthetic fixture remains independently gated.

## Recorded behavior and producer ingestion

The fixture harness runs existing production handlers against controlled observations. It checks tool selection, excessive and unauthorized budget requests, approval required/granted, source timeout, empty and poisoned responses, repeated evidence, invalid M10 output and citations, model identity, timeout, hosted unavailability and partial worker failure. The two orchestrator approval and decline scenarios require the disposable accounts gateway and `--with-approvals`. A configured but skipped case fails that gate. Recorded source and model behavior has zero live provider calls.

`report.json` uses `EvaluationReport` v1, includes the [versioned policy registry](../data/evaluation/policy-registry-v1.json), and writes a separate `trace.jsonl` with a typed `ProducerTrace`. A collector can project JSON lines from M4, M5, M6i, M6, M7, M9, M10 and evaluation with the same `scope`, `step_id`, `parent_step` and timestamp. Correlate by scope kind plus scope ID and then by step ID. Leave an unresolved external parent reference intact. Use the narrow projection to exclude request text, prompts, evidence excerpts and credential fields. Model and data versions, latency, retries, cache hits, evidence counts, budget state and actual usage appear only where measured. Use the M5 hosted dispatch trace for incremental cost. The M10 response may repeat the same accounted cost and must be excluded from an aggregate that already counts the M5 dispatch.

```powershell
python -m jobs.evaluation project-traces collected.jsonl --output projected.jsonl
```

Once the orchestrator has applied the application migrations, an operator can publish the projected file using a writable application database connection provided in `AGENTOPS_WRITE_DATABASE_URL`. Only known validation run IDs are linked to student traces. The import deduplicates by run and step ID. The read-only AgenticOps service displays the steps to the run owner and includes measured service latency in that owner's dashboard. Job-scoped events remain in their original reports.

```powershell
python -m jobs.evaluation publish-observations --traces projected.jsonl
python -m jobs.evaluation publish-observations --drift-report drift.json --snapshot snapshot.json
```

A corpus drift publication requires the matching snapshot from a live M6 capture. The dashboard shows the latest published observation time, compared revisions, and severity counts. Keep the detailed drift report with the evaluation artifacts. Publishing is an operator step after capture and can be run again safely.
