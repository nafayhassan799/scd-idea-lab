# M13 evaluation Jobs

Apply the shared `idea-validator` namespace and DNS policy before configuring live evaluation. Build the evaluation image with the Git SHA tag and replace `idea-lab/evaluation:local` with that verified registry image. Its default entry point runs the typed evaluation CLI as UID 10001. The fixture Job is isolated from all networks and uses only committed synthetic data. The live policy allows the M6 and M7 Service ports, in addition to shared DNS.

```powershell
docker build -f jobs/evaluation/Dockerfile -t idea-lab/evaluation:local .
kubectl apply --dry-run=server --validate=strict -k k8s/evaluation
kubectl apply --dry-run=server --validate=strict -f k8s/evaluation/nightly.yaml -f k8s/evaluation/post-ingestion.yaml
```

The workloads export JSON, Markdown where applicable, and correlation traces below `/reports/<pod UID>` on the `evaluation-reports` claim. The live workloads expect an operator-provisioned `evaluation-inputs` claim mounted read-only. Put the independent references and a reviewed scorer export there. Full evaluation consumes the measured scorer report rather than loading model weights in the Job. Run GPU evaluation separately with the selected model mount read-only and deliver only its report. Logs retain report scope and status for Jenkins.

The nightly CronJob is suspended by default. Once the references and secrets exist, Jenkins can create a Job from it, wait for completion and retrieve the run directory. Leave its native schedule suspended when Jenkins owns the nightly schedule. After each successful ingestion, render the post-ingestion Job with a unique name, optionally pass the ingestion parent step with `--parent-step`, and mount the last approved live baseline as `drift-baseline.json`. The post-ingestion workload uses only the KB analytics token and M7 read token.

CI server-validates these resources in a disposable Kubernetes namespace. The designated cluster rollout, Jenkins credential bindings and report export wiring are Phase 7 work.
