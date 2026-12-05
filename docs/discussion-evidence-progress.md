# Discussion evidence work in progress

`DiscussionEvidence` is a separate type from product cards. The current normalization helpers accept a single GitHub issue or Hacker News comment with an exact expected identity, a valid publication date and sanitized text. Exact mirrored text shares a conservative independent-source ID across platforms. Pull requests, mismatched URLs, removed comments and recognized instruction injection are rejected in tests.

This is only a source normalization boundary. It does not yet fetch or ingest live discussion records, verify a reviewed allow-list, enforce per-topic M5 approval and budgets, attach discussions to product families, expose them in M6 retrieval or analytics, or verify M7 windows and M11 two-platform gates. No live discussion has been collected by this code, and issue #18 is not complete.
