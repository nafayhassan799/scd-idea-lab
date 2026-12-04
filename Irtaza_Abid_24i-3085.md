# CS4032 semester project — Irtaza Abid (24i-3085)

**Project** — Idea Generator with Go / No-Go<br>
**Partner** — Nafay Hassan (24i-3095)<br>
**Part** — Public evidence, retrieval, validation scoring, and model evaluation

## Product we are building

A student saves skills, hours per week, available weeks, team size, compute, interests, and a goal (startup, portfolio, or course project). **Discover** finds niches that fit the profile, proposes ideas grounded in public evidence, and ranks the ideas that survive agent debate and validation. **Validate** evaluates a submitted or discovered idea for that student. It returns GO, PIVOT, NO-GO, or INSUFFICIENT EVIDENCE with an explanation, citations, and a stability indicator. The same idea can get a different result for a different profile.

Models supply six scores on a 0–5 scale with confidence and evidence IDs. Nafay’s deterministic engine checks evidence, hours, risk, and duplicates before applying configurable weights and thresholds. The evidence gate requires three independent sources across at least two platforms. Our pipeline must preserve enough provenance for the engine to distinguish independent sources from repeated mentions.

## My work

| Work package | Planning points | What I own and how we verify it |
| --- | ---: | --- |
| M4 + M5 + M6i · Scouts, Tool Layer, and ingestion | 11 | Implement scheduled Kubernetes scouts and on-demand scouting against at least three permitted public sources. M5 owns internet access, domain allow-list, rate limits, robots.txt checks where applicable, back-off, caching, sanitization, and fetch budgets. Ingestion cleans, deduplicates, chunks, embeds, and indexes at least 1,500 public idea cards and reruns without duplicates. Retain URLs, platform, source and time metadata, and a reproducible data snapshot. Test source failures and sanitize fetched text that targets the model. |
| M6 + M7 · Knowledge base, retrieval, and trends | 9 | Implement keyword and vector retrieval with reranking and date, source, and niche filters. Return stable card/chunk IDs, quotes, provenance and URLs. Track freshness and coverage. Cluster and name niches, build monthly time series, classify rising, flat, and saturated niches, and expose gaps for Discover. Run at least 20 hand-written retrieval queries, record a baseline, and provide a CI check that fails when quality falls below it. |
| M9 · Four parallel validation scorers | 8 | Implement the four scorers with their own schemas and tools. Combine computed features with rubric-based model judgment. Provide six dimension scores or explicit abstentions. Require real evidence IDs, score, confidence, reason, and model and rubric versions. Return effort estimates, source independence and platform counts, legal/safety blockers, and same-user duplicate candidates for M11. |
| M10 + M10t · Fine-tuning and serving | 12 | Write six versioned rubrics with anchors and at least one worked example for each score level from 0 to 5. Prepare and version the dataset, run LoRA or QLoRA on a 1B–3B model, record training settings and commands, and serve it in its own container. Check output against the scoring schema, retry invalid output once, then fall back to a hosted model through M5 and trace the fallback. Use a release asset or registry for weights. Compare the base, tuned, and hosted models on hand-checked examples. |
| M13 evaluation + M14 delivery and submission | 10 | Build the verdict and behavior evaluation harness, baseline and Kubernetes Job, plus post-ingestion drift reports. Own the Jenkinsfile and run build/tag, push, test-cluster deploy, smoke tests, and nightly evaluation. Supply manifests for the data, scorer, and evaluation workloads. Contribute the manual evaluation, report sections, and screenshots listed below. |
| **Total** | **50** | Points estimate relative effort. Compare actual work after the first integrated run and rebalance any work package that grows substantially. |

### Evidence, scoring, and evaluation details

