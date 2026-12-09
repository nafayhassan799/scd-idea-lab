# M13 evaluation Jobs

Apply the shared `idea-validator` namespace and DNS policy before configuring live evaluation. Build the evaluation image with the Git SHA tag and replace `idea-lab/evaluation:local` with that verified registry image. Its default entry point runs the typed evaluation CLI as UID 10001. The fixture Job is isolated from all networks and uses only committed synthetic data. The live policy allows the M6 and M7 Service ports, in addition to shared DNS.

```powershell
docker build -f jobs/evaluation/Dockerfile -t idea-lab/evaluation:local .
kubectl apply --dry-run=server --validate=strict -k k8s/evaluation
kubectl apply --dry-run=server --validate=strict -f k8s/evaluation/nightly.yaml -f k8s/evaluation/post-ingestion.yaml
```

The workloads export JSON, Markdown where applicable, and correlation traces below `/reports/<pod UID>` on the `evaluation-reports` claim. The live workloads expect an operator-provisioned `evaluation-inputs` claim mounted read-only. Place the reconciled verdict references and both retrieval judgments at the mount root. Put the corpus-v2 `test.jsonl`, `manifest.json`, `held-out-hand-check-ledger.json`, `comparison.json`, and `tuned-v2.jsonl` in the `corpus-v2/` subdirectory. Use retrieval judgments bound to the deployed M6 index revision.

The corpus-v2 reader checks test and prediction checksums, case order, all 60 student-reported review assignments, citations and tuned metrics. Historical comparator results remain in the benchmark handoff. The hosted gate remains pending on this path. For the older pinned scoring dataset, the `full` CLI still accepts `--scoring-report` with `--scoring-reviews` and the optional hosted ledger evidence. Run GPU scoring separately with the selected model mount read-only.

The nightly CronJob is suspended by default. Configure the Jenkins evaluation job with `SCD_EVAL_KUBE_CONTEXT` for its isolated cluster and `SCD_EVAL_IMAGE` for the digest-pinned evaluator built from the reviewed revision. Its academic stage renders a Job from the CronJob template, waits for completion, and archives the report and trace. Leave the native schedule suspended when Jenkins owns the nightly schedule. After each successful ingestion, render the post-ingestion Job with a unique name, optionally pass the ingestion parent step with `--parent-step`, and mount the last approved live baseline as `drift-baseline.json`. The post-ingestion workload uses only the KB analytics token and M7 read token.

CI server-validates these resources in a disposable Kubernetes namespace. The designated cluster rollout, Jenkins credential bindings and report export wiring are Phase 7 work.
