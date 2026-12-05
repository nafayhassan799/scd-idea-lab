# Keep card identity and evidence identity separate

**Status** — Implemented for Phase 2 and awaiting student review. [Issue #6](https://github.com/nafayhassan799/scd-idea-lab/issues/6)

One product can appear as an npm package, a GitHub repository, and a Hacker News launch. Counting those appearances as separate products inflates the corpus. Counting a copied claim as independent evidence inflates a verdict's evidence gate.

Use PostgreSQL with pgvector in an isolated database and the `knowledge` schema. The database records cards, aliases, source memberships, chunks, vectors, source health, and each ingestion attempt. PostgreSQL can update these together with the index revision. The known corpus size allows exact cosine distances. An approximate vector index would add a separate recall tradeoff. Redis serves version-scoped search results.

Keep source-native identifiers and original source URLs. Canonical links, substantive exact description matches, and same-name near duplicates connect product records. Keep the earliest-seen card ID when merging groups and map retired IDs directly to the surviving card. A source-and-quote fingerprint gives stable chunk and evidence IDs through a card merge. Separate independence grouping folds copied statements and shared publication origins into one group. A distinct statement on the same card can remain independently attributable when these signals differ.

MiniLM provides a small pretrained embedding model with a checksum-verified quantized ONNX artifact and no runtime download. Rank Postgres full-text candidates and exact cosine candidates separately before fusing and reranking. The representative card preserves the source's words and explicit unknown fields. The source and product heuristics still need student audits, especially package monorepos, relaunches and copies that are paraphrased heavily.
