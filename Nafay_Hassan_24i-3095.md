# CS4032 semester project — Nafay Hassan (24i-3095)

**Project** — Idea Generator with Go / No-Go<br>
**Partner** — Irtaza Abid (24i-3085)<br>
**Part** — Student experience, workflow orchestration, verdicts, and platform integration

## Product we are building

A student saves skills, hours per week, available weeks, team size, compute, interests, and a goal (startup, portfolio, or course project). **Discover** finds niches that fit the profile, proposes ideas grounded in public evidence, and ranks the ideas that survive agent debate and validation. **Validate** evaluates a submitted or discovered idea for that student. It returns GO, PIVOT, NO-GO, or INSUFFICIENT EVIDENCE with an explanation, citations, and a stability indicator. The same idea can get a different result for a different profile.

Models score six dimensions on a 0–5 scale with confidence and evidence IDs. The verdict engine applies deterministic rules. Both flows share the evidence and validation pipeline. The browser uses the gateway for all system actions, and the Tool Layer is the only service with internet egress.

## My work

| Work package | Planning points | What I own and how we verify it |
| --- | ---: | --- |
| M1 + M2 · Web, gateway, and storage | 12 | Build register/login, editable profile, chat and idea intake, live run progress and spend, clarification and budget-approval prompts, verdict cards, Challenge, what-if versions, history, and six-dimension comparison. Add gateway input validation, rate limits, runtime API configuration, and UI component tests. Use Postgres migrations and a routes/services/repositories structure for users, profiles, sessions, ideas, versions, runs, and approvals. Use Redis with TTLs and visible cache hits. Verdict cache keys include the idea, profile version, rubric version, and relevant verdict configuration. |
| M3 + M8 + M12 · Workflows, debate, and guardrails | 12 | Build Discover and Validate as testable state machines with parallel work, bounded retries and timeouts, and budget stop/approval and resume. Implement Ideator, Gap Analyst, and Skeptic using Irtaza’s niche and evidence data. Every proposed idea cites a gap. Cap Discover debate at three rounds and drop ideas defeated by supported objections. Build the Critic, input guardrails, claim challenges, and selective reruns. Clarify only when the answer can change the result. Test that untrusted source text stays data and unsupported claims are removed. |
| M11 · Deterministic verdict and tuning | 10 | Implement the engine, ConfigMap rules, verdict explanation, sensitivity, and what-if. Write tests for every hard gate, confidence and threshold boundaries, floor precedence, supported objections, sensitivity, and versioned what-if. Run verdict tuning with Irtaza’s evaluation harness and keep the before/after confusion matrices, GO-on-human-NO-GO error count, and a worked example. |
| M13 runtime + M14 shared platform · Tracing, CI, and deployment | 11 | Build trace ingestion and read APIs, run IDs, live events, replay using recorded tool results, dashboard and metrics. Own the repo layout, local Compose entry point, PR checks, branch protection setup, and shared Kubernetes namespace, ingress, API autoscaler, configuration and default-deny networking. Wire Irtaza’s retrieval gate, images, and workloads into the build and cluster. Lead the rollout/rollback and egress demonstrations with Irtaza. |
| Shared evaluation and submission | 5 | Contribute the manual evaluation work listed below. Write the report’s summary, architecture, verdict and platform sections, assemble the final submission package, and capture the UI and Kubernetes evidence assigned below. |
| **Total** | **50** | Points estimate relative effort. Compare actual work after the first integrated run and rebalance any work package that grows substantially. |

### Verdict rules I will implement

