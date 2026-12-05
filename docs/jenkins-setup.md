# Phase 7 Jenkins setup

The existing development controller is `http://127.0.0.1:18080`. The trusted agent has label `idea-lab-evaluation`; its image recipe is `jenkins/agent/Dockerfile`. The agent connects using WebSocket and an agent secret mounted from an ignored local file. A flattened Minikube kubeconfig is mounted read-only. Keep both files private and out of Git. This isolated agent has a Docker socket and cluster credentials and must not run untrusted pull-request code.

The registry is exposed on host loopback at `127.0.0.1:15000` and as `registry:5000` on the isolated project network. Its HTTP configuration is intended only for this local development environment. The existing Minikube profile is `idea-lab-p7`, and the namespace is `idea-validator`.

Jenkins job `phase7-nightly-evaluation` loads `Jenkinsfile.evaluation` from the existing Phase 7 branch. It has a Jenkins-managed nightly schedule; do not also enable the Kubernetes evaluation CronJob for the same evaluation. Build 2 passed the retrieval baseline gate, deterministic verdict and behavior fixtures, controlled drift comparison and a Kubernetes evaluation Job. It archived the JSON and drift reports and Kubernetes logs. The Kubernetes Job used an existing Phase 6 evaluation image, not an image built by Jenkins. Human-reviewed references and live drift are pending.

Jenkins job `phase7-delivery` loads the main `Jenkinsfile`. It is incomplete and has not produced a successful delivery. The pipeline includes a disposable `INJECT_FAILURE` fixture option, sequential image builds, strict critical vulnerability scanning, image pushes and a deployment path that requires the workloads to exist first. The failure demonstration, digest checks, rollout recovery and successful end-to-end run still need to be verified. Do not treat either failed delivery build as a deployment.

Both pipelines initialize `p7-results/<job>/<build>/` before checkout and archive only that build's directory. Rollback is guarded until initialization succeeds and reads only that build's deployment record. Build-local results and `.venv-ci` are excluded from Git and Docker build contexts.

After storage recovery, delivery build 4 exercised the reused-workspace regression and the corrected controlled false-GO gate: the job failed, archived only build 4 files, skipped deployment and ran no rollback command. The trusted agent was also given the Docker Buildx client; the image recipe records that dependency for a future rebuild. The pipeline uses a fresh scanner cache volume because the previous cache produced a SIGBUS. See the progress record for the exact limitations.

See [Phase 7 progress](phase7-progress.md) for actual build results, scanner findings and current limitations.
