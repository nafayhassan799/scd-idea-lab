# Shared integration reconciliation plan

This is a review artifact, not a completed merge. PR #23 was reviewed at `0a87d090e9c9f62f7742e50d40a794506235d09c`; the Phase 7 integration branch contained the source changes through `03eda52` when compared. A read-only three-way merge simulation found conflicts in the Jenkinsfiles, evaluation, image definitions, M3 live/repository code, M9 worker logic, tests and documentation. No PR was merged and neither branch was overwritten.

- Retain PR #23's live Discover, claim audit, what-if revisions and owner-scoped AgenticOps publication, including its Postgres migrations and tests. These features are not present on the earlier Phase 7 integration branch.
- Combine PR #23's worker-reuse behavior with Phase 7's bounded partial-result handling: preserve completed scoring dimensions when a later dimension times out, and only reuse results when their basis and revision remain valid. Run both timeout and what-if reuse tests.
- Preserve the previously published M6 `/revision` response for strict existing clients. Carry the coverage revision through the analytics-specific contract, with compatibility tests for both old clients and the newer workflows.
- Combine PR #23's evaluation and observation-publication work with the Phase 7 review-cohort and M5 ledger/trace attribution checks. A hosted aggregate is insufficient by itself; no paid or hosted run is authorized by this plan.
- Reconcile both Jenkins implementations rather than selecting one wholesale. Preserve successful delivery, isolated per-build artifacts, verified image manifests, trend refresh/rollback ordering and PR #23's credential masking. Re-run pipeline validation and a targeted, isolated regression before any future deployment.
- Reconcile Dockerfiles around scanned and pinned runtime images without discarding PR #23's application dependencies. Avoid broad image builds until disk headroom is adequate.
- Preserve both sets of documentation, review history, student materials and pending items. PR #24 and PR #25 remain isolated course demonstrations and must not be merged into the application.

The M10 context candidate is tokenizer-tested but has not passed native CUDA or browser scoring. Discussion evidence has synthetic M5/M6/M7 coverage only; M3 approval, reviewed production origins, live collection and fixed-cohort M11 verification remain open. Independent student judgments and hosted comparisons remain pending.
