# M10 evaluation protocol

## Supplied 60-check comparison (2026-12-06)

The supplied 60 review records passed the held-out assignment, citation and schema checks; their file SHA-256 is `bbb14a482d7699e2fd45e42b3fc52ef3142adf52bf2785ad650a478b5913029f`. Thirty were assigned to each student. The preparation method of the submitted source files outside the conversation was not independently established. These are synthetic held-out scenarios, not live-corpus examples. Twelve of the same test cases had previously appeared in a disclosed regression benchmark, so this is not a wholly untouched test set.

The existing base and selected 75-step adapter were evaluated sequentially on all 60 cases using local CUDA NF4, the same `m10-structured-rubric-v2` prompt, 1,536-token context, 160-token maximum output and one 45-second-bounded generation per case. No additional training or hosted call was performed. The deterministic baseline was evaluated separately on the same references.

| Model | Valid strict scoring contract | MAE on paired numeric scores | Within 1 on all 48 scored references | Correct on 12 reference abstentions | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deterministic baseline | 60/60 | 0.6875 (16 pairs) | 12/48 | 12/12 | 5.17 ms |
| Qwen base | 0/60 | unavailable (0 pairs) | 0/48 | 0/12 | 8,171 ms |
| Selected QLoRA adapter | 59/60 | 0.8333 (48 pairs) | 41/48 | 11/12 | 6,834.56 ms |

The base returned Markdown-fenced responses that failed the strict JSON parser on all 60 cases; this is a contract result, not a claim about its responses after alternative parsing. The tuned model returned 60/60 parseable JSON objects, with one failing the scoring schema. All 63 citations in its numeric outputs matched reference IDs and no checked output contained inadmissible IDs; this automated ID comparison does not establish semantic citation support. Seven of 48 numeric scores differed by more than one point. Sampled minimum free RAM was 3.789 GiB and minimum free C: space was 10.89 GiB; the two models' peak allocated CUDA memory was approximately 1.23 GiB each. Model-output files and individual judgments remain private.

These compact historic results predate the separately authorized hosted-model comparison described below. The synthetic training candidates have not established corpus-derived dataset coverage. Retain deterministic scoring as the default pending the remaining adoption and academic evaluation gates.

Use the identical held-out examples for the deterministic M9 baseline, the original Qwen base, and the reloaded adapter. Hosted comparison requires a separately approved M5 budget and authorized provider; recorded fallback tests are not hosted evaluation. The original candidate labels are Codex-assisted and unreviewed. Sixty student-supplied held-out decisions have since been recorded; their source-file preparation method has not been independently established, and any required signatures remain pending.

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

The local comparison used a fixed 12-case subset with six reference scores from one held-out family and six reference abstentions across six other families. Base and adapter used the same NF4 inference engine on the Quadro P2000, 1,024 context, 112 output tokens, a 45-second cutoff and one generation per case. Each run used local inference with zero API cost. The original base wrapped its outputs in Markdown fences, yielding 0/12 valid JSON under the service contract. Its median was 18.58 seconds, with 5,382 input tokens and 818 generated tokens across 12 completions.

| Model | Valid JSON | Valid schema and citations | Within one on reference scores | Correct abstentions | MAE (matched pairs) | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Deterministic M9 | 12/12 | 12/12 | 1/6 | 6/6 | 1.00 (2) | 7.29 ms |
| Original Qwen | 0/12 | 0/12 | 0/6 | 0/6 | unavailable (0) | 18.58 s |
| QLoRA, 16 updates | 12/12 | 8/12 | 0/6 | 6/6 | unavailable (0) | 14.83 s |
| QLoRA, 56 updates | 12/12 | 7/12 | 0/6 | 6/6 | unavailable (0) | 11.23 s |

The baseline returned two citations, both matching the candidate reference. The original base had no parseable citation lists. The pilot emitted 12 parseable lists, 10 of which contained only admissible IDs, and had no valid scored citation. The pilot processed 5,382 input tokens and generated 506 output tokens. Peak sampled RSS was 43.68 MiB for the deterministic baseline, 446.11 MiB for the base and 135.31 MiB for the adapter. Peak CUDA allocation for the two Qwen runs was about 1.21 GiB. [Exact report and case IDs](../data/m10/runs/p2000-pilot/compact-comparison.json)

On `family-380782d13e85-learning`, fine-tuning produced a valid abstention where the base emitted fenced JSON. On `family-f2b8db1e17d8-demand_pain`, the pilot improperly cited `ev-mirror` in an abstention, which the scorer rejected. On `family-f2b8db1e17d8-differentiation`, the pilot gave a valid abstention against the candidate score of 2. The 16-step pilot improved formatting and abstention agreement. Numeric calibration remains incomplete. [Base cases](../data/m10/runs/p2000-pilot/compact-base.jsonl) · [Pilot cases](../data/m10/runs/p2000-pilot/compact-tuned.jsonl)

