# ADR 0007 · Revision-bound evaluation and drift

## Decision

Keep deterministic fixtures, preliminary model comparisons, student-reference results and live service checks as distinct report gates. Preserve the existing retrieval and verdict engines. Publish an allow-listed producer trace projection for ingestion by AgenticOps. Capture corpus drift read-only at a pinned index revision. Compare only observed series with matching reference or taxonomy cohorts and sufficient samples.

## Consequences

Recorded responses let CI test behavior with no provider calls. They exercise handler decisions and explicit failure paths. The separate live M6 revision check and human-reference workflows remain necessary. Exact thresholds are reproducible, and missing observations are visible without forcing a verdict or a drift claim. Jenkins can run the restricted evaluation workload after ingestion and nightly beside the existing dashboard. A queue or collector must connect producer JSON lines to the owner-scoped runtime, and the students must supply the independent references.
