# Route scout collection through typed M5 operations

**Status** — Proposed for team review in Phase 1.

Scouts need repeatable public evidence while the orchestrator needs to stop expensive work before it reaches providers. Arbitrary URL fetching would make provenance, rate limits and approval hard to enforce. Sending every scout directly to its provider would distribute credentials and egress rules.

M5 accepts named, versioned operations with bounded parameters. Each operation resolves to a fixed HTTPS origin and API route. M5 verifies DNS answers and connects to the validated numeric address with TLS verification for the original hostname. It denies redirects. M4 has one network client for M5. The Phase 1 Compose network gives egress only to M5 within the scout stack.

A distinct control-plane credential creates a scope budget and applies one monotonic increase with an approval ID. M5 reserves fetch steps, upstream attempts and provider quota in SQLite. Repeating an identical budget request preserves counters. Cache hits use a step. Timeouts and retries consume attempt budget since a timed-out request may have reached the provider.

SQLite works for the single local M5 instance and survives container restarts with its volume. A shared transactional ledger is required before independent M5 replicas. Kubernetes NetworkPolicy and M3 approval integration require coordination. The source API returns public text as untrusted data, with instruction filtering as an additional M12 input control.

**Alternatives considered** — Generic URL proxy with host checks, direct provider clients in the scouts, and retaining only recorded responses. The typed adapter gives tighter operation and quota controls while keeping bounded live collection reproducible.

**AI use** — Codex drafted the decision, implementation and verification. Student review is pending. [Tracking issue](https://github.com/nafayhassan799/scd-idea-lab/issues/3).