The 56-step checkpoint emitted only admissible IDs in all 12 citation lists. Five outputs attached those IDs to a null score and failed the response contract. In the same demand case, it replaced the inadmissible mirror citation with `ev-1` and `ev-2` but still abstained with nonempty citations. No numeric prediction passed validation, so there is no paired MAE or scored citation support estimate. This checkpoint used 5,382 input and 499 output tokens, 479.01 MiB peak sampled RSS and 1.21 GiB peak allocated VRAM. Lower validation loss coincided with shorter generation latency, while schema acceptance fell from eight to seven cases. Keep deterministic M9 as the normal scoring mode until numeric coverage and alignment improve on independently checked data. [Extended report](../data/m10/runs/p2000-56/compact-report.json) · [Extended case outputs](../data/m10/runs/p2000-56/compact-tuned.jsonl)

In the live GPU-backed M10 HTTP smoke, the extended adapter passed readiness with its exact identity and returned a contract-valid risk abstention via `local_tuned` in 10.10 seconds. The candidate had a risk score of 4, so the abstention was a missed score. An in-sample feasibility request completed two real generations and then abstained in 22.74 seconds after validation failed. A held-out feasibility case without qualifying evidence abstained in 18 ms. [Live HTTP responses](../data/m10/runs/p2000-56/http-m10-gpu.jsonl)

Retain the run-specific reports and JSONL outputs under `.idea-lab-data/m10` for Phase 6. Compare deterministic M9, base, tuned and any authorized hosted model on the full independently checked set. Review citation support against passages and retain the disjoint verdict set for M11 weights and confusion matrices. Pin each prompt, rubric, model, dataset and index revision in the evaluation and traces. As required by section 7 of the project guide, run the labelled evaluation as a Kubernetes Job and nightly from Jenkins. Generate a drift report after each ingestion for data freshness, niche coverage and verdict distribution, and track schema validity, abstention, citation support and latency with the same reference cases.

## Phase 6 selection protocol

The Phase 5 compact test is a disclosed regression benchmark. Checkpoint selection uses a fixed 12-case preview from the separate validation partition, one scored and one abstention case per dimension, preferring unused idea families. Each of the three checkpoints generates once per case with the same context and output limits. The provisional gate needs at least six scored and six abstention references, 50% valid numeric coverage on scored cases, 35% within one point on all scored cases, 85% full contract validity, 80% correct abstentions and zero observed invalid citation lists. Select by gate pass, then within-one count, correct abstentions, numeric coverage, contract validity and matched-pair MAE. Quantization, the rubric and Pydantic output contract remain fixed.

```powershell
& .idea-lab-data/p5-venv/Scripts/python.exe -m jobs.scoring_model.evaluate --models tuned --split validation --compact --device cuda --adapter .idea-lab-data/m10/adapter-numeric-v2 --output .idea-lab-data/m10/p6-v2-150 --timeout 42 --output-tokens 112
```

Validation metrics are preliminary. Numeric coverage and within-one use all reference-scored examples, including invalid outputs and abstentions. MAE excludes unpaired values and always publishes its denominator. Citation integrity reports ID admission separately from joint score/confidence/citation validity. Semantically appropriate citations still require people to inspect the cited excerpts. A pass on the preview does not authorize replacing deterministic M9.

| Checkpoint | Valid JSON | Valid contract | Numeric coverage | Within one | Correct abstentions | MAE (matched) | Invalid citation lists | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 5, 56 steps | 12/12 | 8/12 | 2/6 | 2/6 | 6/6 | 0.00 (2) | 0/12 | 11.61 s |
| Phase 6, 75 steps | 12/12 | 11/12 | 6/6 | 5/6 | 5/6 | 0.83 (6) | 0/12 | 11.43 s |
| Phase 6, 150 steps | 12/12 | 10/12 | 5/6 | 4/6 | 5/6 | 1.20 (5) | 1/12 | 12.94 s |

The 75-step midpoint passed every provisional gate and was selected. It predicted competition 1 and differentiation 4 on cases where those were the candidate references. It scored risk 1 against a reference of 4 and produced one invalid abstention on learning. The full-epoch checkpoint had lower weighted token loss and passed fewer generation gates. The earlier checkpoint's zero error covers two matches only. Each run used a 4,372,840-byte adapter, 112 output tokens and the same pinned sample. [Phase 5 validation](../data/m10/runs/p2000-numeric-v2/validation-v1-56.json) · [Midpoint validation](../data/m10/runs/p2000-numeric-v2/validation-v2-75.json) · [Full-epoch validation](../data/m10/runs/p2000-numeric-v2/validation-v2-150.json)

After selection, the midpoint ran once on the disclosed Phase 5 compact benchmark. It returned 12/12 valid JSON and full-contract outputs, six valid numbers where the Phase 5 checkpoint returned zero, four of six reference scores within one, and all six expected abstentions. Matched MAE was 1.3333 over six cases, with zero invalid citation lists and 15.94 seconds median GPU latency. The old midpoint and 56-step reports remain unchanged. The new model still rated feasibility 3 exactly and assigned low scores on risk and learning where the candidate expected 4 and 5. [Disclosed benchmark](../data/m10/runs/p2000-numeric-v2/disclosed-regression.json)

