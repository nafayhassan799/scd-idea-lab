# Scoring candidate dataset

`m10-candidates-v1` contains 420 Codex-assisted rubric candidates generated from 70 synthetic idea families. The 300-example training split meets the assignment minimum and keeps 60 validation and 60 held-out examples separate. Each split covers all six dimensions, all integer anchors 0–5 and abstentions. The labels come from rubric-specific constructed scenarios. They are separate from M9's deterministic outputs. Every quote uses a synthetic `evidence.example` record. The source text from the live M6 corpus, student account data, and credentials are excluded.

| Partition | Families | Examples | Purpose |
| --- | ---: | ---: | --- |
| Training | 50 | 300 | QLoRA token-level instruction tuning |
| Validation | 10 | 60 | Monitor loss and choose training settings |
| Model test | 10 | 60 | Held-out model comparison and human hand checks |
| Separate verdict tuning | 6 | 6 | Unlabelled starter scenarios for separate student verdict judgments |

[Manifest](../data/m10/v1/manifest.json) records dataset version, rubric version, deterministic seed `20261205` and SHA-256 for each partition. Run `python -m jobs.scoring_model.dataset` to regenerate. The checks enforce family-disjoint partitions, exact coverage, unique IDs, schema and cited ID validity. They flag family pairs with at least 0.78 Jaccard overlap over normalized audience, core and distinctive-feature terms. Lexical checks catch obvious near duplicates. Students should still look for paraphrases that refer to the same underlying idea.

Each row contains its example and family IDs, split, full typed scoring task, expected `BackendDecision`, provenance, and explicit `unreviewed` state. Some cases include cross-platform duplicate evidence, contradicted claims, insufficient qualifying material, and synthetic text that attempts to issue scoring instructions. The training prompt deliberately excludes labels and deterministic score suggestions. Candidate worked examples use `m9-validation-v1` with the same scoring meanings. The Phase 5 rubric additions explain confidence, evidence and counterevidence and preserve this rubric version.

## Independent hand check

Open the [60-case worksheet](../data/m10/v1/review.md) before looking at `test.jsonl`. Irtaza and Nafay each have 30 assigned cases. The worksheet hides the candidate answers. Record the rubric anchor or abstention, confidence, supporting IDs, corrections, name and date. After both students submit their checks, reconcile disputed examples and create a separately versioned reference file. Keep its evidence and identifiers pinned. The current hand-checked count is **0**.

## Independently authored examples

Irtaza and Nafay each still need to author 150 examples. Create `irtaza.jsonl` and `nafay.jsonl` in a separate working directory. Use the candidate records as a shape reference and write new scenarios, synthetic `evidence.example` passages, and rubric judgments. Give each scenario a new `family_id` that also matches `task.idea_id` and `task.idea.idea_id`. Use a unique example ID and at most one record per dimension in each family. Keep the profile anonymous as `synthetic-student`. Set `dataset_version` to `m10-student-contributions-v1`, `split` to `train`, `label_provenance` to `student_authored`, `target.model` to `student-rubric-label`, and record the contributor in `author`. Keep `review_status` at `unreviewed` until there is an actual review.

```powershell
python -m jobs.scoring_model.contributions --irtaza irtaza.jsonl --nafay nafay.jsonl
```

Pass either file to check an individual submission and both files before combining. The command checks 150 records per student, author metadata, structured response and evidence references, and overlap with candidate families, the verdict partition and the other student's submission. Save its count and SHA-256 receipt with the reviewed sources. After adjudication, publish the combined data in a new dataset version and keep the independently checked evaluation family IDs excluded from future training. The Phase 5 pilot keeps its original candidate dataset and pinned outputs.