- Shortlist three compliant sources, with Hacker News, GitHub, and Product Hunt as candidates pending access and usage checks. Use official APIs where available. Respect rate limits and permitted usage, store public fields only, and keep credentials out of Git. Route every hosted scoring call through M5 as well.
- Use this starting mapping from four workers to six dimensions: **Demand and Pain** produces demand and pain, **Competition and Differentiation** produces competition and differentiation, **Feasibility** produces feasibility and learning/portfolio value, and **Risk** produces risk. Confirm the mapping with Nafay when agreeing on the internal scoring contract.
- Produce at least **300 scoring examples** across all six dimensions and score levels, with at least **60 checked by hand** in total. Record the reviewer and any corrections. Split by idea, with no idea shared across train and test, and preserve the hand-checked examples for evaluation. Keep all ideas from the separate verdict-tuning set out of model training.
- Compare models using mean absolute error, percentage within one point of human labels, valid JSON rate, valid evidence ID rate, latency, and cost per score. Document at least one case in which fine-tuning did not improve the result. Version the prompts and rubrics and trigger evaluation when they change.
- Run labelled verdict evaluation for agreement, the confusion matrix, and GO-on-human-NO-GO errors. Check tool use, evidence citations, budgets, and injection resistance. Cover invalid scorer JSON, tool timeout, empty source, and a poisoned page using recorded responses. Report freshness, niche coverage, and verdict distribution drift after each ingestion.

## Interface with Nafay

Agree on shared, versioned JSON schemas before implementing the thin end-to-end run. Validate request and response schemas. Endpoint names can change together if documented. Each service exposes `/health` and `/ready`.

| I provide | I consume from Nafay |
| --- | --- |
| `POST /search` with date, source, and niche filters, returning ranked evidence IDs, card IDs, quotes, platforms, and URLs. Niche, trend, and gap outputs from M7. Scheduled and on-demand scouting. | The idea, versioned student profile, run ID, budget context, and the internal request to scout when evidence is thin. |
| Six evidence-backed scores or explicit abstentions from four parallel scorers. Scores include confidence, computed features, cited IDs, reason, rubric version, and model version. Evidence-backed effort estimate, source independence and platform counts, blockers, and duplicate candidate details. M10 exposes `POST /score`. | Orchestrator requests with the idea, profile, and retrieved evidence, plus the state transitions for clarification, stopping, approval, and resume. |
| Run-linked agent, tool, and model trace events with cost, tokens, latency, retries, cache and fallback status. Evaluation baselines and drift outputs. | `POST /check` for claim verification, `POST /verdict` and `POST /whatif` for deterministic decisions, trace write/read APIs, and `/metrics`. |
| Jenkins delivery, nightly evaluation, and Kubernetes workload files for scouts, ingestion, retrieval, trend analysis, scoring and model serving, M5, and evaluation. | Shared Kubernetes namespace, ingress and egress conventions, protected GitHub PR checks, local Compose entry point, and smoke-test endpoints. Coordinate the M5 selector and exact NetworkPolicy allow rules together. |

## Work sequence

1. Create the repository with Nafay, link issues to PRs, and agree on the evidence and scoring schemas. Provide recorded evidence and scorer responses for a normal validation case and a thin-evidence case so both sides can build in parallel.
2. Connect a small seed dataset and a single permitted source through M5, ingestion, and search. Integrate the scorer contract and get this slice onto Kubernetes with Nafay before scaling collection and training.
3. Expand to the three-source corpus. Finish trends, retrieval evaluation, the labelled data, fine-tuning, and fallback. Connect drift and scoring metrics to the dashboard. Bring up Jenkins and schedule nightly checks against the baseline.
4. Run the full evaluation on the shared labelled ideas. Review failures with Nafay, verify both workflows, capture submission evidence, and finish the report.

Provide a separate deployable unit per module and use non-root, pinned, commit-SHA-tagged images. Set probes on services and measure resource requests and limits on the test cluster. Configure Jenkins registry and cluster access with credentials stored outside Git. Stop delivery on a failed stage and coordinate rollback with Nafay if smoke tests uncover a bad rollout.

## Manual work and submission

