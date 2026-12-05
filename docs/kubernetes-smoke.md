# Local Kubernetes verification

On 2026-12-05, the recorded workspace ran on Minikube v1.39.0 with Kubernetes v1.37.0 and Calico. The application images were loaded with the tag `1a88c3804308`, the source commit of the recorded workspace.

| Check | Observed result |
| --- | --- |
| Strict server-side manifest validation | Passed on the cluster with the ingress admission webhook enabled. |
| Workload readiness | All nine Deployments and the Postgres StatefulSet reached `1/1` ready. The database clients completed their Postgres init check and started with zero container restarts after the init check was added. |
| Persistent storage | The `data-postgres-0` claim bound to a 1 GiB volume. |
| Autoscaler | Metrics Server reported all ten pods. One sample showed the gateway at 8% CPU utilization against its 70% target, with one replica and a configured maximum of three. |
| Browser and API | Ingress returned HTTP 200 for `/api/ready`. Eight Playwright tests passed through ingress. All 41 Python tests passed with API integration tests pointed at ingress and repository tests using disposable Postgres. Both UI component tests passed. |
| Network policy | The UI pod reached the gateway. Its direct call to Verdict and its HTTPS request to `example.com` timed out. The Minikube node reached the same external URL as a control. |
| Failed update and rollback | A missing gateway image reached `ImagePullBackOff`. The previous replica stayed ready and ingress returned HTTP 200 in five checks. `kubectl rollout undo` restored the original image and the readiness check still passed. |

A resource sample after deployment showed 12 MiB for UI, 48 MiB for gateway, 51 MiB for orchestrator, 43 MiB for Postgres, and 3 MiB for Redis. Sampled CPU ranged from 1m for UI to 77m for Profiles after its rollout. These are local smoke-test samples. The live scoring and retrieval workloads will need their own resource measurements and the M5 egress check.
