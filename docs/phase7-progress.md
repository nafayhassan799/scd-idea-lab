# Phase 7 verification in progress

The isolated Minikube profile `idea-lab-p7` uses Docker, Kubernetes 1.37.0 and Calico. The namespace `idea-validator` enforces restricted pod security. The existing M13 fixture Job completed once with its report PVC bound. A separate probe with the fixture network policy timed out connecting to 1.1.1.1:443.

The project-local registry is bound to 127.0.0.1:15000. The existing Phase 6 evaluation image was pushed as `localhost:15000/idea-lab/evaluation:0c17bc573f3d` with digest `sha256:cc8e2ee5af674c68675edaf232c249959fa6da34fd1aa9bf5ea8f3a26c8a4c74`. This image was built during Phase 6 and its tag identifies that source commit. It was loaded directly into Minikube for the completed Job.

Jenkins is bound to 127.0.0.1:18080 and uses its own Docker volume. The initial Jenkins 2.504.3 image could not install current Pipeline dependencies, so the controller was replaced with Jenkins 2.580.3 LTS and Java 21 while retaining the volume. Setup and pipeline execution remain in progress.

The current controller has active Pipeline and Git plugins. Job `phase7-source-smoke` build 1 successfully cloned the public repository and checked out `a48b04481892e5d3b90726d9dcf293a0e51e9592`. This was a source checkout smoke and did not build, scan, push or deploy an image.

The original snapshot SHA-256 is `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`. Existing Phase 2 containers, source snapshot and trained weights were retained. A full corpus import, complete delivery pipeline, actual scans, rollback, nightly Jenkins run and evidence collection improvement are still pending.
