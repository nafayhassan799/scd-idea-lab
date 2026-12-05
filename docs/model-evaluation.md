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

Artifacts, metrics and case-level outputs are saved under the ignored output directory for Phase 6 reproducibility. The Phase 5 handoff records what was actually measured.
