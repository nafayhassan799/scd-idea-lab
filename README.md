# Idea Generator with Go / No-Go

CS4032 semester project by Nafay Hassan (24i-3095) and Irtaza Abid (24i-3085).

Idea Lab is the student workspace for registration, profiles, Discover, validation activity, verdicts, evidence challenges, idea history, what-if revisions, and comparison. Discover and Validate use the signed-in student's saved profile and can run against the indexed corpus when the live services are enabled. The portfolio and thin-evidence fixtures reproduce the assignment's worked verdict and abstention examples with synthetic citations.

## Run the recorded workflow

With Docker running, set a local Postgres password and start the stack from the project root. Use `.env.example` as the variable list if you prefer a local `.env` file. Keep the same database password when reusing the Compose volume.

```powershell
$env:POSTGRES_PASSWORD = Read-Host 'Choose a password for the local Postgres database' -MaskInput
docker compose up --build
```

Open the web app at `http://127.0.0.1:8004`. Create an account, save a portfolio profile with 10 hours per week over eight weeks, and choose **Validate → Use example → Run validation**. The API reference is at `http://127.0.0.1:8002/docs`. The PowerShell examples below exercise the same flow directly.

```powershell
$scdBase = 'http://127.0.0.1:8002'
$scdCredentials = @{
    email = 'student@example.com'
    password = Read-Host 'Choose a local demo account password of at least 8 characters' -MaskInput
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$scdBase/auth/register" -ContentType application/json -Body $scdCredentials
$scdSession = Invoke-RestMethod -Method Post -Uri "$scdBase/auth/login" -ContentType application/json -Body $scdCredentials
$scdHeaders = @{ Authorization = "Bearer $($scdSession.access_token)" }
$scdProfile = @{
    skills = @('Python', 'SQL')
    hours_per_week = 10
    weeks_available = 8
    team_size = 2
    compute = 'laptop'
    goal = 'portfolio'
    interests = @('education')
} | ConvertTo-Json
Invoke-RestMethod -Method Put -Uri "$scdBase/profile" -Headers $scdHeaders -ContentType application/json -Body $scdProfile
$scdRequest = @{
    title = 'Campus import helper'
    idea = 'Reduce repeated manual uploads for a student society.'
    fixture = 'portfolio'
} | ConvertTo-Json
$scdRun = Invoke-RestMethod -Method Post -Uri "$scdBase/validate" -Headers $scdHeaders -ContentType application/json -Body $scdRequest
Invoke-WebRequest "$scdBase/runs/$($scdRun.run_id)/events" -Headers $scdHeaders |
    Select-Object -ExpandProperty Content
Invoke-RestMethod "$scdBase/runs/$($scdRun.run_id)" -Headers $scdHeaders
```

Repeat login and profile steps for an existing account. Try `fixture = 'thin-evidence'` for abstention. Editing weekly hours from 10 to 1 changes a new portfolio run to NO-GO while the original run keeps its saved profile version. Sessions expire after 12 hours and can be revoked through `POST /auth/logout`.

`GET /runs` lists the signed-in student's runs from newest to oldest. Send `limit` (default 20, maximum 100) and the returned `next_offset` as `offset` to list more. The run detail and progress routes can reopen a past verdict or its events after a restart. Send `Last-Event-ID` to replay just the events after that sequence. Only the owner can read the run or its events. Postgres keeps the submitted idea, profile snapshot, result and progress events. The worker reclaims interrupted runs after a 30-second lease expires and stops after three interrupted attempts. The worker can safely repeat the current M11 request because it produces a deterministic result without changing external state.

## Clarification and budget approval

In **Validate**, select **Use example**, then choose **Guided search** and start the run. The orchestrator asks who would use the idea first because the recorded deeper evidence covers student clubs. **Another audience** continues with the initial evidence. **Student clubs** opens a budget prompt that compares the estimated pages, tokens, steps, and cost with the run's limits.

**Approve recorded search** loads the recorded student-club evidence and reaches the portfolio verdict. **Continue without search** skips the simulated search and returns INSUFFICIENT EVIDENCE. The UI shows simulated usage separately from actual spend, which is $0.00. Both checkpoints are stored in Postgres and can be reopened from Idea history. A run keeps the same ID and saved profile through clarification, approval, and scoring.

