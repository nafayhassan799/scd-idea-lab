# Discussion evidence work in progress

`DiscussionEvidence` is a separate type from product cards. Individually fetched GitHub issues and Hacker News comments retain their source, exact URL, topic, publication/update times and sanitized text. Exact mirrored text shares a conservative independence ID across platforms. Pull requests, mismatched URLs, missing dates, removed comments and recognized instruction injection are rejected.

The M5 fetch operations require an explicitly configured, operator-reviewed allow-list (`TOOLS_DISCUSSION_ALLOWLIST`) and a budget with an approval ID. Each run/job scope is limited to five discussion steps per topic, including cached reads. Without a configured allow-list, all discussion reads fail closed. The allow-list is a trusted operator-supplied file, not cryptographic proof of human review; no reviewed production entries have been supplied. Existing source responses omit the new field when there are no discussions for backward compatibility. The tests use synthetic responses and do not assert live evidence.

This is an incomplete source-layer change. It does not yet connect the M3 user-approval flow, collect or ingest live discussion records, attach discussions to product families, expose them in M6 retrieval or analytics, or verify M7 windows and M11 two-platform gates. Issue #18 is not complete.

The M6 work in this branch adds separate discussion storage attached only to an existing canonical product family, a shared search view and citation resolution. Synthetic PostgreSQL testing checked replay stability, product/source counts, exact cross-platform mirrors including a duplicate product description, and citation lookup. Product-family merges also carry attached discussion records forward. The separate test database is retained.

The index currently trusts validated output from the configured M5 collector and an operator-selected family mapping; it does not authenticate arbitrary input as a live fetch. M7 analytics and live collection are still unconnected, and no real discussion corpus or two-platform M11 verification is claimed.
