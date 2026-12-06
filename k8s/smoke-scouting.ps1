param(
    [string] $Context = 'scd-idea-lab',
    [string] $Namespace = 'idea-validator'
)

$ErrorActionPreference = 'Stop'
$cluster = @('--context', $Context, '-n', $Namespace)
$job = 'smoke-' + [guid]::NewGuid().ToString('N')

$enrollJob = @'
import json
import os
import socket
import sys
from urllib.request import Request, urlopen

with socket.create_connection(("api.github.com", 443), timeout=5):
    print("Tool Layer can reach api.github.com:443")

payload = {"scope": {"kind": "job", "id": sys.argv[1]}, "pages": 8, "steps": 16}
request = Request(
    "http://127.0.0.1:8000/budgets",
    method="PUT",
    data=json.dumps(payload).encode(),
    headers={
        "Authorization": "Bearer " + os.environ["TOOLS_BUDGET_TOKEN"],
        "Content-Type": "application/json",
    },
)
with urlopen(request, timeout=5) as reply:
    enrolled = json.load(reply)
if enrolled["scope"] != payload["scope"]:
    raise SystemExit("Tool Layer returned the wrong job scope")
print("Enrolled", sys.argv[1])
'@
$enrollJob | kubectl @cluster exec -i statefulset/tools -- python - $job
if ($LASTEXITCODE) { throw 'Tool Layer egress or job enrollment failed' }

$checkScoutEgress = @'
import socket

target = socket.getaddrinfo("api.github.com", 443, socket.AF_INET, socket.SOCK_STREAM)[0][4]
try:
    with socket.create_connection(target, timeout=3):
        raise SystemExit("Scouts unexpectedly reached the internet directly")
except OSError:
    print("Scouts direct egress to api.github.com:443 was blocked")
'@
$checkScoutEgress | kubectl @cluster exec -i deployment/scouts -- python -
if ($LASTEXITCODE) { throw 'Scouts egress check failed' }

$json = kubectl @cluster exec deployment/scouts -- python -m services.scouts.cli --job-id $job --query 'task scheduling' --limit 2
if ($LASTEXITCODE) { throw 'Scouting job failed' }
$result = $json | ConvertFrom-Json
if ($result.scope.kind -ne 'job' -or $result.scope.id -ne $job -or $result.sources.Count -ne 3) {
    throw 'Scouting returned the wrong scope or source list'
}
foreach ($source in $result.sources) {
    Write-Output "$($source.source): $($source.status), $($source.records.Count) records"
    if ($source.status -ne 'fresh' -or $source.records.Count -ne 2 -or $source.errors.Count -ne 0) {
        throw "Incomplete smoke result for $($source.source)"
    }
}