- Draft **10 of the 20** hand-written retrieval queries and author **at least 150 of the 300** scoring examples with hosted-model assistance if used. Hand-check **at least 30 examples** and record corrections. Organize the combined dataset and track the idea-level split. Label shared verdict-tuning ideas independently before reconciling disagreements with Nafay. Include clear GO, clear NO-GO, borderline, and thin-evidence cases.
- Write the report’s knowledge base, fine-tuning, and AgenticOps sections. Give Nafay corpus counts, retrieval quality, model comparisons, before/after verdict evaluation results, drift measurements, and measured resource requests and limits for my services.
- Capture passing and failing Jenkins runs, retrieval evaluation, the fine-tuning comparison, and a drift report. Add one-line captions. Help Nafay demonstrate that M5 can reach the internet and a non-M5 pod cannot. Co-create and document the intentional merge-conflict PR.
- Maintain my AI-usage entries and write at least one short design decision record. Both students commit code, review each other’s PRs, sign the contribution table, and prepare to explain the whole system. The table must match the Git history.
- Review the GCR package together. It includes a marker-accessible repo link and runnable README, code and deployment files, rubrics, evaluation and fine-tuning materials, the PDF report of at most 10 pages excluding screenshots, captioned evidence, the AI-usage log, at least three decision records, and the signed contribution table.

## Irtaza’s implementation checklist

### I1 · Controlled sources and Tool Layer (M4, M5)

- [ ] Confirm access and permitted usage for three public sources. For each, record the official API or permitted page, rate limits, robots.txt handling where applicable, and any credentials needed. Use a clear User-Agent as appropriate. Keep API keys outside Git and retain only public data needed for an idea card.
- [ ] Implement `POST /fetch` with source and domain allow-lists, redirect checks against the allow-list, timeouts, per-source back-off and rate limits, a cache, and sanitization for fetched text that contains instructions aimed at models. Route both scouting and hosted scoring through M5. Test that denied destinations and unapproved over-budget operations are blocked.
- [ ] Build per-source scouts that use M5 and can run on demand during validation or on a schedule as Kubernetes CronJobs. Handle empty results, API limits, timeouts and partial source outages. Expose which collectors returned fresh, stale or unavailable results. Send run-linked metrics and trace events.

### I2 · Ingestion, retrieval and niche analysis (M6i, M6, M7)

- [ ] Normalize each record to an idea card with stable ID, name, summary, problem, customer, niche tags, stage/funding where available, public source and URL, publication/fetch dates and cleaned text. Store card provenance separately as needed. Preserve duplicate source relationships so copied, syndicated, or repeatedly fetched posts cannot inflate independence counts.
- [ ] Make ingestion repeatable. Deduplicate, chunk, embed, and index at least 1,500 cards from at least three sources. Preserve card-to-chunk and card-to-source relationships. Store ingestion runs and counts (added, dropped and errors). Keep a reproducible snapshot that the system can use during source outages. Rerun ingestion and verify duplicate counts stay flat.
- [ ] Implement hybrid keyword and vector search with reranking and date/source/niche filters. Return stable card and chunk IDs, quotes, platforms, original URLs and retrieval timestamps from `POST /search`. Use Redis TTL for retrieval caching and include cache hits in trace events. Invalidate or scope cached results by the relevant index version and query/filter inputs.
- [ ] Combine 10 hand-written queries from each partner. Record relevance judgments, the retrieval metric and baseline, and a reproducible test command. Work with Nafay to make the required PR gate fail below the baseline. Capture the results for the report and show evidence ID and link integrity.
- [ ] Cluster cards into named niches, keep monthly launch and mention time series, classify rising, flat and saturated niches, and compute recurring pain and feature gaps. Give Nafay a stable niche/trend/gap contract with evidence IDs and timestamps. Test that the gap data can support an idea shown in Discover.

### I3 · Scorer and evidence contracts (M9)

