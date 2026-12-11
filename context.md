# Idea Lab implementation handoff

Read this first at the start of each phase. The current status is under [Post-merge submission continuation](#post-merge-submission-continuation) and the [final requirements checklist](docs/submission/final-requirements-checklist.md). Sections A–K and earlier phase handoffs are historical snapshots; their branch heads, pending items and counts may have been superseded.

## A. Project overview

FAST NUCES CS4032 Software Construction and Development. Idea Lab proposes student-profile-specific ideas in Discover and evaluates submitted ideas in Validate. Evidence-backed model scores feed the deterministic GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE decision.

Authoritative local specifications are [Project.pdf](../Project.pdf) and [Project_Guide.pdf](../Project_Guide.pdf). The controlling local responsibility documents are [Irtaza's original plan](../Irtaza_Abid_24i-3085.md) and [Nafay's original plan](../Nafay_Hassan_24i-3095.md). Keep all four in the enclosing Project directory. The repository already has committed planning copies for [Irtaza](Irtaza_Abid_24i-3085.md) and [Nafay](Nafay_Hassan_24i-3095.md). The local originals and committed copies have different file hashes. The PDFs remain local.

- Irtaza Abid (24i-3085) owns M4, M5, M6, M6i, M7, M9, M10, M10t, M13 evaluation and drift and data/model producer traces, and M14 Jenkins and data/model workload delivery.
- Nafay Hassan (24i-3095) owns M1, M2, M3, M8, M11, M12, M13 runtime telemetry, replay and dashboard, and M14 GitHub Actions, repository governance and shared Kubernetes.

Keep the recorded application runnable while replacing data and model fixtures in staged feature branches. Academic completion requires Kubernetes for all runtime modules, a 1,500+ card deduplicated corpus from three or more permitted sources, 20+ retrieval queries, source independence across platforms, a 1B–3B LoRA or QLoRA scoring model, 300+ scoring examples with 60+ hand-checked, evaluation and drift, GitHub Actions and Jenkins, cross-reviewed PRs, and submitted report and evidence. The verdict gate requires three independent sources across at least two platforms.

## B. GitHub and version control

- [Repository](https://github.com/nafayhassan799/scd-idea-lab), base `origin/main` at `4578eed717b2f9a5f0a69cd35702aed9996fea1d`.
- Branch `feat/irtaza-scouts-tool-layer`, [issue #3](https://github.com/nafayhassan799/scd-idea-lab/issues/3). The authenticated account is `izumi622` with `WRITE` permission. The repository-local author uses Irtaza's supplied name and the GitHub-associated noreply address for the verified account. The earlier global identity was a generic bot.
- Implementation commits `3dad51007a6366b81ba37bc4d364591f723480b4` (M5), `504b3c9de684ab4b69a6c907a2899739352d56b9` (M4 and Compose), `cbe878df689fb624b5c38cefc1529376baf6e9bc` (tests and smoke), and `1a44b2639ebc727882a3ad77ec1f2cf1e51c88e0` (outage, link and cache handling refinement).
- The initial checkout confirmed open PRs [#1](https://github.com/nafayhassan799/scd-idea-lab/pull/1) for gateway rate limits and [#2](https://github.com/nafayhassan799/scd-idea-lab/pull/2) for verdict cache. Both are Nafay's branches. Main reported `protected: false` and the rule list was empty when checked on 2026-12-05. Main received no Phase 1 changes. Repository governance remains with Nafay.
- [PR #5](https://github.com/nafayhassan799/scd-idea-lab/pull/5) opened from the feature branch to `main`, linked to issue #3 and requested review from `nafayhassan799`. The feature branch tracks `origin/feat/irtaza-scouts-tool-layer`. The initial PR revision `3df0669e44f6d521f2b696e764cd0b9fbef4c06e` was verified with `git ls-remote`. Run `git status --short --branch`, `git rev-parse HEAD` and `git ls-remote --heads origin main feat/irtaza-scouts-tool-layer` for the current sync state. There were no pre-existing uncommitted changes. See the PR's Checks tab for its latest remote verification.

## C. Implementation status

| Module | Observed status and verification map |
| --- | --- |
| M1 | Gateway and React UI work against accounts and recorded workflows, with auth, request validation and UI states. Shared Redis rate limiting is in PR #1. See `services/gateway`, `services/ui`, `tests/test_accounts_integration.py`, and UI tests. |
| M2 | Postgres registration, sessions, profiles, runs, history and versions implemented. Verdict cache is in PR #2. Retrieval cache pending. See profiles and orchestrator repositories, their migrations and accounts/workflow tests. |
| M3 | Recorded Discover and Validate, durable clarification and approval checkpoints, leasing, comparison and reruns. Live evidence and scoring coordination pending. See `services/orchestrator` and the accounts/workflow tests. |
| M4 | Three live provider collectors behind M5, `POST /scout`, job CLI, normalized records and source status. Kubernetes CronJob and application integration pending. See `services/scouts` and `tests/test_source_services.py`. |
| M5 | Versioned named fetches, DNS-pinned HTTPS, robots checks, durable budget and source policies, cache, sanitization and traces. Kubernetes NetworkPolicy, live M3 approvals and hosted inference pending. See `services/tools`, `contracts/scouting.py`, and `tests/test_source_services.py`. |
| M6 | Hybrid KB, vector storage, reranking, typed evidence retrieval and retrieval baseline pending. |
| M6i | Ingestion, deduplication, snapshot, embedding and indexing pending. |
| M7 | Niche clustering, trends, gaps and monthly statistics pending. |
| M8 | Recorded catalog and limited debate behaviors exist. Live gap citations and full debate pending. See `services/ideation`, orchestrator discovery and `tests/test_ideation.py`. |
| M9 | Fixtures cover six scoring slots. Four live scorers and real evidence-backed gate facts pending. See `contracts/verdict.py` and `contracts/fixtures`. |
| M10 | Tuned scorer service, hosted fallback and inference evaluation pending. |
| M10t | Rubrics, labelled data, split, training and artifacts pending. |
| M11 | Deterministic verdict and what-if endpoints, versioned rules and sensitivity tests implemented. Labelled tuning and cluster configuration pending. See `services/verdict`, `config/verdict-rules.json`, and `tests/test_verdict.py`. |
| M12 | Recorded claim and objection checks implemented. General evidence entailment and full prompt/tool guardrails pending. See `services/critic` and `tests/test_critic.py`. |
| M13 | Owner-scoped recorded run traces, measured verdict latency, saved-input replay and dashboard present. New producer logs are independent of dashboard storage. Trace ingestion, registry integration, retrieval evaluation, verdict harness and drift pending. |
| M14 | Existing GitHub Actions backend, UI, integration and eight service image builds. Two separately built Phase 1 images and local Compose added. Protected checks, image scans, Jenkins and Kubernetes release work pending. |

| Requirement | Status | Existing code and test evidence |
| --- | --- | --- |
| U1 Account and profile | Implemented against Postgres | Profiles, gateway and profile screens. Accounts test exercises saved-profile effect on later verdicts. |
| U2 Discover ranked ideas | Recorded | Ideation and orchestrator discovery, Discover screen, ideation and accounts tests. Live niche and scoring pending. |
| U3 Live activity and spend | Recorded workflow activity and live latency | Validation events, AgenticOps and dashboard. Accounts and browser scenarios. Phase 1 source logs have no dashboard ingestion. |
| U4 Deep-search approval | Recorded UI flow and separately implemented M5 enforcement | Orchestrator guidance, accounts/browser approval scenarios, M5 approval and race tests. M3-to-M5 approval bridge pending. |
| U5 Submit and clarify | Recorded scoring | Gateway, orchestrator and guided clarification tests. Live retrieval/scoring pending. |
| U6 Verdict card | Deterministic engine with fixture score inputs | Verdict engine and UI display tests. Live citations and model scores pending. |
| U7 Apply a what-if | Recorded rerun | Orchestrator revisions, M11 and accounts/browser history/version tests. Live selective scoring pending. |
| U8 Challenge | Recorded claim checks | Critic, orchestrator challenges, critic and accounts/browser tests. General verification pending. |
| U9 History and comparison | Implemented against Postgres | Gateway, orchestrator and six-dimension UI, with accounts and browser coverage. |
| U10 Insufficient evidence | Deterministic abstention with recorded evidence | Thin fixture, verdict tests, guided decline path and browser tests. Live thin retrieval and abstention pending. |

## D. Architecture

Browser → M1 gateway → M2/M3/M13. M3 consumes recorded M8 proposals and M9 score-shaped fixtures, queries M12 for recorded claim/objection checks, and sends the versioned profile, six score slots, evidence references and gate facts to M11. Postgres stores user and run state. Existing tooling and routes are described in [README](README.md) and the shared scoring shape is in [the verdict contract](docs/verdict-contract.md).

Phase 1 is a separate internal path: issuer → M5 budget enrollment, caller → M4 `/scout` → M5 `/fetch` → HTTPS official APIs. Both expose health and readiness. M4 CLI reaches M5 for pre-enrolled jobs. `contracts/scouting.py` defines all messages and stable raw record provenance. The [scouting API document](docs/scouting-contract.md) provides request examples, response fields, errors, trace structure, source limits and the M3/M13 integration checklist.

- A M5 scope is one `{"kind":"run","id":"run-90"}` or job identity. The dedicated budget credential can enroll budgets or apply one expansion with an approval ID. Caller-provided limits have no effect on fetches. M5 counts steps and upstream attempts including retries and robots checks. All current provider calls are free.
- M4 can only dial the internal `tools:8000` service or its loopback local counterpart. M5 uses fixed origins and HTTPS paths, validates every DNS result, pins the numeric peer while verifying the TLS hostname, bounds body size and time, and suppresses redirects. Fetched text is untrusted. The sanitizer drops recognized model-directed instructions. Keep tools, instructions and evidence distinct in M12.
- The raw record ID, canonical source URL, related links, normalized text, timestamp and hash support future card/chunk identity. M6i must establish cross-source deduplication before M6 sets `independent_source_id`. No authoritative independence or card ID is assigned by M4.

## E. Technology and environment

- Development host Windows, PowerShell, Git 2.53.0.windows.2, GitHub CLI, Python 3.13.9 in the host development venv, Node 24.14.0 and npm 11.9.0. The repo expects Python 3.12 and Node 24.15+ on the Node 24 line. Docker application Python is 3.12.10 for M4 and M5; GitHub Actions uses 3.12. npm emitted an engine warning for the local Node version.
- Phase 1 pins FastAPI 0.165.0, Pydantic 2.14.4, Uvicorn 0.55.0 and their runtime dependencies via `services/verdict/requirements.txt`. M4 additionally pins httpx2/httpcore2 2.17.0 and truststore 0.10.5. Development uses Ruff 0.17.6 and mypy 2.4.1. The UI lockfile pins React 19.3.1, Vite 8.4.1, Vitest 5.1.2 and Playwright 1.65.2.
- `TOOLS_FETCH_TOKEN`, `TOOLS_BUDGET_TOKEN` and `SCOUTS_API_TOKEN` are distinct 32+ character credentials with empty examples. `TOOLS_GITHUB_TOKEN` is optional for public search. `TOOLS_STATE_DB` defaults to `.scd-tools/state.sqlite3` on the host. `SCOUTS_TOOLS_URL` defaults to `http://127.0.0.1:8008` locally and `http://tools:8000` in Compose. `SCD_SCOUT_IMAGE_TAG` defaults to `local`; use a code SHA for verification builds. Other environment settings are unchanged in [.env.example](.env.example).
- M5 SQLite initializes WAL-mode tables for budgets, source reservations, rate-limit embargo, bounded result cache and checked robots policies. It uses write transactions for concurrent budget and rate reservations. Run one M5 instance with a persistent local volume. Independent replicas require a shared ledger. Existing Postgres migrations under profiles and orchestrator own application data and are unaffected.

## F. Docker

Compose v2.38.2-desktop.1 and Docker Desktop engine 28.3.2. The Phase 1 Compose file is `docker-compose.scouting.yml`. Both builds use root context `.`, `python:3.12.10-slim`, two stages, UID 10001 and readiness-based health checks. Live liveness and readiness endpoints are available on port 8000 inside each container.

| Compose service | Host port | Container DNS and port | Network and persistence |
| --- | --- | --- | --- |
| tools | 127.0.0.1:8008 | tools:8000 | scout-internal and scout-egress, tools-state at /var/lib/scd-tools |
| scouts | Internal Compose service | scouts:8000 | scout-internal marked internal, stateless |

The original Compose project contains ui, gateway, postgres, profiles, orchestrator, verdict, critic, ideation and agentops on the default project network. UI binds host 8004 to 8080 and gateway binds host 8002 to 8000. Standard backend services use internal port 8000 and Postgres uses 5432 with `profiles-data`. The regression override maps Postgres to a random loopback port. Redis and vector storage remain outside base Compose.

Build and start with `docker compose -p scd-phase1-scout -f docker-compose.scouting.yml up --build --wait --wait-timeout 60` after setting the three local service credentials and `SCD_SCOUT_IMAGE_TAG`. `docker compose ... config --quiet` validated the Compose file. Docker Desktop did not publish a loopback port for a service attached only to the internal network, so the final configuration leaves M4 internal and uses `docker exec` for the host-driven smoke.

| Final local build | Verified image ID |
| --- | --- |
| `scd-tools:1a44b26` | `sha256:79f28ef15090b0d06dba1eacdd1e6b1b1d169749d4d83e4ee119bb8f5f0c43db` |
| `scd-scouts:1a44b26` | `sha256:77e161de968b54c1c8840425a66382b89bebe104d891c035fc82972568cbe849` |

The base image resolved to `sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db`. Both final local images were inspected as UID 10001. Registry publication and image scanning are pending.

## G. Kubernetes

No Phase 1 Kubernetes resources applied. The host has kubectl and an existing context `rahbar-a3`; no workload changes were made there. Coordinate a dedicated namespace and NetworkPolicy-enforcing cluster with Nafay. The guide uses `idea-validator`. Cluster probe, resource sizing, storage/Secrets, CronJob admission, egress, rollout and rollback evidence are pending M14.

## H. Jenkins and CI/CD

No Jenkins setup or runs. Existing `.github/workflows/pr-checks.yml` covers backend lint/types/tests, the browser/gateway/Postgres job, UI component and build checks, and the original image matrix. Default backend test discovery includes the new source tests. The existing image matrix is Nafay's. Coordinate inclusion of the additional images, scans, retrieval and manifest gates and actual GitHub required checks. Jenkins delivery, nightly evaluation and credential IDs will be documented after setup.

## I. Data and AI

The allowed sources and operational limits are recorded in [the source policy](docs/scouting-contract.md). Hacker News Show HN provides launch records, GitHub provides public repository descriptions, and npm provides public package descriptions. Phase 1 retains public metadata and source pointers, with exact-content hash and crosslinks for future deduplication. This is bounded live collection, separate from synthetic tests and the earlier recorded verdict fixtures.

No ingested or deduplicated idea cards, vector store, embeddings, reranking, labelled queries, rubric training data or model artifacts exist from this phase. Public source smoke counts are recorded below. Review source licensing for corpus redistribution and model training before publishing exported or trained assets.

## J. Testing and verification

Executed repository verification in the development environment:

```powershell
& .venv/Scripts/python.exe -m pip install -r requirements-dev.txt
& .venv/Scripts/python.exe -m ruff check .
& .venv/Scripts/python.exe -m mypy contracts services
& .venv/Scripts/python.exe -m pip check
& .venv/Scripts/python.exe -m unittest discover -s tests -p test_source_services.py -v
& .venv/Scripts/python.exe -m unittest discover -s tests -v
docker compose -p scd-phase1-pg -f docker-compose.yml -f tests/compose.postgres.yml up -d --wait --wait-timeout 45 postgres
docker compose -p scd-phase1-pg -f docker-compose.yml -f tests/compose.postgres.yml port postgres 5432
docker compose -p scd-phase1-scout -f docker-compose.scouting.yml config --quiet
docker compose -p scd-phase1-scout -f docker-compose.scouting.yml up --build --wait --wait-timeout 60
& .venv/Scripts/python.exe -m tests.smoke_scouting --scouts-container scd-phase1-scout-scouts-1
docker compose -p scd-phase1-scout -f docker-compose.scouting.yml exec -T scouts python -m services.scouts.cli --job-id <admitted-job-id> --limit 2 --query 'task scheduling'
docker stats --no-stream scd-phase1-scout-tools-1 scd-phase1-scout-scouts-1
```

- Ruff passed, mypy checked 47 source files and pip found no broken requirements. The focused suite passed all 20 tests on the host and in the Python 3.12 image using `docker run --rm --network none --mount "type=bind,source=$PWD,target=/app,readonly" scd-scouts:1a44b26 python -m unittest discover -s tests -p test_source_services.py -v`. Those tests use synthetic responses.
- Initial full Python suite before the final outage regression ran 53 tests, passing 40 and skipping 13 with no Postgres or gateway test URL. The complete host run later passed all 54 with no skips against disposable Docker Postgres. It used the regression override for a random Postgres loopback port, the documented host API entry points with ports 8100–8107, and test variables `SCD_TEST_DATABASE_URL` and `SCD_TEST_GATEWAY_URL`. The local gateway at port 8102 served the original recorded workflows.
- In `services/ui`, `npm.cmd ci`, `npm.cmd test` (2 tests), and `npm.cmd run build` passed. npm warned that jsdom and w3c-xmlserializer require a newer patch on Node 24. Playwright `node node_modules/@playwright/test/cli.js test` passed all seven scenarios on installed Chrome 158 against the Vite server at port 8104. The configuration used `SCD_UI_URL` and `SCD_BROWSER_EXECUTABLE`.
- On 2026-12-05 at 13:09 PKT, the Docker smoke returned HTTP 200 from both health and readiness endpoints and collected two real records each from Hacker News, GitHub and npm, with no source errors. M5 logged six upstream attempts, including the HN robots check, across five fetch steps. Scope `smoke-8f7380c3bc074e6c94415c88e995f158`. Examples were HN `50771191` and `50762625`, GitHub `28782747` and `54828252`, npm `@types/wicg-task-scheduling` and `@math.gl/tasks`. Phase 2 corpus count remains zero.
- After rebuilding code SHA `1a44b26` and recreating both containers, `python -m tests.smoke_scouting --scouts-container scd-phase1-scout-scouts-1 --query 'workflow scheduling'` also passed at 13:13 PKT. It produced two records per source, using persistent cache for HN and live requests for GitHub and npm. Five fetch steps, two upstream attempts, and no source errors. Scope `smoke-7ee3804573084218988e09b751244a39`.
- The separately enrolled CLI job returned the same six records, with five traced M5 cache hits and zero upstream attempts. Direct M4 connection to the GitHub API failed DNS. A connection to the numeric address resolved inside M5 failed from M4 with `[Errno 101] Network is unreachable`. This verifies local Compose isolation only.
- In that bounded run M5 fetch traces ranged from 743 to 1708 ms on upstream work and 6 to 68 ms on cache hits. An idle `docker stats --no-stream` sample showed M5 using 42.21 MiB and M4 45.19 MiB. These are smoke measurements, with no load test or Kubernetes sizing performed.
- The duplicate full original stack build started with `docker compose -p scd-phase1-regression -f docker-compose.yml -f tests/compose.postgres.yml up --build --wait --wait-timeout 90`. It was stopped during dependency download after the host-run stack passed the Python and browser regressions against Docker Postgres. The isolated local Postgres and Phase 1 services were stopped afterwards. Their test volumes and images were retained.

## K. Handoff

Implemented separate M4 and M5 services, versioned contracts and auth, SQLite-backed budgets, controlled source HTTP, adapters, partial outage handling, traces, CLI, Docker and deterministic tests. Updated README and [AI-usage log](docs/ai-usage.md). The [decision record](docs/decisions/0002-controlled-source-operations.md) awaits student review.

The change set covers `contracts/scouting.py`, `services/source_api.py`, `services/tools/{Dockerfile,requirements.txt,fetcher.py,main.py,sources.py,state.py,transport.py}`, `services/scouts/{Dockerfile,requirements.txt,cli.py,client.py,collect.py,main.py}`, `tests/{test_source_services.py,smoke_scouting.py}`, `docker-compose.scouting.yml`, `requirements-dev.txt`, `.dockerignore`, `.env.example`, `.gitignore`, `README.md`, `docs/{ai-usage.md,scouting-contract.md,decisions/0002-controlled-source-operations.md}`, and this handoff.

Phase 2, only after instruction: agree on stable card, chunk and independence IDs with Nafay, add idempotent ingestion and reproducible source snapshots, choose an embedding and vector-store approach, and expose a minimal searchable live slice using these records. Then scale to 1,500+ deduplicated cards across three sources, measure the 20-query retrieval baseline and coordinate the quality gate and M3/M13 integration. Keep the original workflow fixtures for reproducible regressions.

## Phase 2 handoff

Phase 2 implements M6i ingestion and M6 search. [PR #7](https://github.com/nafayhassan799/scd-idea-lab/pull/7) closes [issue #6](https://github.com/nafayhassan799/scd-idea-lab/issues/6) when merged. [PR #5](https://github.com/nafayhassan799/scd-idea-lab/pull/5) was open at `1c9cc1f6f99c38a02044c1a6b82a150e03386328` when Phase 2 opened. The feature branch `feat/irtaza-ingestion-rag` tracks its origin branch, and PR #7 targets `feat/irtaza-scouts-tool-layer`. When Phase 1 lands in main, update the stack as needed and retarget PR #7 to main. Preserve Phase 1's review history and Nafay's `codex/kubernetes-baseline`. The [PR checks](https://github.com/nafayhassan799/scd-idea-lab/pull/7/checks) show the current verification status.

- Source and collection commit `6850020d48df3c079455d6db920994ccce3c053a`. Data runtime commit `dee5eab722aa772194a7a3cca8098ad9069af1d9`. Use `git status --short --branch` and `git rev-parse HEAD` for the current branch state.
- M4/M5 add optional bounded `hn_offset` and `github_page`, plus the existing npm offset. M5 requires an admitted approval outside the first page, preserves its request safety and durable budget controls, and applies the preset provider pacing. M6i's operator command admits fixed scopes. Its job sends only M4 source requests. M6i then replays the local snapshot into isolated PostgreSQL/pgvector using atomic transactions.
- M6 exposes authenticated search, evidence, card and coverage routes with separate keyword/vector retrieval, RRF and deterministic reranking. The nested evidence record is directly compatible with M11. Its Redis cache uses a revision, model, algorithm and normalized request key. Real searches and collection are available in the isolated Phase 2 Compose project. The user-facing Discover/Validate workflows remain recorded.
- The live snapshot received 5,160 records across 82 approved scopes. The first ingest produced **2,180 deduplicated cards, 2,491 accepted source records, and 2,537 indexed chunks with embeddings**. GitHub contributed 511 records on 510 cards, HN 114 on 113, and npm 1,866 on 1,571. Per-source counts count shared cards once per source. Replay preserved all counts and the index revision. See [dataset and evaluation](docs/knowledge-dataset.md) for rejected counts, snapshot hash and test metrics.
- The local snapshot is `.idea-lab-data/p2-corpus-v1.jsonl`. Retain the snapshot and dedicated `scd-phase2_kb-postgres` volume for subsequent phases. Snapshot text, downloaded weights and credentials are excluded from Git and Docker build context. The ignored local credentials are in `.scd-tools/phase2.env`. The ingestion mount exposes only `.idea-lab-data`.
- Data dependencies are PostgreSQL 17 with pgvector 0.8.2, Redis 7.4.7 Alpine, quantized `all-MiniLM-L6-v2` at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, ONNX Runtime 1.23.2, NumPy 2.4.4, and tokenizers 0.22.2. Linux Python images use 3.12.10 and run as UID 10001. The model downloads by revision and passes artifact verification during preparation. M6 and M6i use only the baked offline model at runtime.
- The Compose topology has the existing `scout-internal` network and a separate internal `kb-data` network for private Postgres and Redis. Only M5 joins `scout-egress`. `kb:8000`, `kb-db:5432` and `kb-cache:6379` are internal. Isolated Postgres owns the `knowledge` schema and its vectors. M6i receives a bind-mounted snapshot directory and no budget issuer credential.
- Nafay's baseline defines the restricted `idea-validator` namespace, default-deny ingress and egress, explicit DNS egress, and app-label policies. Phase 2 uses an additive Compose file. Future Kubernetes manifests need coordinated service labels, a pgvector workload, a source job, and deny-by-default rules. The Compose egress probe failed from M6 as expected. This is local Compose evidence. Kubernetes deployment, policy enforcement for the new workloads, and image scanning remain pending.

### Phase 2 verification and evaluation

```powershell
$scdCompose = @('--env-file','.scd-tools/phase2.env','-p','scd-phase2','-f','docker-compose.scouting.yml','-f','docker-compose.knowledge.yml')
& .venv/Scripts/python.exe -m jobs.ingestion.collect admit --batch p2-corpus-v1
docker compose @scdCompose --profile jobs build kb ingestion
docker compose @scdCompose run --rm --no-deps ingestion --snapshot /snapshots/p2-corpus-v1.jsonl
Get-Content tests/smoke_knowledge.py -Raw | docker compose @scdCompose exec -T kb python -
& .venv/Scripts/python.exe -m ruff check .
& .venv/Scripts/python.exe -m mypy contracts services jobs
& .venv/Scripts/python.exe -m pip check
& .venv/Scripts/python.exe -m unittest discover -s tests -v
```

Initial collection ran the same `jobs.ingestion.collect collect --batch p2-corpus-v1` command in the scout image joined exclusively to `scd-phase2_scout-internal` with the local snapshot mounted. Its 82 scopes issued 383 upstream attempts and 382 fetch steps. First ingestion run `7f0c24a75b2140609418f9fd7e07aca8` took 79.8 seconds. Replay `287410d716bd4f9892905872a2d86857` took 2.2 seconds with zero additions at revision `d00cc656-0cfd-4c24-86af-362085c4d75d:1`.

The live search smoke resolved each of five evidence IDs to the same quote and public URL. One sample measured 71 ms uncached and 18 ms cached. A local Docker sample showed M6 at 100.2 MiB, Postgres at 77.69 MiB and Redis at 4.5 MiB. A direct connection from M6 to GitHub's API address resolved by M5 failed with `Network is unreachable`. The model used CPU inference. ONNX Runtime emitted a GPU-discovery warning on this host.

Ruff, mypy on 61 Python sources, and pip consistency checks passed. The 10 knowledge tests passed in the model-enabled Python 3.12 image against separate `kb_test` and Redis. These tests cover identity, aliases, repeatability, failed embedding rollback, source outages, all three retrieval modes, citation integrity, filters, cache TTL and invalidation. The fixture evaluator uses a distinct `kb_eval` database. The preliminary 20-query fixture is synthetic and AI-labelled. It measured nDCG@5 of 0.898635 keyword, 0.993696 vector and 0.964580 hybrid. See [the comparison](docs/knowledge-dataset.md). The fixture gate is separate from the academic human-reviewed evaluation.

Host test discovery found 65 tests, with 47 passing and 18 integration tests skipped with no service configuration. The 10-test isolated knowledge run included its five otherwise skipped integration tests. The original app's Postgres/browser check and the new isolated knowledge job also run on PRs. The versioned gate passed locally after the final ranking comparison. A SQL audit compared all 2,537 stored quotes to their source articles and found zero unmatched quotes.

| Verified local SHA-tagged image | Image ID |
| --- | --- |
| `scd-tools:dee5eab` | `sha256:b24c4f876728947a95f81842ff493af041f8d28214ef18a0c7ddfad69d942574` |
| `scd-scouts:dee5eab` | `sha256:e7ece39e48fc4f7a4a4dfc461b50f5a06ced664838f98fca6bf656846e4e8932` |
| `scd-kb:dee5eab` | `sha256:662b4ec74292774868709b7abdaf9d8dfd191a8bb36d56def8bc648fc18cb5ce` |
| `scd-ingestion:dee5eab` | `sha256:d6f724620378d03e5e1182ae967da3cbcec7e8223873f050bc1332bcd12c898c` |
| `scd-ingestion:0edd9f0` | `sha256:514ca5c34dfadcda3852d74f62581ac87eef129fded05b5231fbb873f59ffc2c` |

The local knowledge and ingestion images were about 148 MB each per Docker image inspect. The newer ingestion tag emitted the run-linked trace for replay `f4324b9bd9984de28c6cbce082b0b763` in 2.063 seconds, keeping all counts and the index revision unchanged. The replayable snapshot was 3,700,074 bytes. Local digest evidence is separate from CI image builds and registry publication.

### Next integration

Phase 3 starts with M7 over the accepted cards, source dates, current coverage tags and stable citations. Define shared topic labels and trend windows with Nafay, then prepare named clusters, monthly series and representative evidence. Both students still need to provide ten hand-written queries each, verify graded relevance, and sample real record eligibility and deduplication. Integrate M3 and M13 without changing the recorded fixtures on this branch. The [AI log](docs/ai-usage.md) and [decision record](docs/decisions/0003-knowledge-index-and-evidence-identity.md) record the work and the open student review.

## Phase 3 handoff

M7 is implemented on `feat/irtaza-niche-trends`. [Phase 3 PR #11](https://github.com/nafayhassan799/scd-idea-lab/pull/11) targets `feat/irtaza-ingestion-rag` at `7b9cc201c66bb777e3bcd0be80493a544b3e4385` while [Phase 2 PR #7](https://github.com/nafayhassan799/scd-idea-lab/pull/7) is open. [Issue #9](https://github.com/nafayhassan799/scd-idea-lab/issues/9) tracks Phase 3. Git identity is `Irtaza Abid <190212548+izumi622@users.noreply.github.com>`.

| Commit | Scope |
| --- | --- |
| `125dc6b` | Private revision-checked M6 export, additive update-date storage and replay, knowledge integration tests |
| `ea79754` | M7 clustering, observed activity, gaps, API, Docker and Kubernetes overlay |
| `97a51fb` | M7 deterministic fixtures, real-corpus smoke and CI image and integration checks |
| `6db5f38` | M7 documentation, measured results and student worksheet |

### Completion and architecture

| Requirement | State and verification |
| --- | --- |
| Reuse M6 and preserve Phase 2 | Snapshot checksum and identity audit matched. Replayed metadata only. Existing retrieval tests and quality gate passed. |
| Canonical, deterministic clustering | Fourteen named seeded clusters using existing vectors. Primary membership, credible overlaps, ambiguity and outliers are tracked separately. |
| Monthly UTC trend analysis | Publication or creation and update events are tracked separately. Explicit coverage, incomplete months, missing dates and comparison reasons. All four labels exercised in fixtures. |
| Recurring pains and gaps | Strict source evidence, distinct origins and products, original quotes, dates where known, and counterevidence. The real corpus abstained in every niche. |
| API and integration | Versioned Pydantic models, read/refresh authorization, bounded filters, metrics, readiness and run/job traces. Live wiring into M3/M8/M13 remains open. |
| Delivery | Three local commit-tagged images built and checked as UID 10001. M7 TCP egress denial verified in Compose. Kubernetes overlay rendered client-side. Full cluster and image scanning remain open. |
| Student evaluation | [Worksheet and instructions](docs/trends-review.md) provided. Each student still independently authors ten queries, reviews relevance and inspects niche evidence. |

M5 is the only external egress boundary in the collection stack. M4 feeds M6i, which writes Postgres and uses its existing MiniLM model artifacts. M6 serves search and evidence and supplies a private keyset export to M7 on `trends-internal`. M7 analyzes one canonical card vector each and atomically saves the current result in the `trends-state` volume. It rejects stale reads when the M6 revision changes. Read and trace contracts for the planned M3/M8/M13 wiring live in the [trends API](docs/trends-api.md). For example, M3 calls `GET /niches?scope_id=discover-42&skills=accessibility` and passes the returned `analysis_id` to subsequent `/niches/niche_accessibility_v1/trends` and `/gaps` reads. M8 consumes matching evidence references and abstentions. M13 correlates the JSON `agent=trends` events with run or job scope and parent step.

Changed paths include `contracts/trends.py`, `services/kb/{analytics.py,main.py,schema.sql}`, `jobs/ingestion/{index.py,normalize.py}`, `services/trends/`, `docker-compose.{knowledge,trends}.yml`, `.env.example`, `k8s/trends/`, `tests/{test_knowledge.py,test_trends.py,smoke_trends.py}`, `.github/workflows/knowledge-checks.yml`, `README.md`, `context.md`, and `docs/{ai-usage.md,knowledge-api.md,trends-api.md,trends-review.md,decisions/0004-seeded-niche-analytics.md}`.

### Reproduce the local verification

Run in the repo root using the existing `scd-phase2` project and its ignored `.scd-tools/phase2.env`. Preserve the original `KB_POSTGRES_PASSWORD` and other Phase 2 credentials. Add `KB_ANALYTICS_TOKEN`, `TRENDS_API_TOKEN` and `TRENDS_REFRESH_TOKEN` as distinct private values. Optional settings are `TRENDS_MAX_RECORDS` and `TRENDS_SETTINGS_JSON`. M7 sets `TRENDS_KB_URL` to `http://kb:8000` in Compose. `TRENDS_STATE_FILE` points to `/var/lib/scd-trends/current.json`. The external scheduler uses `TRENDS_URL` for the internal M7 service. Image tags use `SCD_KB_IMAGE_TAG` and `SCD_TRENDS_IMAGE_TAG`.

```powershell
$env:SCD_KB_IMAGE_TAG = '97a51fb'
$env:SCD_TRENDS_IMAGE_TAG = '97a51fb'
$scdCompose = @('--env-file','.scd-tools/phase2.env','-p','scd-phase2','-f','docker-compose.scouting.yml','-f','docker-compose.knowledge.yml','-f','docker-compose.trends.yml')
Get-FileHash .idea-lab-data/p2-corpus-v1.jsonl -Algorithm SHA256
docker compose @scdCompose config --quiet
docker compose @scdCompose --profile jobs build kb ingestion trends
docker compose @scdCompose up -d --wait kb trends
docker compose @scdCompose run --rm --no-deps ingestion --snapshot /snapshots/p2-corpus-v1.jsonl
docker compose @scdCompose exec -T trends python -m services.trends.refresh --job-id phase3-real-corpus
$scdEnv = ConvertFrom-StringData (Get-Content .scd-tools/phase2.env -Raw)
$env:KB_API_TOKEN = $scdEnv.KB_API_TOKEN
Get-Content tests/smoke_trends.py -Raw | docker exec -i -e KB_API_TOKEN scd-phase2-trends-1 python -
docker stats --no-stream scd-phase2-trends-1 scd-phase2-kb-1 scd-phase2-kb-db-1
$scdPublicIp = docker exec scd-phase2-tools-1 python -c "import socket; print(socket.gethostbyname('api.github.com'))"
docker exec scd-phase2-trends-1 python -c "import socket,sys; socket.create_connection((sys.argv[1],443),timeout=2)" $scdPublicIp
kubectl kustomize k8s/trends
```

The preserved snapshot has SHA-256 `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`. The database stayed on volume `scd-phase2_kb-postgres`. No source collection or model recomputation was needed. The migration added `source_record.updated_at`. Replay `2e00ffab4faa46afa85ce252dca15a05` filled 2,377 existing dates in 4.948 s and advanced `d00cc656-0cfd-4c24-86af-362085c4d75d:1` to `:2`. Replay `94567e8e29c140168c676599b0a8aec7` took 5.025 s and kept `:2` with zero backfills. Before and after there were 2,180 canonical cards, 2,491 source records and 2,537 citations, with the same ordered record, card, independent origin and citation identity digest `240a9ca9853da3417190ee32e57c85e6`.

| Local image tag | Image ID | Bytes |
| --- | --- | ---: |
| `scd-kb:97a51fb` | `sha256:50d9f401928d62825373bed8376a03e252cda3e769b1c6fbf5ddd227fedf343e` | 148,388,795 |
| `scd-ingestion:97a51fb` | `sha256:368bc9cb0098f73f68be03e41aa6583dc9bf9743af7d30b3b85bc7f0b1adc887` | 148,403,521 |
| `scd-trends:97a51fb` | `sha256:fcec90ab44bfc621aea2f435f29cf1e0a476339a748d32e019a6ef3bdfdac09d` | 71,979,827 |

M7 reached M6 inside Compose. A direct TCP connection to a resolved public IPv4 address on port 443 returned `Network is unreachable`. M7 has no published port. Image IDs above came from local Docker and the Kubernetes overlay expects a registry reference once publishing and scanning are available. See [deployment coordination](k8s/trends/README.md).

### Results from the preserved corpus

On 2026-12-05 UTC, both refreshes produced `analysis_57a613c38a0cb224a2528390422ab658` against M6 revision `d00cc656-0cfd-4c24-86af-362085c4d75d:2`. M6 used `sentence-transformers/all-MiniLM-L6-v2@1110a243fdf4706b3f48f1d95db1a4f5529b4d41:model_quint8_avx2.onnx:masked-mean-l2-v1`. M7 used `seeded-niches-and-observed-activity-v1` and taxonomy `idea-lab-niches-v1`. The two refreshes took 3.306 s and 2.701 s. Five in-container list calls had a median of 21.92 ms. A Docker sample immediately after smoke reported 159.8 MiB for M7, 103.2 MiB for M6 and 81.56 MiB for Postgres. Smoke round-tripped all 70 exposed representative citations through M6 and checked equality of their stored evidence objects.

M7 analyzed all 2,180 canonical cards and gave 1,639 a primary niche, including 79 with credible overlap. The 541 unassigned comprise 64 ambiguous and 477 outlier cards.

| Niche | Primary cards | Niche | Primary cards |
| --- | ---: | --- | ---: |
| Scheduling and project planning | 291 | Education and language learning | 147 |
| Collaborative writing and design | 140 | Customer support and issue tracking | 138 |
| Workflow automation and developer tools | 136 | Knowledge and research tools | 111 |
| Forms, surveys and feedback | 111 | Energy and asset monitoring | 108 |
| Commerce and inventory | 97 | Analytics and visualization | 95 |
| Search, indexing and data catalogs | 94 | Accessibility and inclusive interfaces | 90 |
| Budgeting and expense tracking | 47 | Event and community operations | 34 |

GitHub supplied 511 repository creation dates from 2008-04-07 to 2026-11-27 and 511 repository push dates. Hacker News supplied 114 submissions observed only 2026-12-01 through 2026-12-05. npm supplied 1,866 version update dates and zero publication dates. All three sources were fresh at capture. Classifications were 0 rising, 0 flat, 0 saturated, and 14 insufficient evidence. There were 0 supported pains and 0 candidate feature gaps. The data primarily contain public descriptions and repository or package metadata. Historical comparisons lack sufficient observations in the same windows, and those descriptions rarely supply independent needs or deficits.

For `niche_planning_v1`, the incomplete December bucket had 45 unique cards across 48 memberships, including one Hacker News submission, 14 GitHub pushes, and 33 npm version updates. GitHub was the eligible source for comparing June–August with September–November. Both windows had zero observed qualifying products in this niche, yielding insufficient evidence. Representative citations include `ev_9327f81fff27bcd2f38d797e39a73be4` ([advanced-cron-scheduler](https://www.npmjs.com/package/advanced-cron-scheduler)) and, for Search, `ev_bb808e8a9ad8f941a3f976b96fe6dd44` ([open-webSearch](https://github.com/Aas-ee/open-webSearch)).

### Tests, integration and Phase 4

Ruff, mypy (72 files), and pip check passed. Host discovery ran 78 cases with 58 passing and 20 integration skips when external test services were unset. The isolated PostgreSQL/pgvector and Redis test containers passed all 12 knowledge tests. The 11 M7 fixture and API tests passed. The unchanged 20-query retrieval quality gate passed. Hybrid recall@5 was 1.000, MRR@5 0.975 and nDCG@5 0.96458. Median hybrid retrieval latency on the small regression fixture was 46.89 ms.

```powershell
& .venv/Scripts/python.exe -m ruff check .
& .venv/Scripts/python.exe -m mypy contracts services jobs
& .venv/Scripts/python.exe -m pip check
& .venv/Scripts/python.exe -m unittest discover -s tests -v
& .venv/Scripts/python.exe -m unittest discover -s tests -p test_trends.py -v
```

The knowledge workflow configures `KB_TEST_DATABASE_URL` for a dedicated `kb_test`, `KB_EVAL_DATABASE_URL` for a dedicated `kb_eval`, and `KB_TEST_REDIS_URL`, and prepares the verified MiniLM artifacts before running `python -m unittest discover -s tests -p test_knowledge.py -v` and `python -m jobs.ingestion.evaluate --gate`. Only point these fixtures at disposable test schemas and databases. The existing application checks run separately in PR CI.

With isolated `kb_test` and `kb_eval` databases available on the local Compose Postgres server, run the same integration checks from PowerShell.

```powershell
$env:KB_TEST_DATABASE_URL = 'postgresql://kb:' + $scdEnv.KB_POSTGRES_PASSWORD + '@kb-db:5432/kb_test'
$env:KB_EVAL_DATABASE_URL = 'postgresql://kb:' + $scdEnv.KB_POSTGRES_PASSWORD + '@kb-db:5432/kb_eval'
$env:KB_TEST_REDIS_URL = 'redis://kb-cache:6379/0'
$scdMounts = @('-v',"${PWD}/tests:/app/tests:ro",'-v',"${PWD}/contracts:/app/contracts:ro",'-v',"${PWD}/services/kb:/app/services/kb:ro",'-v',"${PWD}/jobs/ingestion:/app/jobs/ingestion:ro")
docker compose @scdCompose run --rm --no-deps @scdMounts -e KB_TEST_DATABASE_URL -e KB_TEST_REDIS_URL --entrypoint python ingestion -m unittest discover -s tests -p test_knowledge.py -v
docker compose @scdCompose run --rm --no-deps @scdMounts -e KB_EVAL_DATABASE_URL --entrypoint python ingestion -m jobs.ingestion.evaluate --gate
```

Coordinate live M3/M8/M13 wiring and namespace policies with Nafay. The query-selected sample and seeded vocabulary remain limitations. A market claim needs better historical coverage and direct reports. Both students still need to author ten retrieval queries independently, reconcile relevance judgments, and inspect cluster coherence, monthly semantics and source evidence. Full Kubernetes deployment and image scanning are pending.

For Phase 4, agree with Nafay on the four-scorer-to-six-dimension mapping and the `POST /score` input and abstention contract. Reuse canonical M6 evidence, freshness and independent origins. Keep computed features and gate facts separate from rubric-based judgment. Return per-dimension evidence IDs, score or abstention, confidence, reason, model and rubric versions, alongside effort estimates, source and platform counts, same-user duplicates and legal/safety blockers. Begin with deterministic fixtures for normal, thin-evidence, timeout and malformed-response cases. M7's observed activity is contextual evidence, and its abstentions should stay explicit. M9 implementation starts in the next phase.

## Phase 4 handoff

Irtaza Abid (24i-3085), GitHub `izumi622`, reviewed Nafay's open draft PRs and implemented M9 on `feat/irtaza-validation-scorers`. [Phase 4 PR #14](https://github.com/nafayhassan799/scd-idea-lab/pull/14) targets verified Phase 3 head `089c5a29ab28d0741173228ba9eb07d6d9ba5131` on `feat/irtaza-niche-trends` while [PR #11](https://github.com/nafayhassan799/scd-idea-lab/pull/11) is open. [Issue #12](https://github.com/nafayhassan799/scd-idea-lab/issues/12) tracks M9. The repo-local Git author is `Irtaza Abid <190212548+izumi622@users.noreply.github.com>`.

| Commit | Phase 4 scope |
| --- | --- |
| `db3cb47` | M6 read-version endpoint, verified evidence acquisition, four parallel workers, versioned backend interface, M9 API and M11 adapter |
| `c9f8e96` | Pinned M9 Docker image, internal Compose and Kubernetes overlay, service and contract tests, real-corpus smoke and CI image matrix |
| `1c32782` | Rubric and integration documents, verified peer reviews and smoke, strict server-side Kubernetes validation in CI |

### Nafay's AI-assisted reviews

The authenticated CLI identity was `izumi622`. Exactly five open PRs belonged to Nafay, all draft with no existing review or discussion before submission. I reviewed each diff from its declared base, focusing on Nafay's own deployment changes where a PR merged the earlier scouting or knowledge branches. GitHub checks at review were green for all five. The review state was `COMMENTED` for each. Formal student approval and remediation remain pending. No review was submitted on a branch owned by Irtaza.

| PR and exact reviewed head | Submitted review | Finding and recommendation | Local checks at the reviewed head |
| --- | --- | --- | --- |
| [#1 gateway rate limits](https://github.com/nafayhassan799/scd-idea-lab/pull/1), `4148cc068d0ee8a00b43640a2121c972738dbef1` | [Comment](https://github.com/nafayhassan799/scd-idea-lab/pull/1#pullrequestreview-6202191523) | `services/gateway/main.py:117` keys browser authentication limits by the proxy peer unless forwarding is trusted. Configure narrowly trusted forwarding and add an ingress test with distinct users. The Redis Lua increment and expiry are atomic, with rounded-up Retry-After. | Two gateway tests passed from the isolated archive. Inspected the installed Uvicorn proxy default and deployment settings. No new live two-client test. |
| [#2 verdict cache](https://github.com/nafayhassan799/scd-idea-lab/pull/2), `1a88c3804308711a5bbd4eff716df8d2e66b11c8` | [Comment](https://github.com/nafayhassan799/scd-idea-lab/pull/2#pullrequestreview-6202191689) | `services/verdict/cache.py:45` has no in-flight coalescing for a cold key. Consider bounded coalescing if burst suppression is needed. Existing input-complete keys, run rebinding and replay bypass support correctness. | Three focused cache tests passed. Four concurrent mock cold requests evaluated and wrote four times. |
| [#4 Kubernetes baseline](https://github.com/nafayhassan799/scd-idea-lab/pull/4), `cc62d1d5fa36111ac9b29afcfcd3f768101b64e1` | [Comment](https://github.com/nafayhassan799/scd-idea-lab/pull/4#pullrequestreview-6202191930) | `k8s/redis.yaml:37` uses one 64 MiB no-eviction instance for verdict entries and gateway quotas. Put quotas behind an independent memory budget and test cache exhaustion. Add TLS before public ingress exposure. | Kustomize rendering passed. Inspected restricted namespace, default deny, storage, HPA, probes and rollback recipe. No new cluster test. |
| [#8 Kubernetes scouting](https://github.com/nafayhassan799/scd-idea-lab/pull/8), `2cc6ba227da5454e16ea6babd0fb209ff403e331` | [Comment](https://github.com/nafayhassan799/scd-idea-lab/pull/8#pullrequestreview-6202192129) | `k8s/scouting-network.yaml:28` allows Scout to reach M5 and the smoke enrolls work via operator exec. Complete M3 budget admission and a bounded Scout CronJob while preserving separate credentials. The persistent budget and isolated egress are appropriate. | Kustomize rendering and all 20 source-service tests passed, including failure handling and concurrent budgets. No new live provider smoke. |
| [#10 Kubernetes knowledge](https://github.com/nafayhassan799/scd-idea-lab/pull/10), `96eb2bf19fdde83047b1731800971be8853058b6` | [Comment](https://github.com/nafayhassan799/scd-idea-lab/pull/10#pullrequestreview-6202192369) | `k8s/knowledge-network.yaml:9` leaves KB standalone under default deny. Add restricted live analytics ingress and its separate Secret when combining #11. Keep both checksum checks and Redis-independent readiness. | Kustomize rendering, 11 tests on disposable local pgvector and Redis, and the unchanged 20-query retrieval gate passed. No new cluster import. |

### M9 scope and contracts

The PDFs specify one deployable M9 module, four independently testable workers, exactly six M11 dimensions, and a favorable high score for all six. M9 runs as one separate internal service.

| Worker | Dimensions | Evidence and output |
| --- | --- | --- |
| Demand | `demand_pain` | Direct relevant needs and contradictory reports, deduplicated origins and recency |
| Competition | `competition`, `differentiation` | Same audience and core functionality, canonical competitors, explicit feature alternatives or limits, cited duplicate candidates |
| Feasibility | `feasibility`, `learning` | Saved skills, interest, goal, compute and time, verified technical analogues, coarse cited effort |
| Risk | `risk` | Named dependency concerns, declared privacy and deployment context, narrowly supported blocking restrictions |

M3 sends the saved versions and calls authenticated `POST /validate` or one of `POST /score/{demand,competition,feasibility,risk}`. M9 uses authenticated `GET /revision`, `POST /search` and `GET /evidence/{id}` from M6, and reads optional M7 trend and gap context at the same revision. It admits six simultaneous validation requests with one shared bounded evidence stage and four independent 2.5-second deadlines per request. It returns six slots and a `verdict_request` for M11. An M7 abstention cannot become positive market evidence. M3 controls any budgeted M4/M5 escalation. M12 checks claims, and M13 can correlate evidence/stage logs and worker logs by `scope` and `parent_step`. Worker basis hashes support selective reruns after changes, within the same owner and identical relevant evidence. See [API and integration](docs/validation-api.md).

The rubric is `m9-validation-v1`. Six separately versioned YAML files define 0–5 anchors and synthetic examples. `deterministic-evidence-rubric-v1` is the only active scoring backend. It has no inference cost or token measurements. The typed `RubricTask` and `BackendDecision` define the proposed M10 operation. M9 leaves thresholds, sensitivity and verdict decisions to M11. Formula and evidence limits are available in [Scoring rubrics](docs/validation-rubrics.md) and [ADR 0005](docs/decisions/0005-parallel-validation-and-verified-evidence.md).

Changed paths include `contracts/validation_scoring.py`, `services/validation_scorers/`, `services/kb/main.py`, `docker-compose.validation.yml`, `.env.example`, `k8s/validation/`, `rubrics/m9/`, `tests/{test_validation_scorers.py,smoke_validation_scorers.py,test_knowledge.py}`, `.github/workflows/knowledge-checks.yml`, `README.md`, `context.md`, and the API, rubric, decision, and AI disclosure pages in `docs/`.

### Reproduce Phase 4

Use the existing `scd-phase2` project. Add a separate private `VALIDATION_API_TOKEN` in ignored `.scd-tools/phase2.env`. Preserve the existing `KB_API_TOKEN`, `KB_ANALYTICS_TOKEN`, `TRENDS_API_TOKEN`, `TRENDS_REFRESH_TOKEN` and `KB_POSTGRES_PASSWORD`. M9 uses `VALIDATION_KB_URL` and `VALIDATION_TRENDS_URL` for internal service addresses. `SCD_VALIDATION_IMAGE_TAG` and `SCD_KB_IMAGE_TAG` select build tags. M9 does not connect to Postgres or Redis. The K8s overlay uses `validation-api-credentials`, `kb-api-credentials` and optional `trends-api-credentials` with `token` keys. Compatible image tags and existing standard services must be set by the operator.

```powershell
$env:SCD_KB_IMAGE_TAG = 'c9f8e96'
$env:SCD_TRENDS_IMAGE_TAG = '97a51fb'
$env:SCD_VALIDATION_IMAGE_TAG = 'c9f8e96'
$scdCompose = @('--env-file','.scd-tools/phase2.env','-p','scd-phase2','-f','docker-compose.scouting.yml','-f','docker-compose.knowledge.yml','-f','docker-compose.trends.yml','-f','docker-compose.validation.yml')
docker compose @scdCompose config --quiet
docker compose @scdCompose build kb validation
docker compose @scdCompose up -d --wait kb trends validation
Get-FileHash .idea-lab-data/p2-corpus-v1.jsonl -Algorithm SHA256
Get-Content tests/smoke_validation_scorers.py -Raw | docker compose @scdCompose exec -T validation python - | Set-Content -Encoding utf8 .idea-lab-data/phase4-validation-smoke.json
& .venv/Scripts/python.exe -m tests.smoke_validation_scorers --replay .idea-lab-data/phase4-validation-smoke.json
docker stats --no-stream scd-phase2-validation-1 scd-phase2-kb-1 scd-phase2-trends-1
$scdPublicIp = docker exec scd-phase2-tools-1 python -c "import socket; print(socket.gethostbyname('api.github.com'))"
docker exec scd-phase2-validation-1 python -c "import socket,sys; socket.create_connection((sys.argv[1],443),timeout=2)" $scdPublicIp
kubectl kustomize k8s/validation
& .venv/Scripts/python.exe -m ruff check .
& .venv/Scripts/python.exe -m mypy contracts services jobs
& .venv/Scripts/python.exe -m pip check
& .venv/Scripts/python.exe -m unittest discover -s tests -v
```

The revision was `d00cc656-0cfd-4c24-86af-362085c4d75d:2`. No snapshot replay or source collection was needed for Phase 4. The existing `scd-phase2_kb-postgres` volume retained 2,180 canonical cards, 2,491 memberships and 2,537 citation chunks, with identity digest `240a9ca9853da3417190ee32e57c85e6`. The snapshot hash stayed `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`.

| Verified local image tag | Image ID | Bytes |
| --- | --- | ---: |
| `scd-kb:c9f8e96` | `sha256:8ac3f4b9f1f72610bcf0c36a4cef151f26a2a0a1c48f623a914895c7a828277d` | 148,391,032 |
| `scd-validation:c9f8e96` | `sha256:3086eeb587a9be6ac2b36d9e8cc8822d585697645d6491b90742a490213a0adf` | 51,541,246 |

Both images used UID 10001. M9 had no host port and attached only to `scd-phase2_validation-internal`. It reached M6 and M7. A numeric public TCP connection on port 443 returned `Network is unreachable`. The M9 Kubernetes manifests rendered locally. CI also exercises server-side strict validation in a disposable kind cluster. Deployment, resource verification on the designated project cluster, image scan and registry publication remain pending.

### Live scoring and regression results

The idea was a scheduler with task retry for student societies. Two bounded hybrid M6 queries produced twelve distinct IDs to check, of which ten verified and met the lexical relevance filter for each evidence-bearing run. The 10 used citations all resolved to identical M6 evidence and represented ten independent origins on one platform (npm). Technical evidence included `ev_9327f81fff27bcd2f38d797e39a73be4` from [advanced-cron-scheduler](https://www.npmjs.com/package/advanced-cron-scheduler). M7 analysis `analysis_57a613c38a0cb224a2528390422ab658` reported insufficient evidence for both classification and gaps.

| Same proposal, different saved profiles | Budget | Evidence-linked estimate | Feasibility | Learning | Median M9 HTTP latency | M11 verdict |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Portfolio profile v1 | 108 h | 55 h | 5 | 5 | 223.98 ms | INSUFFICIENT_EVIDENCE |
| Time-constrained course profile v2 | 3 h | 50 h | 1 | 1 | 234.90 ms | INSUFFICIENT_EVIDENCE |
| Thin-evidence profile v1 | 108 h | unavailable | abstained | abstained | 53.10 ms | INSUFFICIENT_EVIDENCE |

Demand, competition, differentiation, and risk abstained on both evidence-bearing runs. The thin case abstained in all six slots. M11 accepted the exact three M9 payloads through its existing HTTP handler. The evidence gate stopped each run, because the two evidence-bearing cases had one platform and the thin case had none. The worker times in final samples were 1–4 ms. All request medians were based on three calls per case. Docker sampled 43.43 MiB for M9, 99.57 MiB for M6 and 68.8 MiB for M7 after the smoke. Fixture success cases and synthetic risk blockers are documented separately.

Host unittest discovery ran 92 cases with 72 passes and 20 external-integration skips. Dedicated Postgres and Redis verified all 12 knowledge tests and the unchanged 20-query retrieval gate, with hybrid recall@5 1.000, MRR@5 0.975, nDCG@5 0.96458 and local median hybrid latency 34.10 ms. M7's 11 and M9's 14 deterministic tests ran in host discovery and are configured in the knowledge CI job. Ruff, mypy (83 files) and `pip check` passed locally. The workflow's temporary `kb_test` and `kb_eval` databases are separate from the real corpus. Reuse the Phase 3 disposable-database test commands with the Phase 4 Compose file and a built ingestion image. Set the `KB_TEST_REDIS_URL` to the dedicated test Redis instance or a disposable logical database.

### Next phase

Complete M3 live dispatch, authorized additional evidence, M12 entailment review, M13 stage import and the final cluster checks with Nafay. The lexical baseline misses paraphrases and treats source-supplied claims conservatively. Planning effort and confidence are preliminary estimates. Multi-platform support and public market evidence remain sparse in the demonstrated case.

Both students still independently author ten retrieval queries each, reconcile relevance judgments, and inspect corpus quality and niche coherence. Phase 5 requires at least 300 versioned scoring examples, at least 60 genuinely hand-checked examples, a disjoint evaluation split, and a distinct verdict-tuning dataset. Fine-tune a 1B–3B model with LoRA or QLoRA, compare base, tuned and hosted fallback on the same checked evaluation set, and keep hosted inference behind M5. The M9 backend contract and fixed rubric baseline are ready for that phase.

## Phase 5 handoff

Phase 5 runs on `feat/irtaza-model-finetuning` from the verified Phase 4 head `f3766d4093e99a2132d2cbe520b0c05cdef06776`. The stacked [PR #16](https://github.com/nafayhassan799/scd-idea-lab/pull/16) implements [issue #15](https://github.com/nafayhassan799/scd-idea-lab/issues/15). The preceding [Phase 4 PR #14](https://github.com/nafayhassan799/scd-idea-lab/pull/14) remains open with 19 successful checks. The repository-local author is Irtaza Abid and the GitHub CLI identity was verified as `izumi622`.

### Formal approval recheck

Irtaza authorized formal approvals following the AI-assisted reviews, conditional on a PR being ready for review and free of blocking defects. On 2026-12-05 all five still had draft status, the same heads as Phase 4, green CI, and their previous COMMENT reviews. No approval was submitted and no PR was merged.

| Draft PR | Rechecked head | Checks passed | Outstanding finding |
| --- | --- | ---: | --- |
| [#1](https://github.com/nafayhassan799/scd-idea-lab/pull/1#pullrequestreview-6202191523) | `4148cc068d0ee8a00b43640a2121c972738dbef1` | 11 | Proxy-aware authentication quota isolation |
| [#2](https://github.com/nafayhassan799/scd-idea-lab/pull/2#pullrequestreview-6202191689) | `1a88c3804308711a5bbd4eff716df8d2e66b11c8` | 11 | Optional cold-key coalescing under load |
| [#4](https://github.com/nafayhassan799/scd-idea-lab/pull/4#pullrequestreview-6202191930) | `cc62d1d5fa36111ac9b29afcfcd3f768101b64e1` | 12 | Separate quota memory from cache and add TLS before external deployment |
| [#8](https://github.com/nafayhassan799/scd-idea-lab/pull/8#pullrequestreview-6202192129) | `2cc6ba227da5454e16ea6babd0fb209ff403e331` | 14 | Live approval admission and Scout CronJob |
| [#10](https://github.com/nafayhassan799/scd-idea-lab/pull/10#pullrequestreview-6202192369) | `96eb2bf19fdde83047b1731800971be8853058b6` | 17 | Analytics ingress and separate credential when integrating the later M7 overlay |

### Architecture, data, and operation

M10 is a standalone internal service. It verifies a local adapter or merged artifact, applies the pinned tokenizer's chat template, validates every structured result, retries invalid local outputs once, and optionally asks M5 for approved hosted inference. M5 alone owns provider egress, credentials and spend enforcement. M9 can select an authenticated M10 client while retaining its deterministic mode. M11 continues to decide the verdict. The [API and fallback contract](docs/scoring-model-api.md), [ADR](docs/decisions/0006-verified-model-artifacts-and-hosted-budget.md), and `k8s/model/` document routes, budgets, secret names and the CPU rollout.

The laptop has an i7-8850H (6 cores/12 threads), 15.81 GiB visible RAM (1.76 GiB free at capture), Quadro P2000 4,096 MiB (compute capability 6.1; driver 573.71), and 16.86 GiB C: / 11.19 GiB D: free at capture. Docker Desktop 28.3.2 runs Linux amd64 under WSL 2. The Qwen2.5‑1.5B‑Instruct checkpoint uses verified revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` and SHA‑256 `dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee`. The source is Apache‑2.0. Weights downloaded once to ignored `.idea-lab-data/m10/base`. [Full pin](data/m10/base-model.json) · [Training commands and notebook](docs/model-training.md)

The 420 candidate examples are split by 70 families as 300 training, 60 validation and 60 held-out test. A separate six-family verdict-tuning set is unlabelled and excluded. The model labels are Codex-assisted and all evidence is synthetic. Exactly zero cases are currently hand-checked. The worksheet hides candidate labels and allocates 30 cases per student. [Split hashes](data/m10/v1/manifest.json) · [Independent worksheet](data/m10/v1/review.md)

### Measured pilot

Native PyTorch `2.7.1+cu118` executed CUDA kernels on the Quadro P2000. The Qwen NF4 QLoRA pilot updated 1,089,536 parameters over 16 optimizer steps and saw 32 training candidates in 207.22 seconds. On the same eight validation examples, completion loss moved from 1.20601 to 0.67719. Peak allocated VRAM was 1.32 GiB. The adapter ID is `qwen2.5-1.5b-m10-e33dda021dc069ec`. The adapter, tokenizer, exact settings, checksums and step log are under ignored `.idea-lab-data/m10/adapter`. [Training workflow](docs/model-training.md)

The original base produced 0/12 valid JSON replies on the fixed compact test. The 16-step QLoRA adapter produced 12/12 valid JSON replies, 8/12 schema-valid replies and 6/6 correct abstentions. It produced no matched numeric predictions on the six compact reference-scored cases. The deterministic scorer was within one point on 1/6 reference-scored cases and had 6/6 correct abstentions on the same subset. [Protocol, full deterministic run and paired examples](docs/model-evaluation.md)

The offline Docker service verified and loaded the pilot's merged weights as `qwen2.5-1.5b-m10-merged-e33dda021dc069ec`. The laptop's CPU float16 generation reached the 85-second deadline for one evidence-bearing differentiation case and returned a typed abstention. A second case with no qualifying feasibility evidence abstained in 28 ms. The measured CPU container used about 0.56 GiB at the end of the smoke; mapped weights are larger and a completed generation may fault additional pages in. Keep the deterministic default for this laptop's CPU deployment.

An isolated M9 instance used the internal authenticated M10 route. A real M6 query returned no qualifying evidence after two retrieval calls. M10 returned six supported abstentions, all four M9 workers completed, and the typed M11 payload contained all six slots. The HTTP request took 2.57 seconds. Local model egress was denied and provider requests remained disabled. Recorded tests cover hosted accept, denial, retry, timeout and identity rules. A real hosted-model comparison requires user approval, provider configuration and its own budget.

Ruff, mypy (101 files) and both Python environments' dependency checks passed. Host discovery ran 109 tests with 89 passes and 20 external integration skips. The PR pipelines include GPU-independent M10 tests, the Postgres/Redis retrieval gate, all service images and strict model overlay validation in disposable Kubernetes. The local Docker model image runs as UID 10001 with private networking and read-only mounted weights. Designated cluster rollout remains separate. [PR checks](https://github.com/nafayhassan799/scd-idea-lab/pull/16/checks)

### Extended checkpoint and Phase 6 readiness

The 56-step run trained on 112 candidate examples in 482.36 seconds. Mean training loss was 0.75537 and validation loss decreased from 1.20601 to 0.42364. Peak allocated VRAM was 1.32 GiB. Its adapter and verified two-shard merge are in `.idea-lab-data/m10/adapter-56` and `.idea-lab-data/m10/merged-56`. The exact hashes and per-step measurements are committed alongside the pilot. [Training and manifests](docs/model-training.md)

On the same compact 12 cases, the extended checkpoint returned 12 valid JSON objects, seven valid contract outputs and six correct reference abstentions. It returned zero usable numeric predictions on six reference-scored cases. Median GPU latency was 11.23 seconds. Both local model comparisons incurred zero API cost. Keep deterministic M9 active and use these artifacts and trace identifiers to build the Phase 6 harness. The academic gate still needs 30 independent hand checks and 150 original contributions from each student, full human-reference comparison, and an authorized hosted run. [Measured comparison and drift plan](docs/model-evaluation.md) · [Student workflow](docs/model-dataset.md)

The native CUDA M10 endpoint verified the extended adapter ID `qwen2.5-1.5b-m10-20e456c736820322`. The live risk request returned HTTP 200 and `local_tuned` with an abstention in 10.10 seconds. A feasibility request needed one corrective retry before the service abstained in 22.74 seconds. The thin-evidence shortcut abstained in 18 ms. [Live GPU endpoint results](data/m10/runs/p2000-56/http-m10-gpu.jsonl)

## Phase 6 handoff

Phase 6 is stacked from Phase 5 head `b04d71121fbafa61c1f521fe5a955eaf587555fd` on `feat/irtaza-evaluation-drift`. [Issue #17](https://github.com/nafayhassan799/scd-idea-lab/issues/17) · [PR #19](https://github.com/nafayhassan799/scd-idea-lab/pull/19)

### Nafay review

Irtaza authorized a Codex-assisted review under `izumi622`. PR #13 remained a draft, with 18/18 GitHub checks and 12/12 local M7 tests at `f2af6675af21044d64ddf827ad995473afdabf1c`. The COMMENT asks for the M9 general revision endpoint, a compatible rollout for `coverage_revision`, refresh after ingestion and coverage transitions, and the paired M9 reader network policy. The review also verified separate read, refresh and analytics credentials and single-writer PVC semantics. No other new Nafay PR appeared in the repository listing. [Submitted COMMENT](https://github.com/nafayhassan799/scd-idea-lab/pull/13#pullrequestreview-6202824540)

PRs #1, #2, #4, #8 and #10 retained the draft status, exact reviewed SHAs and unresolved findings in the Phase 5 table above. Recheck counts were 11, 11, 12, 14 and 17 successful checks. No duplicate comments or formal approvals were submitted and no PR was merged.

### M10 numeric remediation

The verified tokenizer audit aligned all 300 training completions through the pinned chat template and EOS. The original dataset has 240 numerical and 60 abstention labels with consistent qualifying-ID shape. Numeric score and confidence tokens represented 1,800 of 14,830 completion tokens, and all scored examples had the same first evidence ID, `ev-1`. The Phase 5 behavior pointed to weak decision supervision and ambiguity about unfavorable versus missing evidence. The v2 prompt makes this distinction explicit and emphasizes score/confidence token loss eightfold. This combined trial cannot attribute the improvement to an individual change.

The native GPU finished all 300 training examples and 150 optimizer steps in 1,257.78 seconds. Weighted validation loss fell from 1.60558 to 0.31629. The 75-step midpoint passed every preliminary validation gate and was selected over the full-epoch checkpoint. It achieved six valid scores and five within one across six numeric references, five of six correct abstentions, and 11 of 12 full-contract-valid responses. The Phase 5 56-step checkpoint on that same validation subset had two valid scores and eight valid responses. On the disclosed regression benchmark the selected checkpoint achieved six numeric scores and 12/12 valid responses where the old checkpoint made zero valid numeric predictions. The regression still had MAE 1.3333 over six numeric pairs. [Model comparison and exact denominators](docs/model-evaluation.md)

The selected adapter `qwen2.5-1.5b-m10-63f44df27a93e5dc` saved in `.idea-lab-data/m10/adapter-numeric-v2/step-75` passed SHA-256 checks and was merged once to `.idea-lab-data/m10/merged-numeric-v2`. The live CUDA HTTP server returned competition 1.0 at confidence 0.48 with `ev-1` in 22.23 seconds. A second request without admissible records abstained in 9 ms. The M9 HTTP client accepted the identical score and model identity. M11 accepted six slots and still applied its evidence gate. M9 remains deterministic by default while student scoring and calibration against real evidence are pending. [Training and manifests](docs/model-training.md) · [GPU HTTP evidence](data/m10/runs/p2000-numeric-v2/http.json)

The same endpoint also scored a synthetic record carrying an M6-shaped identifier and cited that exact ID. A controlled probe sent injected malformed JSON through the production M10 HTTP handler and used the real CUDA model on the single corrective retry. It returned a validated competition score of 1.0. [Retry evidence](data/m10/runs/p2000-numeric-v2/http-controlled-retry.json)

### M13 evaluation and drift

The M13 fixture gate passed all 18 rule-labelled verdict cases across six tuning and twelve final cases, the M9 contract and citation checks, the 20-query retrieval gate and 14 recorded behavior cases. The optional isolated accounts run also exercised genuine M3 approval and decline transitions with recorded search, bringing the behavior total to 16. The hybrid retrieval fixture measured precision@5 0.260, recall@5 1.000, MRR@5 0.975 and nDCG@5 0.96458. All returned synthetic citations were verified. A moved reference in a disposable copy deliberately caused one false GO and a nonzero exit. [Passing run](data/evaluation/runs/phase6/fixture-integrated.json) · [Intentionally failed run](data/evaluation/runs/phase6/intentional-failure.json)

Read-only M6 export at `d00cc656-0cfd-4c24-86af-362085c4d75d:2` returned 2,180 canonical cards and 2,491 source memberships. M7 still had 14 insufficient-evidence classifications and zero supported recurring pains or gaps. Two reads found no card changes. The controlled drift report detected 25 new, 15 removed and 10 changed cards, an unavailable source, source and niche distribution shifts, and abstention drift. It suppressed the eight-sample citation-support change. [Live snapshot baseline](data/evaluation/live-baseline-v1.json) · [Live drift](data/evaluation/runs/phase6/live-drift.json) · [Controlled drift](data/evaluation/runs/phase6/controlled-drift.json) · [Collection follow-up #18](https://github.com/nafayhassan799/scd-idea-lab/issues/18)

Producer traces and read-only export contract cover M4, M5, M6i, M6, M7, M9, M10 and evaluation. The root harness reports correlated run and step IDs without payload content or credentials. The evaluation image runs as UID 10001, has a fixture mode verified with networking disabled, and exposes the pinned live, suspended nightly and post-ingestion Job templates. The shared dashboard ingestion and designated-cluster execution remain separate. Host tests ran 118 cases with 98 passes and 20 external integration skips. [Evaluation contract](docs/evaluation-api.md) · [Drift policy](docs/drift.md) · [Kubernetes Jobs](k8s/evaluation/README.md)

Phase 7 can use these gates, reports and templates for Jenkins and delivery. The academic workflow still requires each student's ten independent retrieval queries, thirty scoring reviews, 150 contributions, independently recorded verdict judgments, joint citation inspection and full human-reference comparison. No human checks or live hosted provider measurements have been recorded. [Student checklist](docs/student-evaluation.md)

## Phase 7 work in progress

The branch `feat/irtaza-jenkins-delivery` is stacked on Phase 6 and tracked by [issue #20](https://github.com/nafayhassan799/scd-idea-lab/issues/20) and [draft PR #21](https://github.com/nafayhassan799/scd-idea-lab/pull/21). Nafay's six PRs remained drafts at the same reviewed heads, so existing comments were retained.

A separate `idea-lab-p7` Minikube cluster started with Calico and a restricted `idea-validator` namespace. Its M13 fixture Job completed and the report PVC bound. A separate fixture-labelled pod's TCP connection to 1.1.1.1:443 timed out under the deny-egress policy. The Phase 6 evaluation image was pushed to the localhost registry with digest `sha256:cc8e2ee5af674c68675edaf232c249959fa6da34fd1aa9bf5ea8f3a26c8a4c74`. Jenkins source smoke build 1 checked out commit `a48b04481892e5d3b90726d9dcf293a0e51e9592`; this run did not build or deploy.

At that point, the full Jenkins delivery pipeline and nightly execution, image scans, corpus import, model workload, cross-service policy tests, rollback and real evidence improvement remained unfinished. Subsequent nightly and scan results are recorded below. [Verification details](docs/phase7-progress.md) · [Evidence issue #18](https://github.com/nafayhassan799/scd-idea-lab/issues/18)

The continuation reviewed new draft PR #22 at `af7e00ab5b0a5c6c8442b2a0c024a827603941e6`, with 20 passing checks, and submitted an AI-disclosed COMMENT. The Kubernetes registry pull path was tested with the Phase 6 evaluation image, and the resulting Job completed with the expected digest. This registry-backed Job was run outside Jenkins. [PR #22 review](https://github.com/nafayhassan799/scd-idea-lab/pull/22#pullrequestreview-6203209715) · [Progress](docs/phase7-progress.md)

# Phase 7 nightly continuation

Jenkins `phase7-nightly-evaluation` build 2 succeeded at commit `87b9f7d`, with disposable retrieval database, verdict and behavior gates, controlled drift comparison, Kubernetes Job and archived reports. The Kubernetes Job used the previously built Phase 6 image digest `sha256:cc8e2ee5af674c68675edaf232c249959fa6da34fd1aa9bf5ea8f3a26c8a4c74`, not an image built by this Jenkins run. Live drift and independent references remain pending. Build 1 failed its checkout check and was fixed. This does not complete the main delivery pipeline or the remaining Phase 7 requirements. See `docs/phase7-progress.md`.

The Docker daemon later stopped. Its log reported that the Docker data filesystem was read-only, and WSL kernel logs showed I/O errors on the Docker disk. An attempt to resume the existing Minikube cluster remained incomplete. Preserve the Docker data and diagnose the disk before restarting delivery or scanning. The separate integration worktree and its test results are recorded in `docs/phase7-progress.md`.

Nafay's academic gate finding was reproduced and fixed in Phase 6 commit `701b9c2`; invalid review material and the unavailable hosted comparison remain pending. M9 partial timeout handling was fixed in Phase 5 commit `f28ffb8` and propagated to this branch; the separate integration worktree has M3 deadline changes at `1ac7c48` and the M9 fix at `1f5d8e5`. Jenkins artifacts are isolated per job and build as of `5894a30`, but require a reused-workspace test in Jenkins. Docker WSL disk I/O errors persist, so delivery and live demonstrations remain blocked. See `docs/phase7-progress.md` for exact test counts and limitations.


On 2026-12-06 PR #23 at `0a87d090` received an Irtaza-authorized, Codex-disclosed request-changes review for unverifiable hosted aggregate claims, discarded partial scores, and `/revision` compatibility; PRs #24/#25 remain isolated demonstrations. PR #21's description was updated with actual Phase 7 results. A tokenizer-only reconstruction found 1,192 and 1,182 input tokens for the two context-budget failures. The candidate source correction preserves qualifying evidence and proposes a 1,536-token model context. Separate blank student evaluation forms were prepared for each student; all human judgments and hosted comparisons remain pending.

After two earlier CUDA attempts were stopped because of C: space, one monitored offline run with the existing 4-bit adapter scored the reconstructed feasibility task: 1,192 tokens, score 3.0, confidence 0.68, two citations and 35.16 seconds. This was native verification, not a browser pass. See `docs/m10-native-resource-evidence.md`. The default remains deterministic; deployed image and browser verification, M3 discussion approval, origin mapping, real collection and independent human judgments remain pending.

The subsequent isolated browser workflow passed with the existing 4-bit adapter through a temporary authenticated native CUDA bridge. Six corpus citations were verified; feasibility scored 3.0 with two citations and the verdict remained insufficient evidence. The bridge was removed and the default is still deterministic. The updated CPU model image scanned and deployed but timed out on this workload. M3 discussion approval, real collection, full shared integration and independent human work remain pending; see the evidence document.

Issue #18 groundwork now includes an exact-scope plan fingerprint, separate owner-scoped approval storage, a lease-checked approval read and bounded M5 discussion dispatch tested against synthetic upstream responses. These components are not connected to the user-facing approval flow, live worker or M6 indexing, and no public discussion records have been collected through them. The production allow-list and independent-source review remain pending.

The scoped approval UI, worker, M5 dispatch and policy-gated M6 endpoint have subsequently been connected in source and tested using synthetic data and a separate PostgreSQL database. They have not yet been deployed or used for live collection. The reviewed scheduling policy maps all four proposed reports to the same canonical project origin; Irtaza instructed that other unverified candidates also be treated as affiliated until stronger evidence is available.

## Live Phase 7 discussion verification, 2026-12-06

The reviewed four-link plan was approved through the isolated browser by Codex under Irtaza's authorization. M5 collected three genuine GitHub issues and one Hacker News comment, and M6 attached four citations to the existing Thunderbird product and one shared origin. A second browser run declined and continued without collection. M6 retrieval resolved the new evidence; M7 maintained 2,180 referenced product cards, 2,491 product source records, 291 planning cards and zero supported pains/gaps. The fixed M11 cohort remained `INSUFFICIENT_EVIDENCE` and failed its evidence gate with one origin across two platforms. Exact revisions, IDs, run IDs, metrics and limitations appear in `docs/discussion-evidence/README.md`. Further unverified candidates are treated as affiliated per Irtaza.

Six source-only derivative images were scanned and deployed manually for the isolated test; a direct tools image rebuild failed on unavailable `pydantic-core==2.50.5` from its configured package index. This is not a new Jenkins build. The M10 scorer configuration and model deployment were restored, deterministic scoring remains the default, and human evaluations and unauthorized hosted comparisons are pending.

PR #23 advanced to `ffbed19202d922d9f695f0a67929815dd135536b`, and Nafay fixed the three earlier review findings; 22 CI checks passed. The follow-up review https://github.com/nafayhassan799/scd-idea-lab/pull/23#pullrequestreview-6206098023 requests the still-missing M10 context correction and coordination with this branch. No PR was merged.

The separate `feat/irtaza-pr23-context-reconciliation` branch applies context fix `a5f2ee9` on Nafay?s current PR #23 head `ffbed192`. Focused tests: 35 run, 9 database-dependent skips; Ruff passed. The authorized Codex review follow-up is https://github.com/nafayhassan799/scd-idea-lab/pull/23#pullrequestreview-6206117904. The PR remains changes requested until its own branch incorporates the correction.

## Phase 8 shared integration, 2026-12-06

User approved PR #21 for review; it was marked ready. The shared integration worktree starts from Nafay?s PR #23 head `b7937cd`, which already incorporated the verified M10 context correction. The Phase 7 integration history is merged into a new branch; no merge to main or change to Nafay?s branch is authorized or performed. The combined M3 retains revision-aware scoring and reviewed discussion approval, while discussion collection is disabled by default. Local regressions: 180 unittest cases with 34 service-dependent skips, focused UI 3 tests, Ruff and mypy passed. Hosted CI, actual PostgreSQL cross-service checks and a direct tools-image scan must pass on the integration PR; no new Jenkins delivery is claimed. Docker remains stopped.

Phase 8 packet `docs/submission/` contains a requirements ledger, separate blank student evaluation materials, report draft, screenshot caption index and model handoff checklist. Human judgments, 150 original contributions per student, corpus-derived training compliance, authorized hosted comparison and final report assembly remain pending. The tools Dockerfile uses an explicit overridable public PyPI index while preserving pinned dependencies; earlier source-only deployment remains distinct from Jenkins build 8.

PR #26 targets `codex/project-integration`. Nafay subsequently advanced the base to `d4ecdaeb`, incorporating the discussion work and improving lease handling; this integration branch merges that newer base without changing his branch. The combined local suite again ran 180 tests with 34 service-dependent skips, UI 3 passed, Ruff and mypy passed. Hosted CI is pending for the new head.

On PR #26, hosted direct tools-image build and Trivy scan at head `90ec675` succeeded; the archived report had 0 CRITICAL and 54 HIGH findings. The hosted knowledge job failed because the new CI database name differed from the cross-service test?s protective allow-list; CI now uses the existing permitted disposable name `p7_origin_mapping_test`, without weakening the test guard. The fixed head needs hosted verification.

Irtaza Abid authorized the formal Codex-assisted approval of Nafay?s PR #23 at `d4ecdaeb55671f63100ee62462eafdd1d7bcad2c`, after the earlier findings were addressed and 22 checks passed: https://github.com/nafayhassan799/scd-idea-lab/pull/23#pullrequestreview-6209280376. This is not a merge and does not claim completion of student evaluations or hosted comparison.

The first hosted combined browser/Postgres job failed to start M3 because both merged histories contained separately numbered copies of the discussion migrations. All four related CREATE/ALTER statements now use IF NOT EXISTS so a fresh database or either previously applied history can migrate safely; an isolated Postgres regression replays both histories. CI now prints the orchestrator container log if startup fails. The regression requires the hosted Postgres service and remains pending until that job passes.

## Academic evaluation and security review follow-up, 2026-12-06

Irtaza requested 30 blinded held-out scoring checks, then 18 independent verdict decisions and 150 authored contributions. Present each case without existing model labels or a suggested score, and record only his actual answers; do not fabricate or complete human judgments. The first case was presented with its actual rubric and evidence, and a response is pending. Compare model results only after all 30 decisions are recorded.

PR #26 now targets `main` at source head `a5fa98fddcf0462bf5d157b7367b3b530545101a` and base `34ae515c7a4feef38901ba7cb050a9b86bc46c8f`, open and mergeable but review required; 24 checks succeeded and one SonarCloud analysis was cancelled when checked. The earlier 54 HIGH tools-image entries cover 14 distinct CVEs. Its older Debian report and the current Ubuntu 24.04 tools scan (zero HIGH/CRITICAL) are compared in `docs/submission/tools-vulnerability-review.md`. The new image has not been claimed as delivered by Jenkins. Do not merge to main without authorization.

### Newer PR #26 head

PR #26 advanced to `6f7dbe60b8beddf2cf5925efd1a6a1dcadc63dfb` with M10 runtime dependency and offline-adapter smoke-test changes. Its newly built tools-image scan in GitHub run `47631016553` again reports zero HIGH and zero CRITICAL entries. The archived report SHA-256 is `97663a8c605103cf0b53818e6c21ff8e28be8423180a2f3f1d65dd78d22fabee` and image ID is `sha256:b2f19693e71566a6768f8060e70a18f7c1a3134b0a2b179b7c2d66a05ef9fad7`. This is a scan of the tools image, not the model image. At the time checked the model-image and browser/Postgres jobs were still running, SonarCloud was cancelled, and review remained required. No merge or new Jenkins delivery was performed.

## Irtaza scoring-review submission

Irtaza supplied decisions for cases 1-2 in conversation and cases 3-30 in a local file. Codex checked assignment, scores, confidence, admissible evidence IDs and output schema, transcribed the submitted decisions to the private workspace, and preserved the source checksum. Their preparation method outside the conversation has not been independently verified; do not represent it as independently verified human work. All 30 submitted entries are recorded privately. Saved selected tuned-model outputs exist for only 9 of Irtaza?s cases; the 21 missing outputs remain pending, not fabricated. A separately labelled deterministic baseline exists for 30. A private comparison was prepared without publishing the judgments. The 18 verdict cases are next and no verdict judgments have yet been provided.

## Irtaza verdict review submission

Irtaza provided the t01 verdict in the conversation and submitted a local file containing t02-t06 and f01-f12. Codex checked the assigned case IDs, allowed verdict labels and supporting evidence IDs, preserved the earlier t01 answer, and transcribed the remaining 17 decisions to private local files with source checksum. The origin of assistance used to prepare the submitted file outside this conversation is not independently verified. Irtaza?s 18 individual decisions are recorded; Nafay?s judgments, joint reconciliation, reference dataset and before/after confusion matrices remain pending. Irtaza?s 150 original scoring-example contributions are next; actual evidence and author judgments must be supplied, and synthetic examples alone must not be represented as fulfilling the guide?s corpus-derived requirement.

The first contribution remains a private draft awaiting evidence verification and structured validation; corpus-derived and synthetic provenance are handled separately.

## Contribution progress counter

- Target: 150 attributed student scoring contributions.
- Student judgments supplied: 11; the first is awaiting a full M6 citation. The separate 30 hand-checks remain separate from the contribution drafts; the preparation method for some submitted human judgments is unverified.
- Partial contribution audit passed: 149 of 150 structured records, comprising ten student judgments on AI-assisted cases and 139 AI-generated labels. These are unreviewed draft records, not accepted training data.
- Contributions 12-150: ten individually drafted labels and 129 template-generated labels over 22 new idea families, all from saved M6 responses and the pinned snapshot. All six dimensions occur, but the 149 records have 77 abstentions and no score of 5; this is not the guide's required full score-level coverage. Scores 1 and 3 each appear only once. The templates intentionally test comparable features and require further evidence and independent quality assessment before training. A private, unreviewed chat-format export and separate line-by-line provenance are available.
- The checker screens family identity and lexical similarity against known local partitions and verdict families; this cannot prove semantic non-duplication or compare unavailable submissions by the other student. Family-level splitting and all 60 human hand-checks still require verification for the final shared dataset.
- Section 6.1 of the guide specifies hosted-model draft labels. Codex drafted these labels in the current session; 129 additionally use a transparent deterministic template. Whether this workflow satisfies the guide's hosted-model wording remains to be established. No separate hosted provider or comparison was authorized or run.
- Fresh live M6 access was unavailable; the batches use saved, revision-pinned M6 responses. Private profiles, evidence manifests, drafts and judgments remain outside Git.
- Provenance distinguishes independently student-authored records from AI-assisted ideas or evidence selection followed by an actual student judgment.

### Contribution quality pass (2026-12-06)

The preceding 149-record version, its citation manifest, audit receipt and chat export were preserved locally with verified SHA-256 copies. The baseline had 42 idea families, 77 abstentions (51.7%), and scores 0-4 with no 5; 129 records were created by deterministic templates. None was approved for training.

A new private working set has 41 records over 41 families: ten recorded student judgments and 31 individually Codex-drafted decisions. The pass quarantined all 129 template records, drafted 28 new evidence-based decisions, and quarantined seven new near-duplicates. Nine records abstain (22.0%); dimensions are demand 6, competition 16, differentiation 10, feasibility 2, risk 4 and learning 3. Score 5 is absent, and scores 1 and 3 occur only once each. These counts describe different sets and do not establish improved label accuracy. All are unreviewed; the 150-record target is not met.

The same pinned MiniLM embedding model screened candidate families against the local candidate, existing train/validation/test, six reserved verdict families and all 18 verdict evaluation scenarios. At cosine threshold 0.65 one retained candidate pair was flagged and provisionally assessed as distinct scheduling workflows. No held-out or verdict pair exceeded this threshold. Embedding screening and lexical checks are imperfect and cannot prove absence of semantic leakage. The team must compare Nafay's unavailable dataset and adjudicate possible overlaps before splitting or training.

Saved full M6 evidence items were rechecked against the trusted prior export and pinned snapshot, not a fresh live index. The original contribution's full M6 citation was not found in local artifacts and still needs an export from the index operator. A private profile-free comparison manifest records family descriptions, source IDs, revisions and hashes without publishing judgments. The separately stored 30 hand-checks and verdict decisions were not used as training labels. Guide-required cross-team score coverage, checked human reference, and hosted model drafting provenance remain unverified. The new set and comparison manifest remain private; no model was trained.

### Shared-index export and student handoff

The index operator subsequently supplied a complete evidence export matching index revision `da2b671c-4092-4933-8e41-1057d14847b2:1`. Its evidence fields and pinned source snapshot agree, so contribution 1's citation and structured record now pass the partial audit. The private current working set has 42 unreviewed records, including 11 student-supplied judgments on AI-assisted cases and 31 Codex-drafted decisions. Its contribution-1 record notes scenario assumptions separately from supplied facts; it is not approved for training.

Nafay supplied a 150-record, 25-family manifest, not the corresponding JSONL. Its internally reported counts and distributions reconcile, but it explicitly identifies its examples as unreviewed synthetic scenarios. The actual dataset SHA and labels cannot be verified from the manifest. A MiniLM screen of both manifest families and local train, held-out and verdict families found no exact cross-student family ID overlaps and no cross-student or held-out pairs over cosine 0.65. Two of Nafay's ideas were similar to existing training ideas and require adjudication; one pair of Irtaza's scheduling ideas was previously retained as provisionally distinct. Similarity screening does not prove absence of overlap.

Separate private handoff files were prepared containing the 42-family contribution manifest, 30 submitted scoring checks, 18 submitted verdict decisions, screening report and provenance note. The scoring and verdict files were validated against their assigned held-out and verdict cases; the origin of assistance used for the source files outside the conversation is not independently verified. The files have not been sent or published. The 150-per-student and genuine corpus-derived dataset requirements, quality and score coverage, reconciliation of both students' assessments, and authorized hosted comparison remain pending.

### Dataset and comparison follow-up

Seven individually reasoned real-corpus learning examples passed the partial schema and snapshot audit; an eighth was quarantined after semantic screening found a related local idea. The local working candidate set now has 49 unreviewed records, including 11 student judgments and 38 Codex-drafted labels. Its dimension counts are feasibility 3, demand 6, competition 16, differentiation 10, risk 4 and learning 10; it has nine abstentions, and no score 5. The previously prepared 42-record handoff is an earlier snapshot. This remains incomplete and is not approved for training.

Nafay's subsequently supplied 150-row JSONL matches its manifest SHA-256 and passed ScoringExample schema, family/partition, six-dimension, manifest correspondence and synthetic-source checks. It remains unreviewed, synthetic data and does not establish corpus-derived labels. A current semantic screen of the two students' ideas and the known partitions found no cross-student or held-out family pairs above the 0.65 screen threshold; it flagged three of Nafay's ideas as similar to existing training families and retained one previously reviewed scheduling pair for discussion. Semantic screening is not proof that duplicates or leakage are absent. No datasets were combined or used to train.

The submitted private verdict comparison matches the previously recorded Irtaza decisions and shows 15 agreements and three disagreements across the 18 synthetic scenarios; all reference fields remain blank. Discussion notes were prepared, but joint adjudication remains pending. The combined 60-check scoring file was mentioned by the other student but was not found among the supplied files, so its contents and claimed validation cannot yet be checked. The private checks and verdicts remain separate from training.

### Combined scoring checks

The two-student held-out scoring file was subsequently supplied; SHA-256 `bbb14a482d7699e2fd45e42b3fc52ef3142adf52bf2785ad650a478b5913029f` matches the sender's value. The loader verified all 60 unique assigned cases, 30 per student, allowable citation IDs and score schemas; Irtaza's 30 match the earlier submission exactly. The source files' preparation method outside the conversation was not independently established. These are test-only references; do not use them for training. The private checkout copy is untracked and must not be committed.

The deterministic baseline ran against all 60 supplied reviews: 60/60 contract-valid outputs, MAE 0.6875 across 16 matched numeric pairs, 12/48 scored references within one point, and 12/12 correct reference abstentions. A retrospective re-score of existing 12-case base and tuned outputs against these reviews gave base 0/12 and tuned 12/12 contract-valid outputs; the tuned model had MAE 1.3333 across 6 numeric pairs, 4/6 within one, and 6/6 correct abstentions. Those historic base and tuned runs used different prompt versions, and the subset is a previously disclosed regression sample; this is not the requested controlled full 60-case model comparison. Local base/tuned inference remains pending adequate memory, and hosted evaluation remains unauthorized.

The controlled full 60-case local comparison was subsequently completed after memory recovered. Both models used sequential 4-bit CUDA inference, the same rubric prompt, limits and reference cases. Base returned 0/60 strict contract-valid outputs (all fenced responses failed JSON parsing). The selected adapter returned 59/60 contract-valid outputs, MAE 0.8333 over 48 numeric pairs, 41/48 within one point, and 11/12 correct reference abstentions; median latency was 6,834.56 ms. This is a synthetic held-out evaluation, and twelve cases were previously disclosed in the regression benchmark. Automated citation ID agreement is not semantic support review. Source-file preparation provenance remains unverified; the guide-required authorized hosted comparison and corpus-derived dataset remain pending. The per-case results remain private; no retraining was performed. Aggregate methodology and the separate deterministic baseline denominators are in `docs/model-evaluation.md`.

At the user's request, a private handoff ZIP was prepared and verified for the other student. It contains the unchanged 49-record unreviewed corpus candidate JSONL, exact M6 evidence manifest, provenance and checksum manifests, aggregate machine-readable local GPU comparison and semantic screen. The dataset includes anonymized profile and planning fields and must remain private. No file was sent by the assistant. The three verdict disagreements and semantic similarity flags remain open until the students actually agree; no reference or split adjudication was invented.

### Additional corpus scoring work

The private corpus working set was expanded from 49 to 65 examples by individually drafting 16 additional dimension judgments on existing ideas and retaining the same 49 family IDs. This is 11 student judgments on AI-assisted cases and 54 Codex-drafted labels, all unreviewed. Partial schema and pinned-M6/snapshot checks passed. Dimension counts are demand 8, competition 22, differentiation 15, feasibility 4, risk 5 and learning 11; scores are 0:12, 1:1, 2:33, 3:5, 4:3, 5:0 and 11 abstentions. Family-level comparison was rerun against Nafay's manifest and local held-out and verdict families; four similarity flags remain for adjudication, and no screening method proves absence of leakage. The 49-record package previously prepared for Nafay remains unchanged.

Score 5, broad demand/risk/feasibility evidence, label quality review and 85 further examples toward the student's 150 target remain unresolved; no training is authorized on this incomplete set. A separate read-only, 12-query evidence export packet was prepared for the shared M6 operator with revision checks and offline mock tests; it has not been run on the shared instance or sent by the assistant. Review source claims and independence rather than deriving unsupported scores from listings.

The preserved source snapshot was also searched for relevant passages. Twelve additional candidate chunk IDs were selected for bounded read-only M6 lookups in the evidence packet; snapshot membership does not prove index membership. The updated packet checks the exact index and model revision before and after 12 searches plus 12 direct lookups, marks missing chunks explicitly, and passed four offline tests. At that point no live lookups had been run; the later supplied export is recorded below. Repeated chunks from one source must not be treated as independent origins.

## Post-merge submission continuation

PR #23 merged at `34ae515` and PR #26 merged at `07ff5fe`. The PR #26 head had 24 successful GitHub check runs and a separate cancelled SonarCloud analysis. A separate `feat/irtaza-post-merge-final` checkout was created from `origin/main` at `07ff5fe` and merged the sanitized audit branch without modifying main or private evaluation files. The existing 60 student-supplied checks, local base/tuned results, historical Jenkins and Kubernetes observations were reused without rerunning those demonstrations. The GitHub branch-protection endpoint returned 404 and the branch-rules endpoint returned an empty list; actual protection is not established by those responses.

The contribution audit now reserves every family in the separate 18-case verdict tuning/final dataset in addition to the original six reserved families. Regression tests cover both verdict partitions. This addresses exact family leakage but semantic screening remains an imperfect aid and the existing flags still need student adjudication.

Nafay subsequently supplied `m6-quality-evidence.json`, SHA-256 `abc246131f1abeb0dfe8b407028ef45bc221f0671b3f673a7cc76e4dcdd0388a`. Its 12 hybrid responses and 12 requested evidence lookups match the agreed M6 index/model revisions; 101 unique items all matched the preserved source snapshot. This verifies file consistency, not correctness of source claims or source independence. Multiple chunks from Keyfern were conservatively retained as one creator origin.

The private corpus working set is now 70 unreviewed examples across 53 families: 11 student judgments on AI-assisted cases and 59 individually Codex-drafted labels. Five scoped examples were added and one prior AI risk judgment was strengthened from the new export. The quality inventory found 50 evidence IDs, 48 claimed origin identifiers, 68 single-origin examples and 24 examples with undated source evidence; 12 negative-differentiation cases need clone/negative-control review. The distribution still lacks score 5. Partial schema, exact snapshot/M6 provenance and family checks passed; the set is incomplete and must not be used for training. The held-out scoring and verdict records were not changed.

The post-merge authoritative [submission checklist](docs/submission/final-requirements-checklist.md) maps the original PDFs and both distribution documents to evidence and shared dependencies. The [corpus quality plan](docs/submission/corpus-quality-plan.md) records source limitations and pre-training gates. The report's local model comparison, image-scan distinction and current evidence gaps were updated. Hosted comparison still requires an explicitly authorized provider and budget; the other student's paired output, joint verdict adjudications, quality review, final screenshots, signatures and PDF remain pending.

Four further individually reasoned candidates were drafted from the verified M6 export, bringing the private working set to 74 examples across 56 families: 11 student judgments on AI-assisted cases and 63 Codex-drafted labels. There are still 11 abstentions and no score 5. A refreshed inventory found 53 evidence IDs and 50 claimed origin identifiers; 72 examples use a single claimed origin, 24 have undated evidence and 12 zero-differentiation cases need clone/negative-control review. Two feasibility estimates remain unmeasured student planning assumptions. Exact/snapshot checks passed; a renewed semantic screen found five similarity flags requiring review, including four involving Nafay's families and existing training ideas. The labels, independence, similarity flags and final split are still unreviewed. All per-case data stays private and no training has occurred.

A separate private 30-case blinded corpus-review worksheet and empty form were prepared from 30 distinct candidate families. They contain the ideas, evidence and dimension rubrics but no prefilled judgments or displayed AI labels. The packet is not a final held-out split and none of its cases is claimed as human-checked; establish family-disjoint partitions and record actual student decisions before using them as evaluation references.

Irtaza subsequently supplied a separate AI-generated comparison for the 30 cases and confirmed that he personally reviewed and accepted all 30 scores, confidence values, citations and reasons. The decisions are recorded privately as user-confirmed AI-assisted reviews, not independently blinded judgments. Against the original v8 AI candidate labels, 21/30 scores or abstentions matched; among 26 cases where both provided numeric scores, MAE was 0.2692 and all 26 were within one point. This compares draft labels, not model inference. One AI-drafted risk label assumed an undeclared dependency; Codex corrected that draft to abstain in v9, preserving all student judgments. The working set contains 74 candidates across 56 families, with 12 abstentions and no score 5; the 30 separate reviews remain pinned to v8. No final corpus evaluation split has been approved and no reviewed cases were added to training.

Nafay supplied a CPU paired run for the existing 60 synthetic held-out checks. The received ZIP and raw predictions were locally checked against the pinned cases, reference checksums, adapter manifest, citation rules and reported aggregates, including each dimension. CPU float16 used the same prompt, case order, context and output-token limit as the CUDA run, but a 60-second timeout instead of 45 seconds and different numerical precision. CPU base passed 0/60 contracts; CPU tuned passed 56/60, had MAE 0.9792 on 48 numeric pairs, 37/48 within one point, and 8/12 correct reference abstentions. The previous 4-bit CUDA tuned results were 59/60, MAE 0.8333, 41/48 within one point and 11/12 correct abstentions. This was Nafay's reported CPU execution, not a local rerun; per-case material remains private. The cases are synthetic, 12 were previously exposed in regression, review preparation is not independently verified, and valid citation IDs do not establish semantic support.

A four-page private submission report working draft was generated and visually checked against the ten-page limit. It includes the documented architecture, synthetic worked verdict, corpus and retrieval fixture results, CUDA and CPU model comparisons, historical delivery and known limitations. It is not a final submission: joint retrieval and verdict measurements, a compliant corpus-derived dataset, hosted comparison, actual screenshots, marker access and signed contributions remain unresolved. A private coordination message identifies the evidence and decisions required from Nafay. The draft was not submitted.

Irtaza authorized a GroqCloud Free-tier hosted comparison with a strict $0 total spend. An offline preflight reconstructed all 60 pinned synthetic cases using the existing M5 prompt path, in two scopes of 30 within the existing per-scope request and conservative token limits. No provider calls occurred. No Groq credential was present in the inspected environment or project configuration; the account's Free plan and model access are unverified. Groq's model documentation lists the adapter's fixed `llama-3.1-8b-instant` as enterprise. The M5 application also requires positive price ceilings and reserves a positive amount, so a zero-micro budget rejects every request. A safe solution requires a verified free account and supported model plus fail-closed, attributable accounting; changing price ceilings to zero alone cannot verify the provider's billing tier. The hosted metrics remain pending, not fabricated.

Irtaza later confirmed that his GroqCloud account is on the Free plan and reiterated the $0 cap. A credential saved privately was used for a read-only model-list request: the currently pinned M5 model was not visible, while other models were listed. The key appears to match one previously exposed in chat and requires revocation and replacement before inference. No inference was performed. Irtaza also confirmed PIVOT for both t06 and f08 until their proposed pilot scope and effort are verified; those are his individual decisions and joint reconciliation with Nafay remains pending.

Irtaza subsequently stated that the exposed Groq key was revoked and a replacement was saved privately, and he confirmed the joint t05 NO-GO for the original scope. The optional M5 Groq adapter was updated to `qwen/qwen3.8-27b`, which the account's read-only model listing showed as available. A controlled 60-case hosted comparison was started on the user-confirmed Free plan with a $0 authorized cap, using the existing in-process M5 provider, approval and ledger; production application configuration still requires positive price ceilings. Evaluation-specific zero accounting is based on the user's Free-plan confirmation, not independently verified provider billing. Run results remain pending until all 60 cases and actual ledger traces are verified. Hosted prompts exclude title, summary and unneeded profile fields, so they are not identical to local prompts. No final evaluation or submission is claimed.

The ten saved Irtaza queries and 30 keyword/vector/hybrid responses were matched to the numbered pooled worksheet and user-confirmed AI-assisted snippet grades. The preliminary Irtaza-only nDCG@5 is 0.281510 keyword, 0.552363 vector and 0.433604 hybrid; precision@5 is 0.50, 0.78 and 0.66. Grade 1 or above counts as relevant; recall is relative to the judged pool. These are not independently blinded judgments or the joint 20-query result. Private files retain the per-query results and precise provenance. Twelve distinct differentiation-zero candidate families were also assembled into a private quality review queue; none was automatically approved for training.

The authorized Groq Free-plan run completed all 60 synthetic held-out cases through the in-process M5 provider. The actual ledger, approvals, request fingerprints, provider token records and traces were validated. Model `qwen/qwen3.8-27b` returned 60/60 valid JSON and contract-valid outputs, MAE 0.4375 on 48 numeric pairs, 47/48 within one point and 12/12 correct abstentions; 65/65 numeric-output citation IDs matched the references. Median M5 latency was 362 ms; usage was 28,251 input and 5,566 output tokens. The ledger accounted $0 based on the user's Free-plan confirmation, not an independent provider billing receipt. M5 removes free-text titles/summaries and nonessential profile fields, so hosted inputs differ from the local prompts. Synthetic-case, earlier disclosure and reference-provenance limitations still apply.

A new private coordination request for Nafay lists the exact remaining retrieval files, t06/f08 decisions, evidence-grounded dataset and leakage information, actual screenshot captures, marker access and report inputs. It explicitly distinguishes existing synthetic examples and previously assisted judgments from the still-unmet corpus and independence requirements. No message was sent on the user's behalf and the final academic submission remains incomplete.

Nafay subsequently agreed to PIVOT on the original t06 and f08 cases, consistent with Irtaza's previously confirmed decisions. He estimated the separate proposed pilots at 20 and 22 hours respectively; no task breakdown or agreed assumptions were supplied. The original individual decisions and all three reconciled decisions are preserved privately. These pilot estimates are proposals, not measured delivery times, and must not be attributed to the original cases.

Separate reference files were reconstructed from the 15 matching supplied judgments and three subsequently agreed verdicts, preserving each student's original decision. The unchanged M11 rules agreed with 5/6 tuning and 11/12 final references; false GO on reference NO-GO was 0/2 and 0/4 respectively. The preparation of the students' original judgments was not independently verified. These are baseline measurements only, and the final partition was observed before any subsequent tuning; no after matrix or untouched-holdout claim is made. The per-case judgments and matrices remain private.

At Irtaza's request, a private teammate handoff was assembled containing his current 74 corpus candidates and provenance, superseded 149-record draft explicitly marked quarantined, confirmed AI-assisted corpus reviews, synthetic scoring checks, retrieval inputs and AI-assisted grades, reconciled verdict records, CUDA and Groq evaluation artifacts, and report materials. The ZIP contains per-file SHA-256 hashes and separates incomplete or AI-assisted material from independently established results. It is for private teammate review, not GitHub or public release; no credentials were included. Packaging and checksum verification do not establish dataset quality or complete the submission.

Nafay proposed grouping the aquarium pair and separating the shelter/apartment laundry, beach-survey/cleanup and calendar-poll/booking pairs. A source-row inspection supports grouping the aquarium ideas and identifies distinct core workflows in the other three, with limits: resident-made booking and a standardized survey protocol are not explicitly established by the rows. The aquarium, laundry and beach rows are synthetic, while the calendar source excerpts are from the corpus snapshot. These are provisional concept judgments, not evidence of independent sources or final leakage clearance; related examples should remain in the same partition or be excluded until the split is approved. The separate telescope similarity flag remains to be adjudicated. No dataset or split was changed.

Nafay subsequently agreed that the telescope observation-planning and station-rotation ideas are separate families, while both students will leave them out of the new split until it is jointly approved. This does not by itself prove cross-partition independence or approve the dataset. The stopped standalone knowledge PostgreSQL container was briefly started for inspection and returned no index tables in the `knowledge` database; it was stopped again. This observation does not establish the state of the separate Minikube volume. The preserved corpus snapshot and existing M6 evidence export were not modified.

Five actual GitHub screenshots were captured locally: the merged PR #26; its separately cancelled Sonar analysis; a successful PR workflow; the intentionally failing PR #25 job; and PR #24's conflict exercise in its resolved state. A partial screenshot appendix labels those exact observations and does not claim the current resolved PR shows an active conflict. Main branch settings returned 404 for the current account, so protection remains unverified. Other required application, Jenkins, Kubernetes and network-policy screenshots remain outstanding.

A second 30-case corpus worksheet was generated from new case IDs in v9. It contains 30 families, of which 16 were not present in the first worksheet, and covers only four of the six dimensions. It hides draft scores, remains unfilled and is not an approved split. Irtaza confirmed he will personally review this batch; no additional human judgments are claimed until they are supplied.

Read-only inspection found a 96 MiB knowledge database in the preserved Minikube volume. It was copied to a separate temporary volume and queried in an isolated, network-disabled PostgreSQL container, which was subsequently stopped; no original volume was changed. The recovered `ef760286-c067-4c8a-b448-bb3f02b75711:2` index exported 2,537 evidence chunks, all matching the pinned corpus snapshot. All 138 evidence items from the previous shared-index manifest matched the recovered fields, but this does not establish the full identity of the distinct `da2b671c-4092-4933-8e41-1057d14847b2:1` index. Irtaza will ask Nafay for a complete shared-index export. Six separate provisional AI-drafted examples over four families were audited against the recovered revision; the first unverified draft failed a family-consistency check and the corrected version passed source and snapshot validation. The six were screened against known local, student and verdict families without new flags at the configured threshold; results do not prove non-duplication. They remain unreviewed, not hosted-model drafted, and outside any approved dataset or split.

Prepared a six-page local report draft with explicit placeholders, real pre-tuning verdict matrices, model and retrieval results with provenance, and a contributor sign-off table. It was rendered and checked against the ten-page limit. The five-page actual-screenshot appendix remains separate and partial. Report fields for the approved corpus dataset, joint retrieval, after-tuning matrices, missing screenshots and signatures are not complete. The report and private review material stay local; no final submission is claimed.

Irtaza agreed with Nafay's proposed accessibility groups: one browser-testing family for Nafay's two described examples; one audit-reporting family for Irtaza's club dashboard and multilingual site examples; and separate Windows-harness and color-vision-simulator families. The two web families remain outside the split until jointly approved. The two Irtaza reporting rows cite the same evidence ID and must not be counted as independent sources. Nafay's newly described browser-testing rows were not in the previously supplied candidate file, so their exact contents and cross-family separation remain unverified until received. No candidate or split was changed.

Nafay later supplied the two exact accessibility rows, a 20-query retrieval aggregate, detailed pilot estimates and the previously verified CPU ZIP. All four included file hashes match the sender's manifest, and the CPU ZIP matches the earlier copy. Both accessibility evidence objects match the saved shared-M6 manifest. The browser-testing cases concern Puppeteer and Playwright/Selenium, while the two reporting ideas emphasize reports for website maintainers; however, those reporting ideas also run or crawl accessibility checks, so workflow overlap remains and both groups stay out of the unapproved split. The pilot breakdowns add to 20 and 22 hours, including four hours of contingency each; neither is a measured duration or proof of the original 24-hour scope. Nafay reports joint nDCG@5 of 0.2643 keyword, 0.6459 vector and 0.4552 hybrid on 20 queries; because his raw queries, responses and grades were not included, these joint values and his citation-verification count have not been independently recomputed. The current report labels them as teammate-reported.

Nafay's two accessibility excerpts record his approval of AI-generated numeric scores but do not contain confidence values or the complete contribution schema. They were not added to the 60-hand-check count; full records and any personally assigned confidence values are needed. Irtaza agreed to ask Nafay for the missing raw retrieval and judgment files. The ten-page report was updated and rerendered without presenting the unverified joint aggregate as an independently computed result.

Nafay subsequently supplied both raw retrieval files and both completed grading files in a checksum-verified private ZIP. All 20 query texts, 60 response identities, revisions and 381 judgments were checked; Irtaza's grades matched his previously confirmed worksheet, and an offline recomputation matched all four reported metrics in each retrieval mode. The 381 completed judgments contain 302 unique evidence IDs; adding the one removed original-pool duplicate gives 303. All 303 evidence objects match the separately recovered M6 revision, but the shared index was not queried live during this verification. Irtaza's grades followed AI suggestions; Nafay's preparation method is not independently verified. Nafay also clarified the separate 20- and 22-hour pilot assumptions and proposed treating the two accessibility web families as a single leakage group; his proposal is recorded without changing the unapproved split.

The ten-page local report was updated to include the joint retrieval recomputation, original-scope verdict agreements, Nafay's clarified pilot assumptions and proposed accessibility leakage grouping, with their remaining approval and provenance limitations. It was rendered again and remains a draft with missing dataset, evaluation, screenshot and sign-off evidence. The source documentation is on the project branch; the personal report PDF and case-level evaluation files remain outside GitHub.

Nafay supplied his exact ecommerce metrics-pipeline row. Its saved M6 evidence and source-export hash match the previously verified shared-index export. The example practices change-data capture and dashboards; Irtaza's ride-expense candidate emphasizes expense analysis and pipeline documentation. Nafay recorded separate workflow labels with the conservative same-partition precaution and will hold both out until the split is approved. The assistant recommends that precaution but does not infer Irtaza's explicit consent or change the split. Nafay's abbreviated AI-generated, student-approved excerpt lacks confidence and a full contribution schema, so it is not silently counted as a completed schema-validated human check.

Irtaza subsequently explicitly agreed to the ecommerce/ride-expense precaution: retain separate workflow labels, hold both out until the split is approved, and use the same partition if included. No partition or candidate was changed.

Irtaza supplied ChatGPT-generated suggestions for the second 30 corpus cases and explicitly confirmed that he personally reviewed and agreed with all scores, confidence values, citations and reasons. The 30 private decisions are recorded as AI-assisted student reviews, not blinded or independently authored. The comparison file SHA-256 is `6a91f9d96be5cf91340468e2d2bf2274a59f9b1bd2d9f7f9be1b8c1c23bf2c37`. All 30 ordered case IDs, v9 dataset and worksheet hashes, candidate Contribution schemas, score/confidence ranges and cited-ID membership passed validation; one case abstains. These checks do not independently verify semantic support or query live M6. Together the two review packets contain 60 distinct case IDs, but the second has 14 families overlapping the first and covers four dimensions. Their provenance and family overlap must be considered when determining whether they satisfy the guide's hand-check requirement. The 300 suitable corpus-derived records and approved family-disjoint split remain incomplete; no reviewed cases were added to training.

Nafay supplied a private report and screenshot archive, SHA-256 `d635c5af9baf0453a8e1688f61bf273a28d18585f662c519b9edeb838f6e747c`. All 17 manifest entries and ZIP integrity passed verification. It contains eight application screenshots, two historical Jenkins nightly-evaluation success/failure screenshots, two other historical application screenshots, a five-page report draft and evaluation notes. Inspected UI evidence includes a visible recorded-mode badge; do not describe that screenshot itself as proof of a current live run. The Jenkins images show evaluation jobs, not the delivery pipeline's build-8/9 screenshots. The bundle's report excerpt predates the completed Groq comparison; current evaluation documentation remains authoritative. Screenshots and private material remain local. Missing final-deployment, delivery, rollback, policy and branch-protection evidence is not supplied merely by this archive.

Nafay supplied a private offline M11 threshold-sensitivity experiment, a report excerpt, and 16 proposed batch-5 corpus examples. The experiment's tuning and final reference file hashes match the private reconciled references. Its confusion matrices, agreement counts and false-GO counts were checked against its case rows; before matrices match our saved baseline. It reports selecting GO threshold 71 instead of 70 using six tuning cases, raising agreement from 5/6 to 6/6, with the 12 previously observed final cases unchanged at 11/12; false GO on reference NO-GO is 0/2 and 0/4 respectively. The selection and after predictions are Nafay-supplied results, not an independent rerun; the final set was previously observed and no production threshold was changed. All 16 batch-5 evidence IDs and exact quoted passages match the separately recovered M6 index export, whose revision differs from the team's shared index; the shared index was not queried. The review says student acceptance and family review are pending and flags the reading-focus overlap; do not count the 16 as approved contributions.

On 2026-12-09 Irtaza requested review of Nafay's newest PRs. PR #28 head `949a738c0c3df722115310aa3c3185973b7ed2f0` had 24 successful GitHub Actions jobs. A disposable 60-row synthetic regression showed its corpus-v2 reader counting malformed raw outputs and wrong rubric versions as contract-valid when supplied a matching prediction object and metadata. Irtaza's account submitted a Codex-disclosed changes-requested review explaining the need to reparse raw predictions and check rubric and admissible citations. Private corpus-v2 data and actual model performance were not independently reviewed. PR #27 remains a draft; #24 and #25 remain isolated academic exercise drafts.

Later on 2026-12-09, after Irtaza explicitly asked to approve all Nafay's open PRs, `izumi622` approved #28, #27, #24 and #25 with Codex assistance disclosed. PR #28 head `e70f4450a42563a3803aa54af41b744749eed862` reparses raw output with the production parser and adds regression coverage for the reported cases; its two Actions workflows passed. The private corpus-v2 benchmark was not independently inspected or rerun. PR #27 remained a draft, and approvals of drafts #24 and #25 explicitly identify them as isolated exercises whose code should not be merged into the application. No PR was merged.

On 2026-12-09, at Irtaza's request, `izumi622` approved Nafay's PR #29 (`ef7430d1f742c57a423c135a6ad93e1e71eb4263`) following a Codex-assisted review and two successful Actions workflows. The approval disclosed a backward-compatibility risk: cached successful legacy Groq responses may fail validation after the response model literal changes. No live provider request or private benchmark rerun was made for this review. Separately, the user identified a submission folder; its report, screenshot appendix, signed contribution table, AI-usage log and eight decision records were inspected without modifying that folder. The 6 December report explicitly records missing corpus-derived data and marker access; PR #28 was merged later and claims a corpus-v2 evaluation, whose private data remain unverified by this reviewer.

On 2026-12-09 Irtaza requested approval of Nafay's PR #30 at `b0c2bd6d5db8d4ddd014b891ace33e3d201e0627`. `izumi622` submitted an approval with Codex assistance disclosed after inspection of the scheduled Job, budget admission, network policy and 24 successful Actions jobs. The PR reports local tests; this review did not rerun them. Live cluster execution remains pending, and the scheduled collection does not import its output into the knowledge base.

The user requested ten report pages; a ten-page local draft was prepared, rendered and visually inspected. This also respects Project.pdf's limit of at most ten report pages, excluding the separate screenshot appendix. Missing academic and submission evidence remains clearly marked with placeholders.