For API use, start Validate with `fixture: "guided-evidence"` and use the returned run ID. Send `{"audience":"student-clubs"}` or `{"audience":"other"}` to `POST /runs/{run_id}/answer`. Send `{"decision":"approve"}` or `{"decision":"decline"}` to `POST /runs/{run_id}/approve` while the run is waiting for approval. Identical retries preserve the stored decision. Conflicting decisions return HTTP 409. The event stream closes at a checkpoint and can be reopened with `Last-Event-ID` after a decision.

## Compare ideas and apply a what-if

`GET /ideas` lists the latest version of each idea. `GET /ideas/{idea_id}/versions` lists that idea's versions and their run IDs. Both use the same pagination fields as run history. `GET /compare?left={run_id}&right={run_id}` compares completed runs on all six dimensions and preserves visible abstentions. Both runs must belong to the signed-in student.

For an eligible recorded portfolio result, `GET /ideas/{idea_id}/whatif` returns a concrete edit that narrows the idea to student clubs. Submit the offered `change_id` and `base_version` to the same endpoint to queue version 2. The workflow reruns M11 with a recorded competition score and related evidence for the new scope. It reuses the original profile snapshot, so profile changes do not affect the comparison. A stale apply request returns HTTP 409.

```powershell
$scdIdeaUrl = "$scdBase/ideas/$($scdRun.idea_id)"
$scdOffer = Invoke-RestMethod "$scdIdeaUrl/whatif" -Headers $scdHeaders
$scdChange = @{ base_version = $scdOffer.base_version; change_id = $scdOffer.options[0].change_id } | ConvertTo-Json
$scdRevision = Invoke-RestMethod -Method Post -Uri "$scdIdeaUrl/whatif" -Headers $scdHeaders -ContentType application/json -Body $scdChange
Invoke-WebRequest "$scdBase/runs/$($scdRevision.run_id)/events" -Headers $scdHeaders |
    Select-Object -ExpandProperty Content
Invoke-RestMethod "$scdBase/compare?left=$($scdRun.run_id)&right=$($scdRevision.run_id)" -Headers $scdHeaders
```

This demo takes the portfolio example from 70.5 (GO, BORDERLINE) to 73.5 (GO, STABLE). The original version and verdict stay available. The concrete edit currently comes from the recorded scenario.

## Challenge a claim

In a new portfolio run, press **Challenge** beside the Demand & pain claim. The Critic defends the claim because the cited passage describes a weekly manual import. Challenge the Risk claim to see removal. Its cited build-time estimate supplies no evidence about the limits on access or upload retention. **Open revised verdict** opens the recomputed run, where the Risk score abstains and the Verdict Engine returns INSUFFICIENT EVIDENCE. Both versions and the challenge reasons stay available in history.

The gateway accepts `POST /ideas/{idea_id}/challenge` with `base_version` and `dimension`. It returns the review and the new run ID when a claim was removed. `GET /runs/{run_id}/challenges` returns saved reviews for that version. The current Critic checks versioned rules for recorded claims only. An unfamiliar claim returns **Review unavailable**.

## Discover ideas

With a saved profile, open **Discover** and leave the niche blank for a general search or enter **Education** or **Developer tools**. The Ideator matches the recorded catalog by niche and hours and uses skills and interests to order the proposals. One recorded debate round surfaces gap evidence and removes the calendar proposal after the Critic verifies a same-audience duplicate. Remaining ideas go through Validate and appear with ranked verdicts and evidence links. Use **Open verdict** to see all six dimensions. The validation runs also appear in Idea history.

Choose **Live indexed evidence** to search the current M7 analysis. Enter a niche label, representative term, or niche ID, or leave it blank to review up to six profile-ranked niches. Each prototype starts from a supported gap with at least two distinct cards and origins. The Skeptic presents related products when M7 supplies counterevidence. The Critic removes a proposal only when an indexed excerpt explicitly matches its feature and audience. Up to four reviewed proposals can enter live Validate with the cited gap and pinned M6 revision. Discover reports insufficient gap evidence when the selected niches supply no qualifying proposals.

