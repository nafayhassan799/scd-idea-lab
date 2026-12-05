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

Each student still needs to author 150 examples. Use unclaimed new scenario family IDs, the same fields and rubric schema, and a dedicated source file per student. Keep the human contributor, label provenance and review status explicit. Validate each contribution before merging. Run the family and duplicate checks against the existing dataset and verdict set, then allocate whole new families by phase and regenerate the manifests. Preserve the independently checked test set and its model outputs outside future training. Neither review assignments nor synthetic labels establish individual human authorship.