The real native CUDA M10 endpoint loaded the selected adapter and returned competition **1.0**, confidence **0.48**, and the admitted `ev-1` on validation case `family-cb4b88e86dec-competition`. The measured client time was 22.23 seconds. A competition case without admissible evidence abstained in 9 ms. The real M9 HTTP scoring client accepted and preserved the model and citation identity. M11 accepted that score in a six-slot request and returned insufficient evidence at the one-platform evidence gate. These requests used synthetic cases and zero hosted calls. [M10 and M9 responses](../data/m10/runs/p2000-numeric-v2/http.json) · [M11 compatibility response](../data/m10/runs/p2000-numeric-v2/m11-http.json)

A separate loopback test replaced the synthetic short evidence ID with an M6-shaped ID. The same trained model returned score 1.0 and cited the exact supplied ID in 18.09 seconds. This is one identifier-robustness observation on synthetic evidence. [Identifier probe](../data/m10/runs/p2000-numeric-v2/http-citation-robustness.json)

The controlled retry probe injected malformed JSON on the first completion through the real M10 HTTP application. One corrective retry ran the genuine selected CUDA adapter and returned competition 1.0, confidence 0.48 and `ev-1` in 9.46 seconds. The initial fault was injected, while the corrective generation and output validation were real. [Retry report](../data/m10/runs/p2000-numeric-v2/http-controlled-retry.json)

```powershell
& .idea-lab-data/p5-venv/Scripts/python.exe -m tests.smoke_m10_retry --adapter .idea-lab-data/m10/adapter-numeric-v2/step-75 --case family-cb4b88e86dec-competition --output .idea-lab-data/m10/retry.json
```

## CPU replication supplied by Nafay

Nafay supplied paired base and tuned per-case outputs for the same 60 synthetic student-supplied references used in the subsequent controlled CUDA comparison. The ZIP SHA-256 is `946687f6fc3b15dcd9a1451561c13da7c186fbf3fd8db135278b14e6e136a24e`; the reference SHA-256 is `bbb14a482d7699e2fd45e42b3fc52ef3142adf52bf2785ad650a478b5913029f`. Raw outputs, case order, reference labels, contract parsing, citation ID admissibility, aggregate metrics and dimension metrics were rechecked locally. The adapter manifest identifies the selected weights SHA-256 `63f44df27a93e5dcb1f4bae21ebf1f9f2a67fb361fbeced83db65ecd7dcf5c21`. The CPU execution itself was not independently rerun.

| Run | Contract valid | Numeric MAE (pairs) | Within one (48 numeric references) | Correct abstentions (12) | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU base | 0/60 | unavailable (0) | 0/48 | 0/12 | 42.87 s |
| CPU tuned | 56/60 | 0.9792 (48) | 37/48 | 8/12 | 40.71 s |
| CUDA base | 0/60 | unavailable (0) | 0/48 | 0/12 | 8.17 s |
| CUDA tuned | 59/60 | 0.8333 (48) | 41/48 | 11/12 | 6.83 s |

CPU used float16 and a 60-second timeout; CUDA used 4-bit NF4 and 45 seconds. Both used prompt `m10-structured-rubric-v2`, a 1,536-token context, 160 output tokens and the same case order. These measurements are not an isolated device-speed comparison. The synthetic held-out cases include 12 previously disclosed in regression; the preparation of student-supplied references was not independently verified. Citation-ID agreement does not establish that cited text semantically supports a score. Private source files remain outside the repository. Hosted results follow below.

### Groq Free-tier authorization and preflight

Irtaza authorized GroqCloud Free tier with a maximum total spend of $0 and confirmed the account was on the Free plan. The older M5 model was unavailable to that account, so the adapter was updated to `qwen/qwen3.8-27b`. The evaluation used the real in-process M5 provider, two approved 30-case scopes, zero-dollar evaluation price accounting, durable ledger and traces, with a 17-second interval. The standard deployed application still requires positive price ceilings. Free-plan and zero-charge status depend on the user's account confirmation; the zero ledger value is not an independently verified provider billing receipt.

All 60 responses and M5 usage records were verified against the pinned test cases, reference checksum, request fingerprints and approvals. The hosted model produced 60/60 valid JSON and contract-valid outputs, MAE 0.4375 on 48 numeric pairs, 47/48 scores within one point, and 12/12 correct reference abstentions. All 65 numeric-output citation IDs matched reference IDs; this does not establish semantic support. Median M5 call latency was 362 ms; provider usage reported 28,251 input and 5,566 output tokens, and the ledger recorded zero microdollars under the Free-plan assumption. Provider billing and any fixed hardware or internet costs were not independently measured.

The same synthetic cases and v2 rubric instruction were used as in the local comparison. The M5 privacy boundary removes free-text idea titles and summaries and nonessential profile fields, so hosted inputs are not identical to the local inputs; different models and execution environments also limit causal comparison. The student reference preparation method was not independently verified and 12 cases had appeared in an earlier disclosed regression benchmark. Case-level responses and user material remain private. The separate guide-required corpus-derived dataset and hosted drafting remain incomplete.