1. Apply hard gates in order. Fewer than three independent sources across two platforms gives INSUFFICIENT EVIDENCE. Excess build hours, a legal or safety blocker, or a same-user duplicate with Differentiation below 3 gives NO-GO. Show the failed gate and the relevant hours gap, blocker, or existing product.
2. Compute the goal-weighted score out of 100 and overall confidence as `0.7 × mean dimension confidence + 0.3 × min(1, independent sources / 5)`. Confidence below 0.5 gives INSUFFICIENT EVIDENCE. Use the starting thresholds of 70 for GO, 50 for NO-GO, and a floor of 1.5 on the first five dimensions. **Working interpretation** — once the gates and confidence pass, totals below 50 give NO-GO. At 50 or above, a floor breach gives PIVOT, following the decision diagram. Record this and test the boundaries.
3. Apply each evidence-backed Skeptic objection to the affected dimension, deducting 0.5 from the score per objection up to 1.0 and 0.1 from confidence per accepted objection. Keep values within their scales. Recompute the verdict after a challenge changes a claim or score.
4. Recompute sensitivity with each weight varied by ±20% and the change redistributed proportionally, plus the least confident score varied by ±1 point within its scale. Mark the verdict BORDERLINE if a perturbation changes it and show which one did. Offer the smallest change found that can reach GO. If approved, rerun the affected scorers and engine and save a new idea version.

| Goal | Demand and pain | Competition | Differentiation | Feasibility | Risk | Learning |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Startup | 25 | 20 | 20 | 15 | 15 | 5 |
| Portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| Course project | 10 | 10 | 15 | 35 | 10 | 20 |

Record the weight, engine, profile, prompt and rubric versions used by each run. Preserve measured values and rationale when tuning weights or thresholds.

## Interface with Irtaza

Agree on shared, versioned JSON schemas before implementing the thin end-to-end run. Validate request and response schemas. Endpoint names can change together if documented. Each service exposes `/health` and `/ready`.

| I provide | I consume from Irtaza |
| --- | --- |
| The idea, versioned student profile, run ID, budget context, and the internal request to scout when evidence is thin. | `POST /search` with date, source, and niche filters, returning ranked evidence IDs, card IDs, quotes, platforms, and URLs. Niche, trend, and gap outputs from M7. Scheduled and on-demand scouting. |
| State transitions for parallel scoring, clarification, stopping, approval and resume. The orchestrator passes the retrieved evidence and idea/profile inputs to the validation agents. | Six evidence-backed scores or explicit abstentions from four parallel scorers. Scores include confidence, computed features, cited IDs, reason, rubric version, and model version. Evidence-backed effort estimate, source independence and platform counts, blockers, and duplicate candidate details for the gates. |
| `POST /check` for claim verification and `POST /verdict` and `POST /whatif` for deterministic decisions. Trace write/read APIs and `/metrics`. | Run-linked agent, tool, and model trace events with cost, tokens, latency, retries, cache and fallback status. Evaluation baselines and drift outputs for the dashboard and report. |
| Shared gateway routes, Kubernetes conventions, required GitHub Actions checks, and smoke-test entry points. | Jenkins build, tag, push, test-cluster deploy, smoke test, and nightly evaluation against the baseline. The hosted scoring fallback routes through M5. |

## Work sequence

1. Create the GitHub repository with Irtaza, link issues to PRs, and set up protected `main` with one peer approval and required checks. Agree on JSON fixtures and routes first, including a normal validation case and a thin-evidence case.
2. Build the thin Validate flow from the browser through auth/profile, orchestrator, verdict engine, and card with saved history. Use recorded fixture responses until the evidence and scoring services connect. Put this slice on Kubernetes early.
3. Connect live evidence and scorers. Finish challenge, what-if, Discover, comparison, approvals, and live tracing. Test replay and the four behavior cases with Irtaza: invalid scoring JSON, tool timeout, empty source, and poisoned page.
4. Tune and verify the system with the labelled set. Capture project evidence and finish the report and GCR submission package together.

GitHub Actions runs lint, type checks, verdict tests, UI component tests, the retrieval quality gate, image builds and scans, and Kubernetes manifest validation. Each owner ships their own deployable modules with Dockerfiles or job definitions as applicable. Use non-root, pinned, commit-SHA-tagged images, service probes, and measured Kubernetes resource requests and limits. Keep secrets in Kubernetes or Jenkins credentials and use a secret-free `.env.example` for local setup.

## Manual work and submission

