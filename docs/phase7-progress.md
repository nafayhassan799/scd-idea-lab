# Phase 7 verification in progress

The isolated Minikube profile `idea-lab-p7` uses Docker, Kubernetes 1.37.0 and Calico. The namespace `idea-validator` enforces restricted pod security. The existing M13 fixture Job completed once with its report PVC bound. A separate probe with the fixture network policy timed out connecting to 1.1.1.1:443.

The project-local registry is bound to 127.0.0.1:15000. The existing Phase 6 evaluation image was pushed as `localhost:15000/idea-lab/evaluation:0c17bc573f3d` with digest `sha256:cc8e2ee5af674c68675edaf232c249959fa6da34fd1aa9bf5ea8f3a26c8a4c74`. This image was built during Phase 6 and its tag identifies that source commit. It was loaded directly into Minikube for the completed Job.

Jenkins is bound to 127.0.0.1:18080 and uses its own Docker volume. The initial Jenkins 2.504.3 image could not install current Pipeline dependencies, so the controller was replaced with Jenkins 2.580.3 LTS and Java 21 while retaining the volume. Setup and pipeline execution remain in progress.

The current controller has active Pipeline and Git plugins. Job `phase7-source-smoke` build 1 successfully cloned the public repository and checked out `a48b04481892e5d3b90726d9dcf293a0e51e9592`. This was a source checkout smoke and did not build, scan, push or deploy an image.

The original snapshot SHA-256 is `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`. Irtaza retained the source snapshot and model weights outside Git. The shared `scd-idea-lab` cluster still needs that snapshot imported and the M7 analysis refreshed.

## Jenkins jobs

Use trusted, cross-reviewed repository revisions for both Pipeline-from-SCM jobs. The release agent needs Docker, Trivy, kubectl, curl, and Python with `requirements-dev.txt` installed. Set `SCD_REGISTRY` to the test registry host and port, `SCD_TEST_KUBE_CONTEXT` to the test cluster context, and `SCD_TEST_BASE_URL` to the test ingress URL. Provision the test workloads from [the Kubernetes setup](../k8s/README.md) first and configure the cluster to pull from the registry. Add Jenkins credentials `idea-lab-test-registry` (username and password) and `idea-lab-test-kubeconfig` (secret file scoped to the test cluster).

| Jenkins agent label | Pipeline script | Execution |
| --- | --- | --- |
| `idea-lab-delivery` | `Jenkinsfile` | Polls the configured integration branch and can run manually. Runs code checks, builds commit-tagged images, archives Trivy reports, and pushes only when the vulnerability gate passes. Updates and waits for the existing test workloads, checks ingress readiness, and restores their prior image references if deployment or smoke fails. Enable `DEPLOY_MODEL` only on a cluster with the configured model workload and weights. |
| `idea-lab-evaluation` | `Jenkinsfile.evaluation` | Nightly fixture and retrieval gate. Install the same Python requirements and the pinned MiniLM files, then configure `KB_EVAL_DATABASE_URL` for its dedicated fixture database. |

Jenkins archives each build's revision and outputs together under its own build tag. Capture one passing release and one failed gate that stops before push and deployment. The live evaluation requires the student input files in the [M13 checklist](student-evaluation.md) before its Kubernetes schedule can be enabled. A smoke checkout and a completed Kubernetes fixture Job are separate from a full Jenkins release.

GitHub PR image builds also publish Trivy report artifacts for inspection. Their scan steps fail if the scan itself fails. The Jenkins release scan blocks registry push when it finds high or critical vulnerabilities.

## Shared integration verification

On December 5, 2026, the shared Minikube cluster rolled out Orchestrator and Validation from `fe518520af1a` and the UI API returned ready. All nine Playwright tests passed, including live citation-backed Validate with optional npm approval. The backend suite passed all 132 cases across the main run and a separate live decline and replay test. Ruff, mypy, the UI build and strict Kubernetes validation passed.

The evaluation fixture Job completed in `idea-validator`. The synthetic 20-query retrieval gate passed in all three modes, with nDCG@5 of 0.90 for keyword, 0.99 for vector and 0.96 for hybrid, and citation integrity of 1.00 in each mode. A disposable verdict label change failed the expected rule gate and produced a failure report. The Jenkins deploy shell also restored the prior image in an isolated test with a simulated smoke failure. The full Jenkins release still needs a passing image gate and registry credentials.

The evaluation image scan found 9 critical and 127 high findings on the previous Python base. The refreshed Debian 12.15 and Python 3.12.16 base reduced those counts to 2 critical and 84 high. Trivy listed fixed versions for six of the remaining findings. The release gate returned exit code 1, so the image remains blocked from release through Jenkins.

## Jenkins evaluation and GitHub review evidence

On December 5, 2026, the checked-in nightly evaluation pipeline ran on a loopback Jenkins controller with a dedicated pgvector fixture database. Build 1 passed on `39b6c327863a`. The isolated failure build at `868f0bc38dc7` passed retrieval and failed the intended verdict gate. Each build archived its own source revision and reports. These were test invocations of the scheduled pipeline. The live academic gate and the full build-to-registry release still need their inputs and evidence.

The [integration PR](https://github.com/nafayhassan799/scd-idea-lab/pull/23) is ready for student review. The [conflict exercise](https://github.com/nafayhassan799/scd-idea-lab/pull/24) moved from a verified content conflict to a mergeable revision. The [isolated CI failure](https://github.com/nafayhassan799/scd-idea-lab/pull/25) deliberately changed one verdict assertion and the required backend check failed.
