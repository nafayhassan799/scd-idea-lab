# Validate academic evidence and isolate delivery results

Status: proposed; implementation is under review and live delivery remains unverified.

Academic evaluation previously accepted a count and checksum string without reading the reviewed labels. A synthetic report repeating one ID 60 times and containing an empty hosted result passed. The scoring-reference gate now checks the pinned held-out file, exact distinct case IDs, the actual student-review file hash, reviewer assignments and valid labels. Missing or invalid material is pending. A hosted comparison remains pending until real measurements can be tied to M5 usage; no provider usage is inferred from a report key.

Jenkins workspaces can be reused after a failure. Both pipelines now isolate results and rollback records by job and build, initialize that directory before checkout, and guard archival and rollback on successful initialization. The actual Jenkins reused-workspace regression remains pending while Docker storage is unhealthy.

The tradeoff is a stricter workflow: students must supply the original reviewed labels and future hosted comparisons need auditable usage evidence. This protects against accidental false passes but does not by itself authenticate the identity of a person who prepared a file. Deterministic fixture checks remain independent of these academic prerequisites.

AI use: Codex reproduced the reported failure, drafted the correction and tests, and recorded the remaining verification. Student review is pending.