- Draft **10 of the 20** hand-written retrieval queries and author **at least 150 of the 300** scoring examples with hosted-model assistance if used. Hand-check **at least 30 examples** and record corrections. Coordinate the shared dataset split by idea, with hand-checked evaluation examples kept out of training. Label the shared verdict-tuning ideas independently before reconciling disagreements with Irtaza.
- Capture protected `main`, a PR with required checks, and passing and failing GitHub Actions runs. Co-create and document the intentional merge-conflict PR. Capture all pods running, rollout and rollback, and the NetworkPolicy test showing external access failing from a non-M5 pod and succeeding from M5.
- Capture the profile, Discover results, verdict card, Challenge, what-if version 2, INSUFFICIENT EVIDENCE, and a trace and dashboard. Irtaza captures Jenkins, retrieval, fine-tuning, and drift evidence. Give each screenshot a one-line caption.
- Maintain my AI-usage entries and write two short design decision records. Both students commit code, review each other’s PRs, sign the contribution table, and prepare to explain the whole system. The table must match the Git history.
- Check that the GCR submission includes a marker-accessible repository link, a runnable README, code and deployment files, rubrics, evaluation and fine-tuning materials, the PDF report of at most 10 pages excluding screenshots, captioned evidence, the AI-usage log, at least three decision records, and the signed contribution table.

## Nafay’s implementation checklist

### N1 · Repository and working agreements (M14)

- [ ] Create the shared repo and make it accessible to markers. Protect `main` against direct pushes. Require PR checks and one approval from the other student. Use one linked issue per task, small branches, and conventional commits. Review each other’s real work. Create two branches that edit the same lines, resolve their conflict in a PR, and save its evidence.
- [ ] Lay out `services/`, `jobs/`, `rubrics/`, `config/`, `eval/`, `k8s/`, `docs/`, and `.github/workflows/` with Irtaza. Set up the top-level Compose file for local development with Postgres, Redis, vector storage and services. Add `.env.example`, setup/deploy/smoke commands, and docs for the shared API and integration fixtures. Keep keys, passwords, credentials and large weights out of Git.
- [ ] Own the PR workflow. Run lint and type checks, M11 unit tests, UI component tests, Irtaza’s retrieval regression gate, Docker build and scan, and manifest validation on every PR. Configure those checks as required. Demonstrate an intentionally failing run and a passing run once fixed.

### N2 · Gateway, web and persistence (M1, M2)

- [ ] Implement registration and login with password hashes, authenticated access to a user’s own runs/ideas, and rate limits and input validation at the gateway. Set the frontend API address at runtime and route browser traffic through M1. Expose health and readiness checks.
- [ ] Build an editable profile with skills, hours per week, available weeks, team size, compute, goal and interests. Keep a profile version so revisions can affect recommendations without silently changing previous verdicts. Run a test with the same idea and two materially different student profiles.
- [ ] Build the public capabilities for auth and profile, `/discover`, `/validate`, run status and live `/events`, clarification `/answer`, budget `/approve`, idea `/challenge` and `/whatif`, idea history and versions, comparison, and metrics. Document any naming differences from Guide §3. Use SSE or WebSocket for live events and show running agent, tool calls, and spend.
- [ ] Build the verdict card with evidence links, hard-gate reasons, six scores or abstentions, weights, confidence, stability and sensitivity triggers. Add loading, clarification, approval, timeout and insufficient-evidence states. Implement Discover rankings, comparison on six dimensions, and version navigation. Cover the UI with component tests.
- [ ] Create migrations and layered routes/services/repositories for users, profiles, ideas, idea versions, verdicts and dimension scores, approvals, trace index, and conversation turns. Persist run state and outcomes. Use Redis with TTLs for cached results. Coordinate retrieval cache ownership with Irtaza. Show cache hits and cover profile, rubric and configuration changes with tests.

### N3 · Orchestrator, idea debate and critic (M3, M8, M12)

- [ ] Implement explicit Discover and Validate states and trace every decision. Distinguish waiting for clarification, waiting for approval, completed, and failed runs. Persist enough state to resume the intended step. Keep retries and timeouts bounded and avoid repeating an approved or completed expensive operation when a request is retried.
- [ ] Implement Discover as profile/niche selection → niche fit → Ideator → Gap Analyst → Skeptic → Critic → validation of survivors → ranking. Require gap citations, perform at most three debate rounds, and drop evidence-defeated ideas. Reuse the Validate flow for each survivor.
- [ ] Implement Validate as intake → clarification if material → evidence search/scouting → four parallel scoring workers and computed features → verdict → evidence-backed skeptic/critic review → recomputation and stability → verdict card and saved trace. Recompute affected work only when a changed input or accepted challenge allows reuse of other scores.
- [ ] Enforce per-run tokens, pages, steps and cost caps in the orchestrator. Coordinate with M5 so every relevant call consumes the correct budget. Show projected cost and pause ahead of a budget overrun. Exercise approve, decline, and resume from the waiting state.
- [ ] Verify claims against the actual evidence IDs and content through `POST /check`. Treat retrieved text as data, test a poisoned page, and handle unsupported citations and claims. Exercise both successful evidence defense and removal of an unsupported challenged claim.

