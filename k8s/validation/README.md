# Live Validate on Kubernetes

This overlay adds the internal M9 scoring service and enables live validation in the orchestrator. Use the [shared cluster deployment](../README.md) and the current KB image, which supplies the revision and citation endpoints. Import a knowledge snapshot before running the browser verification.

## Deploy

Create a distinct scorer credential once. The orchestrator and M9 share it. M9 uses the existing KB credential. The orchestrator uses the Tool Layer budget and fetch credentials already provisioned for scouting.

```powershell
$cluster = 'scd-idea-lab'
$namespace = 'idea-validator'
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
@{
    apiVersion = 'v1'
    kind = 'Secret'
    metadata = @{ name = 'validation-api-credentials'; namespace = $namespace }
    stringData = @{ token = $token }
} | ConvertTo-Json -Compress | kubectl --context $cluster create -f -
$created = $LASTEXITCODE -eq 0
Remove-Variable token
if (-not $created) { throw 'Could not create the scorer credential' }
```

Build and load the validation image. Apply this overlay before rolling out the current shared manifests so the orchestrator reads the live scoring configuration.

```powershell
$tag = git rev-parse --short=12 HEAD
$image = "idea-lab/validation:$tag"
docker build -f services/validation_scorers/Dockerfile -t $image .
if ($LASTEXITCODE) { throw 'Validation image build failed' }
minikube -p $cluster image load $image
if ($LASTEXITCODE) { throw 'Validation image load failed' }
$rendered = kubectl kustomize k8s/validation
if ($LASTEXITCODE) { throw 'Validation manifest rendering failed' }
$rendered -replace 'idea-lab/validation:local', $image |
    kubectl --context $cluster apply --dry-run=server --validate=strict -f -
if ($LASTEXITCODE) { throw 'Validation manifest validation failed' }
$rendered -replace 'idea-lab/validation:local', $image |
    kubectl --context $cluster apply -f -
```

After applying the shared deployment, wait for M9 and the orchestrator. If the orchestrator was already deployed with the current manifests before the overlay, restart it so it reads the ConfigMap. The browser continues to offer the recorded scenarios.

```powershell
kubectl --context $cluster -n $namespace rollout status deploy/validation --timeout=120s
kubectl --context $cluster -n $namespace rollout status deploy/orchestrator --timeout=120s
```

## Verify the browser flow

With ingress forwarded to 8088 and expense-tracking evidence indexed, run the live scenario along with the recorded regressions.

```powershell
$env:SCD_UI_URL = 'http://127.0.0.1:8088'
$env:SCD_LIVE_VALIDATION_TEST = '1'
npm --prefix services/ui run test:browser
```

Validate pauses before an optional public npm request and can continue with indexed evidence if declined. A narrow M5 budget binds the approved fetch to its run. M9 retrieves and resolves stored citations, and M11 applies the standard gates and thresholds. Saving the exact verdict inputs supports replay. Live claim review, live what-if rescoring and live Discover are separate integrations.
