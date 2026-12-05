# Run Idea Lab on Kubernetes

This deployment runs the recorded student workspace and standalone live scouting in the `idea-validator` namespace. It uses one ingress for the UI and its same-origin API proxy. Postgres stores accounts, profiles, runs and traces on a PVC. Redis holds rate-limit counters and cached verdicts in memory, so both reset when Redis restarts. The Tool Layer uses a separate PVC for its SQLite budget ledger and cache.

## Start the local cluster

Run these commands from the repository root in PowerShell 7 with Docker Desktop running. Calico enforces the network policies. The ingress manifest and UI ingress policy use the Minikube ingress addon's class and controller labels. The metrics-server addon feeds the gateway autoscaler.

```powershell
$cluster = 'scd-idea-lab'
minikube start -p $cluster --driver=docker --cni=calico --cpus=4 --memory=5000 --keep-context
minikube -p $cluster addons enable ingress
minikube -p $cluster addons enable metrics-server
kubectl --context $cluster -n ingress-nginx rollout status deploy/ingress-nginx-controller --timeout=180s
```

## Build and deploy

Build from a clean checkout so the image tags identify the source commit. Other clusters can use the same manifests with an overlay that maps the `idea-lab/*` image names to the registry and commit tags.

```powershell
$tag = git rev-parse --short=12 HEAD
$services = @('ui', 'gateway', 'profiles', 'orchestrator', 'verdict', 'critic', 'ideation', 'agentops', 'scouts', 'tools')
foreach ($service in $services) {
    $image = "idea-lab/${service}:$tag"
    docker build -f "services/$service/Dockerfile" -t $image .
    if ($LASTEXITCODE) { throw "Build failed for $service" }
    minikube -p $cluster image load $image
    if ($LASTEXITCODE) { throw "Image load failed for $service" }
}
kubectl --context $cluster apply -f k8s/namespace.yaml
```

On the first deploy, generate the database password directly into a Kubernetes Secret. Keep the Secret for subsequent deploys while using the same PVC.

```powershell
$password = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
@{
    apiVersion = 'v1'
    kind = 'Secret'
    metadata = @{ name = 'database-credentials'; namespace = 'idea-validator' }
    stringData = @{ password = $password }
} | ConvertTo-Json -Compress | kubectl --context $cluster create -f -
Remove-Variable password
```

Provision the scouting credentials once. The fetch token is shared by M4 and M5, the budget token is mounted only in M5, and the Scouts API token is mounted only in M4. If authenticated GitHub search is needed, provide `tools-provider-credentials` with a `github-token` key using your usual Secret provisioning method.

```powershell
foreach ($name in 'tools-fetch-credentials', 'tools-budget-credentials', 'scouts-api-credentials') {
    $token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    @{
        apiVersion = 'v1'
        kind = 'Secret'
        metadata = @{ name = $name; namespace = 'idea-validator' }
        stringData = @{ token = $token }
    } | ConvertTo-Json -Compress | kubectl --context $cluster create -f -
    $created = $LASTEXITCODE -eq 0
    Remove-Variable token
    if (-not $created) { throw "Could not create $name" }
}
```

```powershell
$rendered = kubectl kustomize k8s
if ($LASTEXITCODE) { throw 'Manifest rendering failed' }
$manifests = $rendered -replace '(idea-lab/[a-z]+):local', ('$1:' + $tag)
$manifests | kubectl --context $cluster apply --dry-run=server --validate=strict -f -
if ($LASTEXITCODE) { throw 'Manifest validation failed' }
$manifests | kubectl --context $cluster apply -f -
kubectl --context $cluster -n idea-validator rollout status statefulset/postgres --timeout=180s
kubectl --context $cluster -n idea-validator rollout status statefulset/tools --timeout=180s
kubectl --context $cluster -n idea-validator wait --for=condition=available deployment --all --timeout=240s
```

Verdict rules come from `config/verdict-rules.json`. Rerender and apply after editing it. Kustomize generates a new ConfigMap name and the Verdict deployment rolls to it.

## Verify the deployment

On Windows, forward a local port to the ingress controller. Keep the command running in its own terminal.

```powershell
kubectl --context scd-idea-lab -n ingress-nginx port-forward svc/ingress-nginx-controller 8088:80
```

Open `http://127.0.0.1:8088`, register, save a profile, and run the Validate example. Repeat the example to see the cached result in Run activity. With the existing Playwright dependencies installed, run the browser suite against this same ingress.

```powershell
Invoke-RestMethod http://127.0.0.1:8088/api/ready
kubectl --context scd-idea-lab -n idea-validator get pods,pvc,ingress,hpa
kubectl --context scd-idea-lab -n idea-validator top pods
$env:SCD_UI_URL = 'http://127.0.0.1:8088'
npm --prefix services/ui run test:browser
```

Verify the allowed and denied routes from the UI pod. The gateway request should succeed. The direct Verdict request and the external request should fail to connect.

```powershell
$context = 'scd-idea-lab'
$namespace = 'idea-validator'
kubectl --context $context -n $namespace exec deploy/ui -- wget -qO- -T 5 http://gateway:8000/ready
kubectl --context $context -n $namespace exec deploy/ui -- wget -qO- -T 3 http://verdict:8000/ready
kubectl --context $context -n $namespace exec deploy/ui -- wget -qO- -T 3 https://example.com
```

To verify rollback on this local cluster, temporarily point the gateway at a missing image tag. The rollout should stall and ingress readiness should stay available. Restore the previous image with `rollout undo`.

```powershell
kubectl --context $context -n $namespace set image deployment/gateway app=idea-lab/gateway:rollback-demo-missing
kubectl --context $context -n $namespace rollout status deployment/gateway --timeout=30s
Invoke-RestMethod http://127.0.0.1:8088/api/ready
kubectl --context $context -n $namespace rollout undo deployment/gateway
kubectl --context $context -n $namespace rollout status deployment/gateway --timeout=120s
```

### Verify live scouting

Run the smoke test with cluster operator access. It enrolls a fresh job from inside M5, checks that M5 can open an external HTTPS connection while M4 is blocked, and runs the M4 CLI to collect two records from each of the three live sources.

```powershell
./k8s/smoke-scouting.ps1 -Context scd-idea-lab
kubectl --context scd-idea-lab -n idea-validator get pods,pvc,networkpolicy
```

M4 can connect to the internal `tools` service on port 8000. On the documented IPv4 cluster, M5 alone can make external TCP 443 connections, and its HTTP client restricts fetches to the supported providers. Keep M5 at one replica while it owns the SQLite ledger. M4 and M5 stay behind the namespace network policies. Student runs still use recorded evidence while orchestrator approval wiring is pending. The scheduled scout job, vector storage, scorer and model services, and ingestion and evaluation jobs remain integration work.

The local ingress uses HTTP, and browser authentication requests share the gateway's proxy-address quota.

See the [local verification record](../docs/kubernetes-smoke.md) for the first deployment results.