### N4 · Verdict engine and tests (M11)

- [ ] Serve deterministic `POST /verdict` and `POST /whatif` from plain code. Validate incoming six-score, profile, gate and configuration data. Load the starting weights, floors, thresholds, confidence and sensitivity settings from versioned configuration delivered by ConfigMap.
- [ ] Return failed gate details, weighted score and confidence where applicable, rules and profile versions, weakest dimension, actions, and stability results. Check that evidence independence comes from Irtaza’s deduplicated provenance and that each cited ID resolves.
- [ ] Test fewer than three sources, fewer than two platforms, hours at and above the limit, explicit risk blockers, same-user duplicates at Differentiation below and at 3, confidence below and at 0.5, totals below and at 50 and 70, and floor just below and at 1.5. Include the case where a below-50 total also breaches the floor, objection penalties and their cap, and a learning score below the floor. Check repeated runs with identical input return identical results.
- [ ] Reproduce the assignment description’s portfolio example. Confirm 70.5 initially gives GO, reducing feasibility weight from 25 to 20 gives about 69.9 and flips it to PIVOT, and the Competition improvement gives 73.5 before the same weight perturbation. Add separate stable and borderline examples and a tested what-if that produces a new version.
- [ ] Tune weight, threshold and floor settings with Irtaza’s separate human-labelled set. Keep baseline and tuned configs, publish both confusion matrices and the GO-on-human-NO-GO error count, and report limits on generalization.

### N5 · Runtime AgenticOps and cluster (M13, M14)

- [ ] Record each agent step, tool/model call and decision under one run ID. Include step/parent IDs, actor, kind, tool/model, inputs and outputs as appropriate, tokens, cost, latency, retries, cache hit, error and timestamp. Keep trace JSON lines in stdout or the trace volume as specified and expose trace write/read endpoints. Replay a stored run with recorded tool/model results.
- [ ] Publish metrics and verify the dashboard shows cost per verdict, per-agent latency, cache hits, fallbacks, approvals and blocked injections. Show rubric and prompt versions on trace/verdict records and connect Irtaza’s evaluation and drift results.
- [ ] Provide shared namespace, single ingress, gateway autoscaler, internal services, Postgres/vector storage PVCs and Redis deployment as appropriate. Own the API and shared deployment settings. Check `/health` and `/ready`, measured resource requests and limits, configuration and secrets, and rolling update settings with zero unavailable replicas during the demonstrated rollout.
- [ ] Enforce default-deny egress with a network plugin that supports it. Allow required DNS and internal flows and external egress only for M5. Verify the policy from inside both a non-M5 pod and M5. Confirm browser/UI service traffic reaches the gateway and the local-only Compose path is documented.
- [ ] Coordinate SHA-tagged images, rollout, smoke checks, and rollback with Irtaza. Save cluster status and rollout/rollback outputs.

## Shared requirement and handoff checklist

Check an item after its acceptance criteria are demonstrated. Link the issue, PR, test, evaluation result, or screenshot that proves it. Each owner drives their item to closure. The other member reviews the PR and verifies the cross-service behavior.