Live Discover requires the [M7](k8s/trends/README.md) and [M9](k8s/validation/README.md) overlays on Kubernetes and an up-to-date M7 analysis. For Compose, add the student app and live wiring files to the existing scouting, knowledge, trends, and validation stack. Supply the normal app `POSTGRES_PASSWORD` and the documented service credentials in the ignored environment file. Import the corpus and refresh M7 before running live Discover.

```powershell
$scdCompose = @('--env-file','.scd-tools/phase2.env','-p','scd-phase2','-f','docker-compose.yml','-f','docker-compose.scouting.yml','-f','docker-compose.knowledge.yml','-f','docker-compose.trends.yml','-f','docker-compose.validation.yml','-f','docker-compose.live.yml')
docker compose @scdCompose up -d --build --wait
```

The gateway accepts `POST /discover` with an optional `niche` and returns a run ID. `GET /discover/{run_id}` returns the saved debate and current states of its Validate runs. The UI refreshes until they finish. A niche with no recorded match or a profile with too few hours returns an explanation and an empty list. The current search uses a synthetic catalog and recorded scoring. Live niche analysis, retrieval, and proposal generation remain separate integrations.

## AgenticOps

Open **AgenticOps** to see your run counts, verdict outcomes, approval decisions, recorded search cost, actual spend, and measured call latency. The dashboard shows average and 95th-percentile latency for completed Verdict Engine calls and recorded Critic reviews. Select a run to inspect timestamped events and claim reviews. You can also open the trace from the **Run activity** card in Validate.

Use **Replay verdict** to send the stored inputs back to the Verdict Engine under its current rules. Replay compares the entire returned verdict with the original and reports changed fields, including a changed rules version. It uses the saved evidence and scores, creates no new idea version, and leaves the original trace intact.

```powershell
Invoke-RestMethod "$scdBase/metrics" -Headers $scdHeaders
Invoke-RestMethod "$scdBase/runs/$($scdRun.run_id)/trace" -Headers $scdHeaders
Invoke-RestMethod -Method Post -Uri "$scdBase/runs/$($scdRun.run_id)/replay" -Headers $scdHeaders
```

The current dashboard covers the signed-in student's recorded Validate runs, including verdicts produced by Discover. Older events without timestamps or measured latency keep those fields blank.

## Live scouting and controlled fetches

M4 collects a bounded sample from Hacker News, GitHub and npm. M5 performs all upstream calls and enforces provider limits, cache policy and run or job budgets. The normalized public records can be indexed for Discover and Validate.

Use three distinct service credentials with at least 32 characters each. This PowerShell example generates temporary local credentials in the current shell.

```powershell
$env:TOOLS_FETCH_TOKEN = [guid]::NewGuid().ToString('N')
$env:TOOLS_BUDGET_TOKEN = [guid]::NewGuid().ToString('N')
$env:SCOUTS_API_TOKEN = [guid]::NewGuid().ToString('N')
$env:SCD_SCOUT_IMAGE_TAG = git rev-parse --short HEAD
docker compose -p scd-scouting -f docker-compose.scouting.yml up --build --wait
& .venv/Scripts/python.exe -m tests.smoke_scouting --scouts-container scd-scouting-scouts-1
```

The host accesses M5 at `127.0.0.1:8008`. Inside Compose, M4 is on the internal network and reaches M5 at `http://tools:8000`. M4 does not publish a host port in Compose. The smoke command reaches M4 from inside its container and reports live provider counts and provenance. View source events with `docker compose -p scd-scouting -f docker-compose.scouting.yml logs tools scouts`.

Without Docker, install the development requirements from the project root. Set the same credential variables in the processes that need them and start these in separate terminals.

```powershell
& .venv/Scripts/python.exe -m uvicorn services.tools.main:app --host 127.0.0.1 --port 8008
& .venv/Scripts/python.exe -m uvicorn services.scouts.main:app --host 127.0.0.1 --port 8009
```

The tools process needs both `TOOLS_FETCH_TOKEN` and `TOOLS_BUDGET_TOKEN`. Scouts need `TOOLS_FETCH_TOKEN` and `SCOUTS_API_TOKEN`. Optional `TOOLS_GITHUB_TOKEN` authenticates public GitHub search. `TOOLS_STATE_DB` defaults to `.scd-tools/state.sqlite3` outside Docker. `SCOUTS_TOOLS_URL` defaults to `http://127.0.0.1:8008` outside Docker. The configuration names are listed in [.env.example](.env.example).

