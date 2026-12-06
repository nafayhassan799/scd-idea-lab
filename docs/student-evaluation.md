# Student evaluation checklist

Blank, separate reviewer materials are available in [student evaluation forms](student-evaluation-forms/README.md). Copy them to the ignored working area before entering answers. The actual student work is pending for both Irtaza Abid and Nafay Hassan. The provided scenarios and model labels are AI-assisted candidates or declared rule fixtures. Keep independent judgments private until both students finish. Check the actual evidence and rubric anchors before recording labels.

| Work | Irtaza | Nafay |
| --- | --- | --- |
| Write real retrieval queries independently and judge the relevance of pooled cards | 10 queries | 10 queries |
| Check assigned held-out scoring cases and correct citations and confidence | 30 cases | 30 cases |
| Contribute original scoring scenarios with explicit provenance | 150 examples | 150 examples |
| Independently label verdict cases and reconcile with partner | Tuning and final sets | Tuning and final sets |
| Inspect source coverage, citation accuracy, duplicates and stale records | Joint review | Joint review |

## Retrieval

Generate separate forms and fill the live index revision. Use a unique query ID, query text, topic and judged card/evidence pairs for each query. Assign grade 0 for irrelevant, 1 for partially relevant, 2 for relevant and 3 for directly relevant. Use the same pinned index. Pool results across keyword, vector and hybrid before judging. The template does not provide text or labels.

```powershell
python -m jobs.evaluation retrieval-template irtaza --output irtaza.json
python -m jobs.evaluation retrieval-template nafay --output nafay.json
python -m jobs.evaluation validate-retrieval irtaza.json nafay.json
```

## M10 scoring

Use the [blinded scoring worksheet](../data/m10/v1/review.md), then transfer each decision into the generated form, including score or abstention, confidence, eligible evidence IDs and review notes. The importer checks all 60 cases and their assigned reviewers. Follow the [independent contribution workflow](model-dataset.md) for the 150 new authored examples per student. Keep held-out and verdict families out of every training split.

```powershell
python -m jobs.evaluation scoring-template --output scoring-hand-checks.json
python -m jobs.scoring_model.evaluate --split test --reviews scoring-hand-checks.json --adapter .idea-lab-data/m10/adapter-numeric-v2/step-75 --output .idea-lab-data/m10/human-eval
```

A real hosted comparison requires an approved provider and budget through M5. The code and fixture suite do not create those credentials or use provider credits.

## M11 verdicts

Generate the blinded form before opening the rule-fixture dataset. Each student records a decision, supporting citation IDs and reasoning independently. Reconcile the final labels into one entry per final case using `case_id`, `independent` with both student IDs, `reference`, and `reconciliation`. Save tuning labels separately. Leave engine configuration changes for discussion with Nafay after the tuning partition has actual label coverage.

```powershell
python -m jobs.evaluation verdict-worksheet --output verdict-blinded.md
```

Record reviewer and contribution details in the assignment's contribution and AI-use logs. Preserve the baseline IDs, data hashes and versioned model/engine results before any rerun.
