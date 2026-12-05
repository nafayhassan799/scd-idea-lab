# Draft M9 to M11 contract

This is a proposed version-one contract for the team to review together. Pydantic models in [contracts/verdict.py](../contracts/verdict.py) define validation. A running M11 service publishes the machine-readable schemas at `/openapi.json`. The two [fixtures](../contracts/fixtures) are examples for the orchestrator and validation agents.

| Message | Producer | Rule |
| --- | --- | --- |
| Run identity | Orchestrator | Send `run_id`, `idea_id`, idea `version`, and the versioned profile snapshot. |
| Profile | Profile service | Send user ID, profile version, skills, hours per week, weeks available, team size, compute, goal, and interests. The draft treats hours per week as total budget for this idea. Team size remains a separate input for feasibility scoring. |
| Evidence | Knowledge base | Send a unique chunk `evidence_id`, its `card_id`, public URL, platform in `source`, supporting quote, and `independent_source_id`. Reposts of the same original source must share an independence ID. |
| Six scoring slots | Validation agents | Send one result per dimension. A `scored` slot includes a score, confidence, at least one supplied evidence ID, reason, features, rubric version and model. An `abstained` slot includes its dimension, rubric version and reason. |
| Gate facts | Validation agents | Send an evidence-backed effort estimate, any legal or safety blockers, and identified same-user duplicates. Upstream classifies the blocker or duplicate and links its evidence. M11 applies the gate rules. |
| Accepted objections | Critic via orchestrator | Send only substantiated objections with a unique claim ID, dimension and supplied evidence IDs. Each accepted objection affects its specified dimension. |
| Verdict response | M11 | Returns applied configuration, gate outcomes and reasons, scores and evidence, overall score/confidence where available, stability, verdict flips and what-if targets. Invalid contracts return HTTP 422. |

## What-if and versioning

`POST /whatif` accepts the same payload as `POST /verdict`. It searches for the smallest improvement to one score, in steps of 0.01, that could achieve GO. For a borderline GO, it searches for a single-score improvement that reaches stable GO. A projected score is a target for the workflow. The orchestrator must translate it into a concrete idea edit, rerun affected scorers, and store the resulting next version. M11 evaluates the supplied version and performs no persistence.

## Rules to confirm with both students

- The draft follows the decision chart for threshold precedence. After the gates and confidence pass, a total below the NO-GO threshold produces NO-GO even if a core dimension also breaches the floor.
- Missing required gate facts or abstained dimensions produce INSUFFICIENT EVIDENCE. Later gates show as unchecked when an earlier gate stops evaluation.
- The draft perturbation varies each weight independently by ±20%, redistributes the weight proportionally, and varies the least confident score by ±1. When confidences tie, use canonical dimension order.
- The knowledge base assigns independent source IDs, and the critic determines whether a cited claim is supported. M11 validates citation references and applies thresholds to the prepared evidence and scores.

The fetch, search, trace and orchestration routes will get their own payload definitions as their services are integrated.

Phase 4 M9 produces this `VerdictRequest` as `verdict_request` on its aggregate response, with four worker results and six canonical dimension slots. See the [live scoring integration proposal](validation-api.md#integration-proposal-for-nafay) for partial results, selective what-if dispatch, evidence verification and the remaining application wiring.