| Requirement | Lead | Verification |
| --- | --- | --- |
| U1 · Account and profile | Nafay | Register, log in, edit the profile, and show a later run using the saved profile. |
| U2 · Discover | Nafay | Run with a niche and in general. Return ranked ideas with short reasons, verdicts, and citations from Irtaza’s gap data. |
| U3 · Live agent activity | Nafay | See the current agent, tool calls, and cumulative spend during a run. Irtaza supplies data/model events. |
| U4 · Expensive deep search | Nafay | Show the projected cost and pause. Demonstrate approval resuming the run and decline preventing the expensive action. Irtaza enforces the fetch budget. |
| U5 · Validate and clarify | Nafay | Validate a submitted idea. Ask a targeted question if its answer can affect the verdict and resume the same run after the answer. |
| U6 · Verdict card | Nafay | Show the verdict, gates, all six score slots and their evidence links or abstention reason, weights, confidence, and stability. Irtaza supplies scoring output. |
| U7 · What would make this GO? | Nafay | Offer concrete changes, apply one and save version 2 after rerunning affected scoring and the engine. Verify version 1 is still accessible. |
| U8 · Challenge | Nafay | A supported claim survives review. An unsupported claim is removed, and any affected score or verdict is recomputed. |
| U9 · History and comparison | Nafay | Reopen prior ideas and versions and compare two ideas on all six dimensions. |
| U10 · Insufficient evidence | Nafay | Show missing evidence or low confidence and the next evidence needed. Exercise the insufficient-source and insufficient-confidence cases. |
| M1, M2, M3, M8, M11, M12 | Nafay | Finish UI/gateway, persistence, workflow state machines, idea debate, deterministic verdict, and claim and input guardrails. |
| M4, M5, M6, M6i, M7, M9, M10, M10t | Irtaza | Finish scouts, controlled egress, retrieval, ingestion, trends, four scorers, model serving and offline fine-tuning. |
| M13 · AgenticOps | Both | Nafay leads traces, replay, run budgets, prompt registry integration and dashboard. Irtaza leads rubric registry, producer traces, tool budgets, evaluation and drift reports. Each versions the prompts they own. |
| M14 · Delivery platform | Both | Nafay leads GitHub PR checks and shared Kubernetes integration. Irtaza leads Jenkins and the data/model/evaluation workloads. Each owns their Dockerfiles and workload definitions. |

### Integrate in this order

- [ ] **G1 · Contract agreed.** Both sign off in a PR on the versioned schemas, run states and event format, endpoint names, error and abstention behavior, and fixtures. Decide how to identify independent sources, calculate available hours, combine features with model scores, and handle missing scores. Document which inputs force a partial or full rerun and what invalidates a cache entry. Agree on the floor/threshold interpretation and scorer-to-dimension mapping, then encode those decisions in tests.
- [ ] **G2 · Thin vertical slice.** Nafay starts Validate over the gateway with Irtaza’s fixtures, records a complete run, and serves a verdict card. Irtaza replaces fixtures with the first searchable source and scorer implementation. Run the integrated slice on Kubernetes early. Capture the exact commands so either student can repeat it.
- [ ] **G3 · Feature complete.** Integrate the real corpus and model, then run all ten user scenarios. Test mixed source failures, an interrupted/declined approval, cache invalidation after profile or rubric changes, source timeout, invalid JSON, empty source, and a poisoned page. Demonstrate profile-specific outcomes on the same idea.
- [ ] **G4 · Delivery and evaluation complete.** Reproduce local setup and a clean cluster deployment from the README. Run the PR, Jenkins, and evaluation pipelines and perform the egress, rollout, and rollback demos. Capture both passing and failing pipeline runs and keep stable baseline outputs.
- [ ] **G5 · Submission reviewed.** Both students check every row in the tables below, review the PDF together, verify the marker can access the repository, and sign the contribution table. Nafay assembles the package and the team submits it through GCR.

### Minimum shared contract

Agree on field names in the first joint PR and commit validated schemas plus sample JSON. These are the Guide §2 and §3 capabilities each side needs.