- [ ] Build four independently testable workers that Nafay can run in parallel. For each, define the rubric and input/output schemas, allowed evidence and tools, and computed features. Produce all six dimension slots using the starting mapping in this plan, then confirm it in contract tests with Nafay.
- [ ] For each scored dimension return score in 0–5, confidence in 0–1, evidence IDs, computed features, reason, rubric version and model version. Reject fabricated or unresolved citations. Emit an explicit abstention with the reason if the evidence requirement is unmet. Verify every emitted citation resolves to the same supporting quote and public URL shown in the UI.
- [ ] Supply the facts Nafay’s deterministic engine needs: independent evidence count, platform count, estimated build hours, legal/safety blockers, and any duplicate’s name, target user and core features. Document how features and model judgment combine for each dimension and how the student profile informs feasibility and learning.

### I4 · Rubrics, model data, training and serving (M10, M10t)

- [ ] Commit a versioned rubric per dimension with an anchor and worked example for every integer score from 0 to 5. Specify the input, features and output contract. Keep a prompt/rubric version history and identify the exact versions used in evaluation and each score.
- [ ] Merge both students’ 150-example contributions into JSONL with rubric prompts, idea, evidence and structured assistant responses. Ensure all six dimensions and score levels are represented. Combine both 30-example hand checks, mark reviewed examples and fixes, and keep those examples for evaluation. Verify training and test have disjoint idea IDs. Exclude every idea in the separate verdict-tuning set from training.
- [ ] Train a 1B–3B open model with LoRA or QLoRA on a free GPU where feasible. Record the base model, library and commands, rank, learning rate, epochs, batch size, and validation loss. Merge the adapter for serving and record any quantization. Publish large artifacts in the chosen registry or release storage and point to them from the README.
- [ ] Serve the tuned model in its own container with `POST /score`, `/health` and `/ready`. Validate each response and cited evidence set, retry invalid output once, then use the hosted fallback through M5. Record chosen model, latency, tokens, cost and fallback status. Test the fallback path with recorded invalid output and measure deployment resources.
- [ ] Evaluate base, fine-tuned and hosted models on the same hand-checked test examples. Report MAE, share within one point, valid JSON, valid evidence IDs, latency and cost per score with documented denominators. Include at least one case where fine-tuning did not help.

### I5 · Evaluation, drift, Jenkins and module deployments (M13, M14)

- [ ] Create the verdict evaluation set with profiles and shared human labels for clear GO, clear NO-GO, borderline and thin-evidence cases. Each partner labels independently before reconciliation. Record who labelled each case. Keep the set separate from scorer training and work with Nafay to compare original and tuned rules.
- [ ] Build harness output for agreement, confusion matrices and the count of GO decisions on human-labelled NO-GOs. Check expected tool use, citation validity, enforced budgets and resistance to instructions in fetched text. Use recorded responses for invalid scorer JSON, a tool timeout, an empty source, and a poisoned page. Run evaluation as a Kubernetes Job and nightly in Jenkins, with saved baselines and results.
- [ ] Emit data freshness, niche coverage and verdict distribution shifts after ingestion. Include run ID, timestamp, dataset revision and comparison baseline. Provide a drift artifact Nafay’s dashboard can surface, and capture a report for submission.
- [ ] Keep Dockerfiles and workload files for the teams’ data and model modules. Deploy scouts and scheduled ingestion/freshness checks as CronJobs, one-off model import/evaluation as Jobs where applicable, and long-running modules as Deployments/Services. Coordinate persistent storage, service health and readiness, resource measurement and the M5 egress label with Nafay.
- [ ] Commit a Jenkinsfile covering checkout, build, commit SHA tags, registry push, test-cluster deployment, rollout and smoke checks, plus nightly baseline evaluation. Configure container access to the build engine and store the cluster kubeconfig as a Jenkins credential. Use SCM polling or a suitable webhook route. Show a failed build stops before deployment and document the smoke-test failure and rollback path with Nafay.
- [ ] Run and capture one passing and one failing Jenkins run, matching tested commits to their images. Save the commands and outputs needed to repeat the deployment, model comparison, retrieval gate, and drift report.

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
- [Nafay’s work plan](Nafay_Hassan_24i-3095.md).
