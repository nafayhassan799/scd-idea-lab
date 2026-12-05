# M10 evaluation protocol

Use the identical held-out examples for the deterministic M9 baseline, the original Qwen base, and the reloaded adapter. Hosted comparison requires a separately approved M5 budget and authorized provider; recorded fallback tests are not hosted evaluation. Current labels are Codex-assisted and unreviewed. The 60-case signed student check is still needed before final academic reporting.

```powershell
& .venv/Scripts/python.exe -m jobs.scoring_model.evaluate --models baseline --output .idea-lab-data/m10/eval-baseline
& .idea-lab-data/p5-venv/Scripts/python.exe -m jobs.scoring_model.evaluate --models baseline base tuned --compact --output .idea-lab-data/m10/eval-compact
& .idea-lab-data/p5-venv/Scripts/python.exe -m jobs.scoring_model.evaluate --models baseline base tuned --output .idea-lab-data/m10/eval
```

The compact mode picks the first scored and first abstention case per dimension from the pinned test file before running a model. The full mode uses all 60. Each model produces a JSONL row per case with the reference, raw output and rejection reason, plus a summary that pins exact case IDs and the test-file digest. The comparison scores one generation so malformed JSON is visible, whereas the serving API separately verifies a bounded retry.

- Valid JSON and schema counts use all selected cases. The valid-citation rate identifies the number of outputs with a citation list that could be evaluated. Schema rejects a guessed ID and invalid score or confidence.
- MAE uses matched numeric prediction/reference pairs, with the paired denominator reported. Within-one uses **all reference-scored cases**, including score abstentions, invalid results and timeouts. Correct abstentions use reference abstention cases.
- Citation support compares returned IDs against synthetic reference IDs. This automated check is a proxy and does not replace a reviewer reading the claimed support. Record paired examples of improvement and regression.
- Latency is measured around each case. Token totals use only model outputs for which counts exist. Resource numbers are sampled process memory and GPU allocated memory. Local execution has zero paid API cost. Do not attribute estimated hosted cost to an unrun provider.

## Preliminary candidate results

The 60-case deterministic run accepted 60/60 outputs. It scored 16 of 48 reference-scored cases, with MAE 0.75 on those 16 predictions and 12/48 within one point. It agreed with 12/12 reference abstentions. All 16 returned citations matched synthetic reference IDs. Median latency was 7.03 ms and sampled process RSS peaked at 44.50 MiB. [Full deterministic metrics](../data/m10/runs/p2000-pilot/baseline-full.json)

The local comparison used the fixed 12-case subset, which has six reference scores and six reference abstentions. Base and adapter used the same NF4 inference engine on the Quadro P2000, 1,024 context, 112 output tokens, a 45-second cutoff and one generation per case. Neither used a hosted call or incurred API cost. The original base wrapped its outputs in Markdown fences, yielding 0/12 valid JSON under the service contract. Its median was 18.58 seconds, with 5,382 input tokens and 818 generated tokens across 12 completions.

| Model | Valid JSON | Valid schema and citations | Within one on reference scores | Correct abstentions | MAE (matched pairs) | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Deterministic M9 | 12/12 | 12/12 | 1/6 | 6/6 | 1.00 (2) | 7.29 ms |
| Original Qwen | 0/12 | 0/12 | 0/6 | 0/6 | unavailable (0) | 18.58 s |
| QLoRA, 16 updates | 12/12 | 8/12 | 0/6 | 6/6 | unavailable (0) | 14.83 s |

The baseline returned two citations, both matching the candidate reference. The original base had no parseable citation lists. The pilot emitted 12 parseable lists, 10 of which contained only admissible IDs, and had no valid scored citation. The pilot processed 5,382 input tokens and generated 506 output tokens. Peak sampled RSS was 43.68 MiB for the deterministic baseline, 446.11 MiB for the base and 135.31 MiB for the adapter. Peak CUDA allocation for the two Qwen runs was about 1.21 GiB. [Exact report and case IDs](../data/m10/runs/p2000-pilot/compact-comparison.json)

On `family-380782d13e85-learning`, fine-tuning produced a valid abstention where the base emitted fenced JSON. On `family-f2b8db1e17d8-demand_pain`, the pilot improperly cited `ev-mirror` in an abstention, which the scorer rejected. On `family-f2b8db1e17d8-differentiation`, the pilot gave a valid abstention against the candidate score of 2. The 16-step pilot improved formatting and abstention agreement. Numeric calibration remains incomplete. [Base cases](../data/m10/runs/p2000-pilot/compact-base.jsonl) · [Pilot cases](../data/m10/runs/p2000-pilot/compact-tuned.jsonl)

Retain the run-specific reports and JSONL outputs under `.idea-lab-data/m10` for Phase 6. Record agreement and disagreement with the independent student labels on the full held-out set, measure citation support by reading passages, and recheck abstention and latency drift after a model, dataset or deployment change.
