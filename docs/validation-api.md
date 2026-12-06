# Internal validation scoring API v1

M9 runs at `http://validation:8000` and authenticates with `Authorization: Bearer <VALIDATION_API_TOKEN>`. The app uses the [shared M9 contracts](../contracts/validation_scoring.py) and returns the existing [M11 verdict request](../contracts/verdict.py) with every aggregate result. OpenAPI shows the typed endpoint definitions.

| Endpoint | Operation |
| --- | --- |
| `GET /health` | Process liveness |
| `GET /ready` | M6 revision endpoint is reachable and usable |
| `POST /validate` | Run all four workers concurrently and return six slots and an M11 payload |
| `POST /score/demand` | Demand and pain |
| `POST /score/competition` | Competition and differentiation |
| `POST /score/feasibility` | Feasibility and learning |
| `POST /score/risk` | Risk |
| `GET /metrics` | Aggregate counts, summed latency in milliseconds, retries and abstentions |

Health and readiness are internal network probes. All scoring and metrics endpoints require the service token. A worker request may include its literal `worker` name. The response includes the selected worker's typed result, verified evidence and the common run and version fields.

```json
{
  "schema_version": "1",
  "scope": {"kind": "run", "id": "validate-42"},
  "parent_step": "live-validation",
  "idea": {
    "idea_id": "idea-42", "version": 1, "title": "Student society scheduler",
    "summary": "Schedule club jobs with retry for student societies.",
    "audience": "student societies", "core_features": ["task scheduling", "retry"],
    "differentiators": ["offline operation"], "required_skills": ["JavaScript", "Node.js"],
    "learning_targets": ["JavaScript", "retry"], "dependencies": ["advanced-cron-scheduler"],
    "complexity": "moderate", "compute": "laptop", "delivery": "hosted"
  },
  "profile": {
    "user_id": "student-42", "version": 3, "skills": ["Node.js"],
    "hours_per_week": 12, "weeks_available": 9, "team_size": 2,
    "compute": "laptop", "goal": "portfolio", "interests": ["JavaScript", "retry"]
  },
  "evidence": {
    "retrieval_queries": ["advanced task scheduling retry timezone Node.js", "task scheduling worker retry jobs cron"],
    "retrieval_limit": 8, "niche_id": "niche_planning_v1"
  }
}
```

## Bounds and evidence

Requests have a 128 KiB body limit. The service admits up to six simultaneous scoring requests, with four independent worker tasks per aggregate request. The evidence stage uses a seven-second deadline and at most one retry for each transient M6 revision read. M9 checks at most 38 distinct evidence IDs, with 12 concurrent citation lookups across requests. Each deterministic worker has a 2.5-second deadline. The M10 worker deadline is separately bounded by `VALIDATION_MODEL_WORKER_SECONDS`. Timed-out or unavailable workers return explicit abstentions while completed siblings retain their outcomes.

M3 may supply up to 16 full `EvidenceItem` objects and an expected `index_revision`, up to two targeted queries with at most eight results each, and an optional M7 niche. M9 reads the M6 revision at both ends, checks any search revisions, and resolves each admitted citation through M6. It checks quote, canonical card, URL, platform and independence ID. Evidence eligibility requires a related audience or exact core feature in untrusted source text, or a match on an explicitly named dependency. The deterministic baseline filters recognized instruction patterns and applies stronger evidence rules per dimension. A retrieved listing or a relevance hit says nothing on its own about demand, a feature gap or safety.

M7 can contribute up to six citation candidates and returns context as `trends_status`, `trends_analysis_id`, `trend_classification` and `gap_status`. M9 requires the same pinned M6 revision and a consistent M7 analysis. Supported M7 citations must pass M6 verification and the worker's evidence rules. An insufficient-evidence trend or gap remains insufficient evidence. Optional M7 failures leave independent M6 results available.

A supplied citation that cannot resolve or disagrees with M6 returns 422 `invalid_evidence`. Revision changes return 409 `index_changed` and M3 restarts the set of reads. Transient verification errors can yield partial evidence; if M6 cannot establish the revision the result contains six abstentions. Invalid requests return 422, invalid credentials 401, oversized payloads 413, exhausted capacity 503 with a one-second retry hint. The same versions and saved profile travel together in the aggregate.

## Integration proposal for Nafay

1. **M3** admits validation under the saved run, idea version and profile version, supplies the structured proposal and existing verified evidence, and invokes M9 with the run and parent-step IDs. It should send only fields needed for the rubric. Persist the revision, model and rubric versions, worker status, basis hash, six slots, gate facts and verified proof with the run. The `additional_evidence` list identifies abstained dimensions. M3 can request bounded M6 retrieval or seek explicit approval for additional M4/M5 scouting. M9 has no budget or scouting credentials.
2. **M11** receives the full `verdict_request` as-is. It counts the supplied verified sources, applies feasibility, risk and duplicate gates and decides the verdict. The effort estimate uses the documented hours-per-week × weeks-available budget. Team size is a separate profile fact. M3 can add substantiated M12 objections using the existing `AcceptedObjection` contract.
3. **Selective what-if** can invoke the affected worker routes. Each worker's `basis` binds its relevant proposal/profile fields, caller account and idea identity, verified evidence, revision, day, rubric and backend. A trusted orchestrator can use `can_reuse` for two completed results with an identical basis under the same owner. Compare the relevant versioned inputs before deciding which routes to call. A change to the verified evidence set invalidates all baselines. Merge only when exactly one valid slot exists per dimension and build a new M11 request with the new run/idea/profile versions. The API accepts no caller-supplied previous score to reuse blindly.
4. **M13** can ingest one JSON line for the evidence stage and one per evaluated worker. They include run/job scope, step ID, parent step, version IDs, result status, counts, latency, retries, rubric and scoring backend. Deterministic scoring has no token or cost measurements. M3, M12 and M13 application wiring remains coordinated integration work.

## M10 POST /score

`RubricTask` is a per-dimension intake containing run context, validated proposal, saved profile, verified citations as untrusted text, admissible evidence IDs, computed features and optional deterministic suggestions. `BackendDecision` returns the dimension, rubric version, actual model ID, reason and either score, confidence and a nonempty subset of admissible citation IDs or a structured abstention. M9 checks the authenticated deployment and route, allowed model identity, dimension, rubric and citation subset. Set `VALIDATION_BACKEND=m10` to use it. The default is `deterministic-evidence-rubric-v1`. Authorized hosted fallback goes through M5. [M10 scoring API](scoring-model-api.md) · [Rubric files](../rubrics/m9/) · [Baseline rules](validation-rubrics.md)
