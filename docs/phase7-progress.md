# Phase 7 verification in progress

The isolated Minikube profile `idea-lab-p7` uses Docker, Kubernetes 1.37.0 and Calico. The namespace `idea-validator` enforces restricted pod security. The existing M13 fixture Job completed once with its report PVC bound. A separate probe with the fixture network policy timed out connecting to 1.1.1.1:443.

The project-local registry is bound to 127.0.0.1:15000. The existing Phase 6 evaluation image was pushed as `localhost:15000/idea-lab/evaluation:0c17bc573f3d` with digest `sha256:cc8e2ee5af674c68675edaf232c249959fa6da34fd1aa9bf5ea8f3a26c8a4c74`. This image was built during Phase 6 and its tag identifies that source commit. It was loaded directly into Minikube for the completed Job.

Jenkins is bound to 127.0.0.1:18080 and uses its own Docker volume. The initial Jenkins 2.504.3 image could not install current Pipeline dependencies, so the controller was replaced with Jenkins 2.580.3 LTS and Java 21 while retaining the volume. Setup and pipeline execution remain in progress.

The current controller has active Pipeline and Git plugins. Job `phase7-source-smoke` build 1 successfully cloned the public repository and checked out `a48b04481892e5d3b90726d9dcf293a0e51e9592`. This was a source checkout smoke and did not build, scan, push or deploy an image.

The original snapshot SHA-256 is `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`. Existing Phase 2 containers, source snapshot and trained weights were retained. A full corpus import, complete delivery pipeline, actual scans, rollback, nightly Jenkins run and evidence collection improvement are still pending.

On continuation, the registry was attached to the isolated Minikube network as `registry:5000`, and containerd was configured to allow HTTP to that project-local endpoint. Kubernetes pulled the Phase 6 evaluation image from that endpoint. The `evaluation-registry-smoke` Job completed and its reported image ID was `registry:5000/idea-lab/evaluation@sha256:cc8e2ee5af674c68675edaf232c249959fa6da34fd1aa9bf5ea8f3a26c8a4c74`. This verifies registry-to-cluster delivery for that image. Jenkins did not initiate this Job.

Nafay opened draft PR #22 at `af7e00ab5b0a5c6c8442b2a0c024a827603941e6`, with 20 successful checks. The [Codex-assisted COMMENT review](https://github.com/nafayhassan799/scd-idea-lab/pull/22#pullrequestreview-6203209715) covers the M3 deadline for M10, the cross-branch coverage revision contract and the fact that the optional npm search is not ingested into M9 evidence.

The project-specific inbound agent `idea-lab-evaluation` connected to the existing controller over WebSocket. Its running container has verified Python, Git, Docker CLI and kubectl access to the isolated cluster. Agent bootstrap and kubeconfig files are ignored project-local files mounted read-only, not source-controlled. The development agent runs as root with the Docker socket and the current Minikube credentials: it is trusted infrastructure and must not execute untrusted pull requests. The project registry uses HTTP on its isolated Docker network, with its host port bound to loopback; it is not a production-secure registry. These are setup results, not a successful delivery pipeline. The agent image recipe installs the Docker CLI explicitly and verifies kubectl's published SHA-256.
