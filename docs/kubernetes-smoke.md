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

## Live scouting integration

On 2026-12-05, the Scouts Deployment and Tool Layer StatefulSet both reached `1/1` ready on the same Calico cluster. The M5 `data-tools-0` claim bound to a 1 GiB volume. The new images used the combined application source tag `cdfdab63789f`.

- `./k8s/smoke-scouting.ps1` opened a connection to `api.github.com:443` from M5 and confirmed that the same route was blocked from M4. M4 fetched two fresh records each from Hacker News, GitHub and npm through the internal M5 service.
- The recorded job used six upstream pages and five fetch steps. Replacing the M5 pod preserved both counters on its PVC, and both workloads returned to readiness.
- The recorded student API continued to return HTTP 200 at `/api/ready` through ingress.

One `kubectl top pods` sample near pod startup showed 42 MiB for Scouts and 41 MiB for the Tool Layer. This smoke run used a single Tool Layer replica with no hosted model calls.

## Knowledge base integration

On 2026-12-05, the KB and its dedicated Redis and pgvector workloads reached `1/1` ready. The pgvector claim bound to a 2 GiB volume. The updated Scouts, Tool Layer, KB and ingestion images used tag `9b9bfe6bf148`.

- A bounded scout job returned six fresh public source records across Hacker News, GitHub and npm. The hash-verified Kubernetes import accepted three cards and indexed four chunks. The eligibility filters rejected the other three. This was a new smoke-test snapshot.
- Search for `task scheduling` returned evidence `ev_628d319c713ed1078999c3b323378931`. The lookup route returned the same evidence, including its quote and npm URL. The repeated search hit the cache.
- Replaying the same snapshot added zero cards, kept three cards and four chunks, and preserved the index revision.
- With KB Redis scaled to zero, `/ready` and `/search` both returned HTTP 200 and search returned the citation from pgvector. The KB reported a cache error, and Redis was restored to readiness. The student UI pod's direct connection to the KB timed out under the network policy.
- Eleven knowledge tests and the synthetic 20-query retrieval gate passed against disposable pgvector and Redis. The full corpus snapshot (`p2-corpus-v1.jsonl`) still needs to be imported to the shared environment.

One local resource sample showed the KB at 99 MiB and pgvector at 34 MiB during smoke testing.

## M7 niche analytics

On 2026-12-05, the Kubernetes refresh job reached the internal Trends Service before readiness. The refresh used the authenticated M6 export and made the normal Trends Service ready. The `trends-state` PVC bound to a 256 MiB volume. Trends, KB and ingestion used image tag `62d9cdb715a4`.

- For this smoke test, ten new public records from GitHub and npm yielded six accepted cards. With the previous sample, M7 analyzed nine cards and put six into Budgeting and expense tracking.
- The niche returned insufficient evidence for a trend and for gaps. All five representative citations matched the M6 evidence endpoint, including quote, source URL and provenance.
- The Trends pod's external TCP connection was blocked. After replacing the pod, M7 loaded the same analysis ID from its PVC and became ready.
- Twelve M7 tests, fourteen knowledge tests and the fixture retrieval gate passed. The new regressions cover source-outage invalidation without a card reindex.

This run used the local smoke corpus. The complete Phase 2 snapshot still needs to be imported before reviewing real-corpus results on this cluster.

## Live Validate

On 2026-12-05, M9 ran behind the internal network policies. A student browser run submitted an expense-tracking idea and paused for public search approval. M5 recorded one upstream page and one fetch step, within the approved two-page, one-step cap.

- M11 returned `INSUFFICIENT_EVIDENCE` on the small indexed sample. All six citations in the saved verdict payload exactly matched M6, including the quote and source URL.
- An API run declined the search, made no M5 fetch, returned six scoring slots, and replayed to the same verdict.
- All nine browser tests, fourteen M9 tests and both UI component tests passed locally. The Kubernetes validation overlay passed a strict server-side dry run.

The browser used M9's deterministic rubric backend and the local smoke corpus. Live verdict claim review and tuned model inference are follow-up integrations.

## Live Discover

The shared test cluster rolled out Orchestrator `f341b69e12c6`, Critic and Gateway `9b3e53a69633`, and UI `551d55aca5c6`. The new policy permits Orchestrator to query M7 over its internal read port. Both a Budgeting request and a general request completed against the same pinned analysis of the nine-card sample corpus, with insufficient gap evidence in both cases. Controlled tests exercise a cited survivor, a supported duplicate rejection, a changed revision, and the persisted scoring request used by the live Validate worker. All 137 backend tests and ten browser tests passed after rollout.
