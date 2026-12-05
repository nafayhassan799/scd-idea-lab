# Idea Lab implementation handoff

Read this first at the start of each phase. The current update is under [Phase 2 handoff](#phase-2-handoff). Sections A–K preserve the Phase 1 handoff as historical context.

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