| Record or endpoint | Producer | Fields or behavior the other member depends on |
| --- | --- | --- |
| Profile and idea input to a run | Nafay | Run ID, idea ID/version or draft, mode, skills, hours per week, weeks available, team size, compute, goal, interests, profile version, and run budget. Start returns a run ID. Status and live events report pauses, decisions, spend, progress, and result. |
| `POST /fetch` | Irtaza | Source, allowed destination, run ID or job ID, and budget context in. Sanitized content and public provenance or an explicit failure out. Expose scoped errors for denial, timeout, limits and empty results. |
| `POST /search` and niche/gap results | Irtaza | Query plus date/source/niche filters in. Ranked evidence IDs such as `card_id#chunk_id`, card ID, quote, platform, URL, time metadata and independence information out. Gap items carry cited evidence IDs. |
| `POST /score` and M9 scorer results | Irtaza | Idea, profile fields needed for the rubric, dimension, rubric version, evidence and computed features in. A finite 0–5 score and 0–1 confidence with valid evidence IDs, reason and version info out, or a structured abstention. Track gate facts separately from dimension scores. |
| `POST /check` | Nafay | Claims plus cited IDs in. Per-claim supported/unsupported decision, reason and checked IDs out. |
| `POST /verdict` and `POST /whatif` | Nafay | Idea/profile version, six scoring slots, gate facts and config version in. Verdict, gate results, score/confidence if available, weights, thresholds, six slots, weakest dimension, stability and triggers, candidate changes and versions out. Applying a change creates a new idea version through the orchestrator. |
| Trace write and read, and `/metrics` | Nafay hosts and both emit | Same run ID across services. Step and parent IDs, actor, kind, timing, tokens, cost, retries, cache hit, errors and model when relevant. Nightly eval, tool, fallback and drift outputs include enough metadata to tie results to the evaluated snapshot and revision. |

### Assignment minimums to verify together

- [ ] Two students with commits and cross-reviewed PRs. Each module has its own deployable unit, and the guide calls for at least six distinct Docker images. All runtime workloads are deployed to Kubernetes. Offline training scripts and commands are versioned.
- [ ] At least 1,500 deduplicated cards from at least three public sources, at least 20 hand-written retrieval queries, and at least three independent sources across two platforms before an idea passes the evidence gate.
- [ ] LoRA or QLoRA on a 1B–3B model, at least 300 labelled examples, at least 60 checked by hand, six rubrics covering levels 0 to 5, and a base/tuned/hosted comparison. The independently labelled verdict evaluation set is excluded from model training.
- [ ] All ten user requirements verified, before-and-after verdict agreement results included in the report, one worked verdict example, at least three short decision records, a signed contribution table, and a report within the ten-page limit excluding screenshots.

### Submission proof ledger

Keep screenshots as the corresponding feature or demo passes. Add a one-line caption stating what each screenshot proves.

| Required proof or deliverable | Owner |
| --- | --- |
| GitHub access for markers, README, app and job code, Dockerfiles, workflows, Jenkinsfile, Kubernetes manifests, rubrics, evaluated data and fine-tuning scripts | Nafay assembles. Each owner verifies their files and commands. |
| Protected main, PR with required checks, intentional merge-conflict PR and resolution, and passing and failing GitHub Actions runs | Nafay captures. Irtaza reviews and participates in the conflict exercise. |
| Passing and failing Jenkins runs | Irtaza |
| All pods running, rollout and rollback, M5 external egress passing and non-M5 external egress failing | Nafay captures. Irtaza verifies M5 and the data workloads. |
| UI showing profile, Discover, verdict card, Challenge, what-if version 2, and INSUFFICIENT EVIDENCE | Nafay |
| One end-to-end trace and the dashboard | Nafay |
| Drift report, retrieval results, and fine-tuning comparison | Irtaza |
| PDF report up to 10 pages excluding screenshots. Include summary and architecture changes, module diagram, verdict rules and rubrics, before/after tuning matrices, a worked verdict, platform and measured resource limits, known limits and next steps. | Nafay drafts and assembles. Both contribute limitations and measured resource evidence. |
| Report sections for knowledge base sources, counts and retrieval, fine-tuning data and settings, comparison and one case where it did not help, plus AgenticOps results | Irtaza drafts. Nafay provides live trace, replay, budget and dashboard results. |
| AI-usage log including tool, request, edits and why, at least three short design decision records, and a signed contribution table consistent with pull requests and commits | Both log their work. Nafay writes two decision records and Irtaza writes at least one. Both sign and check the table. |

## References

- Assignment description (local `Project.pdf`), sections 2–6.
- Setup and reference guide (local `Project_Guide.pdf`), sections 2–11.
- [Irtaza’s work plan](Irtaza_Abid_24i-3085.md).
