# Reproducibility and evidence commands

Run from the repository root in an environment with the pinned dependencies from `requirements-dev.txt`. Commands which require Docker or Kubernetes are for a later scheduled verification; the project services were intentionally stopped. Never put secrets or personal source text in command output. Use a disposable database for tests.

## Source checks

```powershell
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m mypy contracts services jobs
python -m unittest discover -s tests -v
Push-Location services/ui
npm ci
npm test
Pop-Location
```

Without the documented test service environment variables, database-dependent cases are skipped. GitHub PR checks create isolated PostgreSQL and Redis instances and exercise the database cases. A skip is not a pass of the missing integration.

## Direct M5 tools image and scan

The fixed Dockerfile pins the requirements in `services/verdict/requirements.txt`, including `pydantic-core==2.50.5`, and defaults the overridable `PYTHON_PACKAGE_INDEX` build argument to public PyPI. For a suitable trusted mirror, supply its URL using that build argument without embedding credentials in the Dockerfile or build logs.

```powershell
docker build --build-arg PYTHON_PACKAGE_INDEX=https://pypi.org/simple -f services/tools/Dockerfile -t idea-lab-tools:local-check .
trivy image --scanners vuln --severity HIGH,CRITICAL --format json --output tools-scan.json idea-lab-tools:local-check
```

A completed GitHub PR #26 hosted run built and scanned the Debian-based tools image for head `90ec675`: the archived tools scan contained 0 CRITICAL and 54 HIGH findings. A later Ubuntu tools image at PR head `6f7dbe60b8beddf2cf5925efd1a6a1dcadc63dfb` reported 0 HIGH and 0 CRITICAL. These are different images and scans, not proof that individual CVEs were patched; see [the detailed review](tools-vulnerability-review.md). Neither result proves the current deployment or other images are free of vulnerabilities. Both are direct GitHub-hosted builds, not Jenkins delivery.

## Evaluation worksheets

See `evaluation/README.md` and the separately assigned forms. Once both students independently complete the retrieval JSON forms and pinned index revision, validate them using:

```powershell
python -m jobs.evaluation validate-retrieval docs/submission/evaluation/irtaza/retrieval.json docs/submission/evaluation/nafay/retrieval.json
```

Do not claim a completed academic evaluation without the required verified student reviews. The hosted comparison was authorized on the Free plan with a $0 cap and run using the in-process M5 provider; the standard application configuration still requires positive price ceilings. See `docs/model-evaluation.md` for accounting and prompt differences, and use `docs/student-evaluation.md` and `docs/model-dataset.md` for scoring and verdict import contracts.

## Selected model checksum

In the original primary worktree containing the existing local artifact:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .idea-lab-data/m10/adapter-numeric-v2/step-75/adapter_model.safetensors
```

Expected: `63f44df27a93e5dcb1f4bae21ebf1f9f2a67fb361fbeced83db65ecd7dcf5c21`. Compare merged shards separately to `data/m10/runs/p2000-numeric-v2/merged-manifest.json`. Preserve weights and licenses; remote publication and recipient access remain pending.

Jenkins build 8, controlled failure 9, nightly build 3, the network policy probes, rollout rollback, M10 native bridge and discussion measurements are recorded in `docs/phase7-progress.md`, `docs/m10-native-resource-evidence.md` and `docs/discussion-evidence/README.md`. These are historic observations at their recorded commits; do not claim a new full delivery for the latest integration branch.