Enroll the run or job before fetching. From a local PowerShell shell with the credentials set:

```powershell
$scdTools = 'http://127.0.0.1:8008'
$scdScope = @{kind='job'; id="demo-$([guid]::NewGuid().ToString('N'))"}
$scdBudget = @{scope=$scdScope; pages=8; steps=16} | ConvertTo-Json
$scdAdmin = @{Authorization="Bearer $env:TOOLS_BUDGET_TOKEN"}
Invoke-RestMethod -Method Put -Uri "$scdTools/budgets" -Headers $scdAdmin -ContentType application/json -Body $scdBudget

$scdRequest = @{scope=$scdScope; query='task scheduling'; limit_per_source=2} | ConvertTo-Json
$scdScoutAuth = @{Authorization="Bearer $env:SCOUTS_API_TOKEN"}
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8009/scout' -Headers $scdScoutAuth -ContentType application/json -Body $scdRequest

$scdFetch = @{scope=$scdScope; operation='github_search'; query='task scheduling'; limit=2} | ConvertTo-Json
$scdFetchAuth = @{Authorization="Bearer $env:TOOLS_FETCH_TOKEN"}
Invoke-RestMethod -Method Post -Uri "$scdTools/fetch" -Headers $scdFetchAuth -ContentType application/json -Body $scdFetch
```

Use the on-demand example with the host-native M4 process. With Compose, use the smoke command or run the job from the scout container after enrollment.

```powershell
& .venv/Scripts/python.exe -m services.scouts.cli --job-id $scdScope.id --limit 2 --query 'task scheduling'
docker compose -p scd-scouting -f docker-compose.scouting.yml exec -T scouts python -m services.scouts.cli --job-id $scdScope.id --source hackernews --limit 2
```

The CLI emits JSON on stdout. Use a unique admitted job ID for each scheduled collection. It exits with code 2 when every selected source is unavailable. Scheduled Kubernetes workloads and the M3 approval and M13 trace integrations are pending. The [scouting contract](docs/scouting-contract.md) gives error codes, operation schemas, source policies and deployment boundaries. The [handoff](context.md) records the verified implementation and remaining work.

## Knowledge base and ingestion

M6i replays source snapshots into a dedicated PostgreSQL database with pgvector. M6 serves keyword and vector retrieval, hybrid reranking, citation lookup, and source coverage. Redis caches search results by index revision. M6 supplies the evidence used in live Validate and the M7 analysis used by live Discover.

