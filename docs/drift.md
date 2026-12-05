# Post-ingestion drift

Capture snapshots through the read-only M6 analytics credential. M7 is optional and uses its separate read token. No refresh, ingestion, search collection or external provider call is required. Capture bounds the export at 6,000 records and 100 seconds, checks the manifest and pagination, then verifies that the revision still matches. The M7 metrics are included only when they describe the same index. If M7 rejects stale state, the snapshot omits its observations.

```powershell
python -m jobs.evaluation capture --run-id ingestion-42-drift --parent-step ingestion-42 --output .idea-lab-data/evaluation/after-ingestion --baseline data/evaluation/live-baseline-v1.json
python -m jobs.evaluation drift --baseline data/evaluation/drift-baseline-v1.json --current data/evaluation/drift-shift-v1.json --output .idea-lab-data/evaluation/drift-fixture
```

Set `EVAL_KB_URL=http://kb:8000` and `KB_ANALYTICS_TOKEN` in the internal workload. Set `EVAL_TRENDS_URL=http://trends:8000` and `TRENDS_API_TOKEN` to include M7. `capture` can ingest versioned `--retrieval-report`, `--scoring-report` and `--scoring-cases`, and `--verdict-report` from its corresponding evaluation run. Retrieval observations must match the captured index. Independent reference hashes and exact case IDs bind model quality to its cohort. Compare the same verdict cases, model-reference cohorts and M7 observation windows. A change of model or rubric remains visible in the report metadata.

## Policy m13-drift-policy-v1

| Observation | Formula and minimum | Warning / critical |
| --- | --- | --- |
| New, removed, changed cards | Set difference on canonical IDs and changes to a SHA-256 of their sorted exported records. Excludes fetched timestamps and embeddings. | Report exact counts |
| Corpus size and niche/gap counts | Relative change against a nonzero reference count; at least 20 reference observations for a severity claim | 20% / 50% absolute relative change |
| Source freshness and outages | Stale or unavailable source status, or successful fetch at least 24 h before capture | warning |
| Sources, niches, trends, scores and verdict mix | Total variation `0.5 × sum(abs(p_after - p_before))`; 30 observations in both cohorts, 12 for the 14-niche trend classification series | 0.15 / 0.30 |
| Duplicate rate, dates present, retrieval quality, abstention, validity, citation support | Absolute change in a proportion or quality score with at least 30 observations in both matching cohorts | 0.10 / 0.25 |
| Latency or observed cost | Relative change against a positive baseline, at least 30 observations in both matching cohorts | 25% / 50% |

The duplicate proxy is `(memberships - canonical cards) / memberships`. A changed-card fingerprint covers only the exported projection and citations. Retrieval quality includes per-mode ranking and citation metrics. Score distribution includes integer buckets, abstention and invalid outputs. The scoring citation-support rate uses counted reference-supporting citations among predicted scored citations. Absence of scores means citation support remains unobserved. Cost uses observed runs, and a zero relative baseline or missing observation stays unknown. Severity describes a review trigger and does not imply significance or cause.

Match classifications by taxonomy, algorithm and UTC month. M7 independently filters incomplete or noncomparable source windows. Use the completeness counts and coverage when interpreting reports. A collection shift can result from source coverage, revisions, outages, duplicates or a refreshed taxonomy. Do not infer market change from drift alone.

The live baseline captured 2,180 canonical cards from 2,491 source memberships. It retained 1,639 assigned cards, 541 unassigned and 64 ambiguous. All 14 niches were insufficient for trend inference and none had a supported recurring pain or candidate gap. Two read-only observations at the same revision had zero changed, added or removed cards. The earlier scheduler validation had ten independent sources on just one platform and M11 rejected it at the evidence gate. [Evidence collection follow-up #18](https://github.com/nafayhassan799/scd-idea-lab/issues/18)

The controlled comparison exercises known new/removed/changed cards, stale and unavailable sources, niche and verdict mix, schema validity, rate and latency changes, and suppression on an eight-observation citation cohort. Report files include both index revisions, timestamps, policy, baseline and run IDs, available model/rubric versions, denominators, explanations and follow-up.
