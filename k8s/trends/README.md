# M7 on Kubernetes

Apply this overlay with the [shared deployment](../README.md). It uses the internal KB and pgvector index in `idea-validator`. M7 uses one replica and a PVC for its analysis snapshot.

## Deploy

Create the three credentials before applying the shared manifests. KB and Trends share the analytics token. The scheduled job receives the refresh token.

```powershell
$cluster = 'scd-idea-lab'
$namespace = 'idea-validator'
foreach ($name in 'kb-analytics-credentials', 'trends-api-credentials', 'trends-refresh-credentials') {
    $token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    @{
        apiVersion = 'v1'
        kind = 'Secret'
        metadata = @{ name = $name; namespace = $namespace }
        stringData = @{ token = $token }
    } | ConvertTo-Json -Compress | kubectl --context $cluster create -f -
    $created = $LASTEXITCODE -eq 0
    Remove-Variable token
    if (-not $created) { throw "Could not create $name" }
}
```

Apply the shared deployment with the current KB image. If KB was running when its analytics credential was created, restart the KB deployment so it reads that credential.

```powershell
$tag = git rev-parse --short=12 HEAD
$image = "idea-lab/trends:$tag"
docker build -f services/trends/Dockerfile -t $image .
if ($LASTEXITCODE) { throw 'Trends image build failed' }
minikube -p $cluster image load $image
if ($LASTEXITCODE) { throw 'Trends image load failed' }
$rendered = kubectl kustomize k8s/trends
if ($LASTEXITCODE) { throw 'Trends manifest rendering failed' }
$rendered -replace 'idea-lab/trends:local', $image |
    kubectl --context $cluster apply --dry-run=server --validate=strict -f -
if ($LASTEXITCODE) { throw 'Trends manifest validation failed' }
$rendered -replace 'idea-lab/trends:local', $image |
    kubectl --context $cluster apply -f -
```

## Refresh after importing a snapshot

The refresh Service reaches the pod before readiness. The normal Trends Service waits for a current analysis. Both routes are internal. The network policies allow the refresh job to reach M7 and M7 to reach M6.

```powershell
$job = 'trends-refresh-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
kubectl --context $cluster -n $namespace create job --from=cronjob/trends-refresh $job
kubectl --context $cluster -n $namespace wait --for=condition=complete "job/$job" --timeout=140s
kubectl --context $cluster -n $namespace logs "job/$job"
kubectl --context $cluster -n $namespace rollout status deployment/trends --timeout=90s
```

Refresh after imports that affect the index or source coverage. The job logs report the index, niche counts and classifications. See the [M7 API](../../docs/trends-api.md) for reads and the [student worksheet](../../docs/trends-review.md) for citation and niche review. The student workflow continues to use recorded Discover.
