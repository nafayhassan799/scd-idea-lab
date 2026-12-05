param(
    [Parameter(Mandatory)] [string] $Snapshot,
    [Parameter(Mandatory)] [ValidatePattern('^[a-f0-9]{64}$')] [string] $Sha256,
    [Parameter(Mandatory)] [ValidatePattern('^[a-f0-9]{7,40}$')] [string] $ImageTag,
    [string] $Context = 'scd-idea-lab',
    [string] $Namespace = 'idea-validator'
)

$ErrorActionPreference = 'Stop'
$cluster = @('--context', $Context, '-n', $Namespace)
$file = Get-Item -LiteralPath $Snapshot
if ($file.PSIsContainer -or $file.Length -eq 0 -or $file.Length -ge 64MB) {
    throw 'Provide a nonempty snapshot file smaller than 64 MiB'
}
if ((Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne $Sha256) {
    throw 'The local snapshot SHA-256 does not match'
}

$manifest = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'jobs/kb-ingestion.yaml')
$manifest = $manifest.Replace('idea-lab/ingestion:local', "idea-lab/ingestion:$ImageTag")
$job = $manifest | kubectl @cluster create -f - -o 'jsonpath={.metadata.name}'
if ($LASTEXITCODE) { throw 'Could not create the ingestion job' }
Write-Output "Created job $job"

$uploadDeadline = [DateTime]::UtcNow.AddSeconds(90)
do {
    $raw = kubectl @cluster get pods -l "job-name=$job" -o json
    if ($LASTEXITCODE) { throw "Could not check job $job" }
    $pod = ($raw | ConvertFrom-Json).items | Select-Object -First 1
    $uploader = $pod.status.initContainerStatuses | Where-Object name -eq 'snapshot'
    if ($uploader.state.running) { break }
    Start-Sleep -Seconds 2
} while ([DateTime]::UtcNow -lt $uploadDeadline)
if (-not $uploader.state.running) { throw "The snapshot container for $job did not start" }

$podName = $pod.metadata.name
Push-Location -LiteralPath $file.DirectoryName
try {
    kubectl @cluster cp -c snapshot "./$($file.Name)" "${podName}:/snapshots/source.jsonl"
    if ($LASTEXITCODE) { throw "Snapshot upload for $job failed" }
} finally {
    Pop-Location
}
$remoteHash = kubectl @cluster exec $podName -c snapshot -- sha256sum /snapshots/source.jsonl
if ($LASTEXITCODE -or ($remoteHash -split '\s+')[0] -ne $Sha256) {
    throw "The uploaded snapshot for $job failed its SHA-256 check"
}
kubectl @cluster exec $podName -c snapshot -- touch /snapshots/.verified
if ($LASTEXITCODE) { throw "Could not start ingestion for $job" }

$ingestDeadline = [DateTime]::UtcNow.AddSeconds(900)
do {
    $raw = kubectl @cluster get job $job -o json
    if ($LASTEXITCODE) { throw "Could not check job $job" }
    $conditions = ($raw | ConvertFrom-Json).status.conditions
    if ($conditions | Where-Object { $_.type -eq 'Complete' -and $_.status -eq 'True' }) {
        kubectl @cluster logs "job/$job" -c ingestion
        if ($LASTEXITCODE) { throw "Could not retrieve logs for $job" }
        return
    }
    if ($conditions | Where-Object { $_.type -eq 'Failed' -and $_.status -eq 'True' }) {
        kubectl @cluster logs "job/$job" -c ingestion
        throw "Ingestion job $job failed"
    }
    Start-Sleep -Seconds 3
} while ([DateTime]::UtcNow -lt $ingestDeadline)
throw "Ingestion job $job did not complete before the deadline"