Set `KB_API_TOKEN` to a separate 32+ character service credential and `KB_POSTGRES_PASSWORD` to a URL-safe local database password. Keep the Phase 1 credentials from the [scouting setup](#live-scouting-and-controlled-fetches). Store local credentials outside the snapshot mount. The example below uses environment variables in the current shell and a project dedicated to the knowledge stack.

Use the original database credential when reusing an existing Phase 2 volume. The local verified stack stored its values in the ignored `.scd-tools/phase2.env` and passed that file to Compose with `--env-file`.

```powershell
$env:KB_API_TOKEN = [guid]::NewGuid().ToString('N')
$env:KB_POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:SCD_KB_IMAGE_TAG = git rev-parse --short HEAD
$scdCompose = @('-p','scd-phase2','-f','docker-compose.scouting.yml','-f','docker-compose.knowledge.yml')
New-Item -ItemType Directory -Force .idea-lab-data | Out-Null
docker compose @scdCompose --profile jobs build
docker compose @scdCompose up --wait
```

To collect a bounded public source snapshot, the operator admits the plan using the M5 budget credential from the host. The job uses the M4 service and receives its own Scout credential. Choose a batch ID once for each deliberately approved collection plan. Rerun the same collection command and snapshot after an interruption.

```powershell
& .venv/Scripts/python.exe -m jobs.ingestion.collect admit --batch p2-corpus-v1
docker compose @scdCompose run --rm --entrypoint python ingestion -m jobs.ingestion.collect collect --batch p2-corpus-v1 --snapshot /snapshots/p2-corpus-v1.jsonl
docker compose @scdCompose run --rm ingestion --snapshot /snapshots/p2-corpus-v1.jsonl
Get-Content tests/smoke_knowledge.py -Raw | docker compose @scdCompose exec -T kb python -
```

The model is checksum-verified at build time and used offline at runtime. `KB_SNAPSHOT_DIR` overrides the ignored host snapshot directory. `KB_CACHE_TTL` defaults to 300 seconds. In Compose, `KB_DATABASE_URL` and `KB_REDIS_URL` point at `kb-db` and `kb-cache` on the internal network. M6, Postgres, and Redis have no published host ports. See the [API contract](docs/knowledge-api.md), [collection and evaluation](docs/knowledge-dataset.md), and [verification handoff](context.md).

## Niche analytics

M7 clusters canonical M6 cards with their existing MiniLM embeddings, reports monthly source observations, and surfaces repeated, cited pains or candidate gaps when the evidence supports them. Live M7 is an internal service. The recorded application workflows remain available.

In the ignored `.scd-tools/phase2.env` add distinct 32-character or longer values for `KB_ANALYTICS_TOKEN`, `TRENDS_API_TOKEN`, and `TRENDS_REFRESH_TOKEN`. Keep the existing credentials when reusing the Phase 2 volume. Use the existing snapshot to fill the new update-date column.

```powershell
$env:SCD_KB_IMAGE_TAG = git rev-parse --short HEAD
$env:SCD_TRENDS_IMAGE_TAG = $env:SCD_KB_IMAGE_TAG
$scdCompose = @('--env-file','.scd-tools/phase2.env','-p','scd-phase2','-f','docker-compose.scouting.yml','-f','docker-compose.knowledge.yml','-f','docker-compose.trends.yml')
docker compose @scdCompose --profile jobs build kb ingestion trends
docker compose @scdCompose up -d --wait kb trends
docker compose @scdCompose run --rm --no-deps ingestion --snapshot /snapshots/p2-corpus-v1.jsonl
docker compose @scdCompose exec -T trends python -m services.trends.refresh --job-id local-m7-refresh
```

Only the M7 analytics network connects `trends` to `kb:8000`. M7 uses no host port or external network and saves its current analysis on the `trends-state` volume. The Compose health check verifies process liveness before the initial refresh. Use `/ready` to check that the analysis matches M6. See the [API and integration contract](docs/trends-api.md), [student evaluation worksheet](docs/trends-review.md), and [Phase 3 verification](context.md#phase-3-handoff).

## Live validation scoring

M9 exposes four parallel workers through one internal service. It verifies M6 evidence and the index revision and returns six scoring slots and an M11-compatible payload. The current backend runs a deterministic rubric baseline.

On the [Kubernetes deployment](k8s/validation/README.md), choose **Live evidence** in Validate. Enter the target audience and one core feature. The orchestrator sends the saved idea and profile to M9, saves the exact inputs sent to M11, and displays the verified citations with the verdict. An optional public npm query pauses for approval. Approval authorizes up to two upstream page attempts and one fetch step. The lookup is traced separately. The scoring workers use evidence that is already indexed and verifiable. Declining skips the external request and continues with live scoring.

On a completed live verdict, use **Challenge** on a scored dimension to check whether the deterministic rubric reproduces its claim at the saved knowledge revision and observation date. A reproducible claim keeps its score and citations. A claim that fails a comparable audit is replaced with an abstention in a new verdict. A changed evidence basis or a tuned model claim is marked unreviewed. The audit uses indexed evidence and makes no hosted model call.

Use **What-if** on the latest live verdict to edit its audience or core feature and create a new idea version with the same saved profile. A what-if run retrieves indexed evidence and reruns affected scoring workers. A completed worker can be reused when its basis and the evidence model match. This action uses no public-search approval or dispatch. Use **Compare this version** to inspect the score changes.

Add a distinct 32-character or longer `VALIDATION_API_TOKEN` to the ignored Phase 2 environment file. Keep the existing `KB_API_TOKEN`, `TRENDS_API_TOKEN`, and database credentials. From the repository root, extend the [M7 Compose setup](#niche-analytics) with the following commands.

```powershell
$env:SCD_VALIDATION_IMAGE_TAG = git rev-parse --short HEAD
$env:SCD_KB_IMAGE_TAG = $env:SCD_VALIDATION_IMAGE_TAG
$scdCompose += @('-f','docker-compose.validation.yml')
docker compose @scdCompose build kb validation
docker compose @scdCompose up -d --wait kb trends validation
Get-Content tests/smoke_validation_scorers.py -Raw | docker compose @scdCompose exec -T validation python - | Set-Content -Encoding utf8 .idea-lab-data/phase4-validation-smoke.json
& .venv/Scripts/python.exe -m tests.smoke_validation_scorers --replay .idea-lab-data/phase4-validation-smoke.json
```

Use `VALIDATION_KB_URL` and `VALIDATION_TRENDS_URL` only for the permitted internal endpoints or localhost tests. M9 has no published port and needs no external inference. The smoke captures live scores and replays the exact payloads through the existing M11 HTTP application. See the [API and integration proposal](docs/validation-api.md), [scoring rubric](docs/validation-rubrics.md), and [Phase 4 handoff](context.md#phase-4-handoff).

## M10 scoring model and dataset

M10 is a standalone internal scorer. M9 uses the deterministic baseline by default and can opt into M10 after a checksum-verified tuned artifact is available. The current Qwen base is pinned by revision and SHA-256, with local GPU and notebook training commands in the [training guide](docs/model-training.md). Keep base, adapter and merged artifacts outside Git.

Regenerate the 420 synthetic rubric candidates with `python -m jobs.scoring_model.dataset`. The [dataset guide](docs/model-dataset.md) describes the family-disjoint splits and independent student workflow. The [60-case worksheet](data/m10/v1/review.md) hides the proposed answers and is ready for both students.

Add `docker-compose.model.yml` to the Phase 4 Compose files and configure the model token and artifact paths locally. M10 readiness requires the verified artifact and its expected model ID. The [API and fallback guide](docs/scoring-model-api.md) details the disabled-by-default M5 provider, budget approval, and offline runtime. See the [evaluation protocol](docs/model-evaluation.md) and [Phase 5 handoff](context.md#phase-5-handoff) for verification.

## M13 evaluation and post-ingestion drift

Run `python -m jobs.evaluation fixture --output .idea-lab-data/evaluation/fixture` for deterministic local checks. Pass the isolated M6 retrieval report with `--retrieval-report` to verify its ranking and citations. The [evaluation guide](docs/evaluation-api.md), [drift policy](docs/drift.md), [student checklist](docs/student-evaluation.md) and [evaluation Jobs](k8s/evaluation/README.md) describe the full reference workflow and the Phase 7 scheduler boundary.

## Run services without Docker

With a local Postgres instance, install the development requirements below, then open a separate PowerShell terminal for each API process from the project root. The profiles service applies migrations at startup.

| Process | Command |
| --- | --- |
| Verdict Engine | `& .venv/Scripts/python.exe -m uvicorn services.verdict.main:app --port 8000` |
| Critic | `& .venv/Scripts/python.exe -m uvicorn services.critic.main:app --port 8005` |
| Ideation | `& .venv/Scripts/python.exe -m uvicorn services.ideation.main:app --port 8006` |
| AgenticOps | After the orchestrator is ready, set the same `DATABASE_URL` and run `& .venv/Scripts/python.exe -m services.local agentops`. |
| Orchestrator | After profiles is ready, set the same `DATABASE_URL` and `$env:VALIDATION_FIXTURE_MODE = '1'`, then run `& .venv/Scripts/python.exe -m services.local orchestrator`. |
| Gateway | `& .venv/Scripts/python.exe -m uvicorn services.gateway.main:app --port 8002` |
| Profiles | Set `DATABASE_URL` for an existing empty Postgres database and run `& .venv/Scripts/python.exe -m services.local profiles`. |

For frontend development, use Node.js 24.15+ on the Node 24 line or Node.js 26+. Run `npm ci`, then `npm run dev` in `services/ui` while the gateway is running. Use `GATEWAY_URL` to set the reverse proxy target at runtime. The browser sends API requests to the UI's same-origin `/api` path.

## Run the Verdict Engine by itself on Windows

Use Python 3.12 from the project root.

```powershell
python -m venv .venv
& .venv/Scripts/python.exe -m pip install -r requirements-dev.txt
& .venv/Scripts/python.exe -m uvicorn services.verdict.main:app --host 127.0.0.1 --port 8000
```

Open the interactive API at `http://127.0.0.1:8000/docs`. In another PowerShell window at the project root, try both fixtures.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/verdict -ContentType application/json -InFile contracts/fixtures/portfolio.json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/verdict -ContentType application/json -InFile contracts/fixtures/thin-evidence.json
```

The first case returns `GO` with 70.5 and `BORDERLINE`. The second returns `INSUFFICIENT_EVIDENCE` and reports the failed evidence gate.

## Verify and build

```powershell
& .venv/Scripts/python.exe -m ruff check .
& .venv/Scripts/python.exe -m mypy contracts services
& .venv/Scripts/python.exe -m unittest discover -s tests -v
docker build -f services/verdict/Dockerfile -t scd-verdict:local .
docker run --rm -p 127.0.0.1:8000:8000 scd-verdict:local
```

To run the full integration suite, start a disposable Compose project using both `docker-compose.yml` and `tests/compose.postgres.yml` as in the PR workflow. Set `SCD_TEST_GATEWAY_URL` to the loopback gateway and `SCD_TEST_DATABASE_URL` to the test Postgres URL. The extra Compose file publishes Postgres on a random loopback port, which `docker compose port postgres 5432` reports when run with the same project name and files. The suite creates throwaway accounts and temporary schemas.

Run the frontend checks from `services/ui`. The browser tests expect the web app and gateway to be running through Compose.

```powershell
npm ci
npm test
npm run build
npx playwright install chromium
npm run test:browser
```

Set `SCD_BROWSER_EXECUTABLE` to use an installed Chrome instead of Playwright's bundled Chromium.

The service reads [the initial rules](config/verdict-rules.json) at startup. Set `VERDICT_RULES_PATH` to load a different file, including a file mounted from a Kubernetes ConfigMap. Testing a replacement ruleset requires restarting the service.

## Gateway rate limits

The gateway uses Redis for shared 60-second counters. Registration allows 30 requests per client address and login allows 60. Each signed-in account gets 20 requests per window across Validate, Discover, what-if, challenge, and replay. Throttled requests return HTTP 429 with `Retry-After`. Reads and decisions on already-paused runs use their existing routes. If Redis is unavailable, guarded actions return HTTP 503.

Compose starts Redis on its internal network. For native development, run Redis separately and set `REDIS_URL`. Behind a reverse proxy, Uvicorn uses forwarded client addresses only from configured trusted peers. Set `FORWARDED_ALLOW_IPS` to your deployment's proxy addresses or networks. The UI proxy overwrites the forwarded client address with its connection peer. Without a trusted proxy setting, browser requests share the proxy's login and registration quotas.

## Verdict cache

Compose enables the Verdict Engine's Redis cache with a five-minute TTL. An exact repeat for the same student can reuse the calculation while keeping its own run and idea IDs. Cache keys include the idea text and title fingerprint, idea version, saved profile, scores and rubric versions, evidence and gate inputs, engine version, and complete rules. Earlier runs without an idea fingerprint are scoped to their saved idea ID.

Validate shows the cache result in Run activity. AgenticOps displays cache hits and misses. Replay always computes a fresh result using the saved inputs. When Redis is unavailable, the engine evaluates the verdict directly. For native development, set `VERDICT_CACHE_REDIS_URL` to enable the cache.

## Handoff and remaining integration

The [Jenkins setup and verification notes](docs/phase7-progress.md) cover the release and nightly evaluation jobs. The [student evaluation checklist](docs/student-evaluation.md) records the independently authored inputs needed for the full academic run.

- The [Kubernetes walkthrough](k8s/README.md) deploys the recorded workspace, live scouting and the internal knowledge base. See the [M7 overlay](k8s/trends/README.md) for deploying and refreshing niche analytics.
- [Phase 7 Jenkins setup](docs/jenkins-setup.md) and [verification progress](docs/phase7-progress.md) describe the local trusted agent, the successful nightly evaluation, and the remaining delivery and cluster work.
- [Draft scoring contract](docs/verdict-contract.md) defines the evidence, profile, gate facts and score payload Irtaza’s scorers will produce.
- The [Nafay plan](Nafay_Hassan_24i-3095.md) and [Irtaza plan](Irtaza_Abid_24i-3085.md) track the full assignment. Outstanding work includes the full corpus import, live verdict claim review, tuned model serving and comparison, protected GitHub checks, and the remaining evaluation and submission evidence.
