# Phase 2 dataset and evaluation

## Collection and replay

The collection plan in [collect.py](../jobs/ingestion/collect.py) has 36 named search niches, one 20-result GitHub search and six 20-result npm pages per niche, and ten 12-item slices of the official Show HN feed. The 82 admitted scopes cover one provider and niche or one HN slice each. The operator authorizes their finite page and step budgets through M5. Resuming reuses the same scopes and snapshot. It cannot increase an exhausted allowance. Provider pacing and retry delays are respected by the client and enforced by M5. HN offsets and GitHub pages are bounded and require approval when they move beyond the first page.

Source fields come from the [official Hacker News API](https://github.com/HackerNews/API), [GitHub repository search](https://docs.github.com/en/rest/search/search#search-repositories), and [npm registry search](https://api-docs.npmjs.com/). Large-scale collection did not request READMEs, repositories, npm tarballs, linked webpages, or comments. Retain the checked public provenance. [GitHub's terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service), the [npm registry terms](https://docs.npmjs.com/policies/open-source-terms/), and the [Hacker News legal page](https://news.ycombinator.com/legal) govern each source. Repository code licensing and contributor descriptions can have different permissions. The live snapshot lives in the ignored local data directory for course evaluation. Confirm redistribution rights and training use per source and record before sharing a dataset or using it as training data.

The NDJSON checkpoint has one recorded M4 response per planned request or failed attempt. It retains provider status and exact native IDs and can be replayed during a source outage. The writer fsyncs each line, skips completed requests on restart, and can discard a torn final line. Keep the snapshot and its SHA-256 together for the exact corpus. A new collection reflects current provider results and rankings.

## Eligibility, cards, and evidence

The loader validates the scope and public record shape and requires GitHub and npm metadata to match each planned query term using conservative prefix matching. Show HN is a separate feed. The normalizer requires a substantive description or descriptive Show HN tagline, drops empty and placeholder content, sampled type-definition wrappers, and records flagged by instruction filtering, and checks platform URL consistency. These filters make a candidate product inventory. Student sampling should still review relevance and product quality. Unknown problem, customer, funding, stage, and missing dates remain explicit unknowns.

- The source key is the Phase 1 platform/native ID. Stable card IDs are seeded from the first record admitted into a product and retained across reruns. Stable evidence IDs hash the source ID and verbatim cleaned quote. Chunking uses contiguous passages of up to 125 whitespace tokens with up to 15 tokens of overlap. The encoder prepends the name before embedding and caps input at 256 model tokens.
- Canonical URLs normalize host spelling, strip tracking parameters and fragments, and reduce GitHub paths to the repository. Canonical HN discussion IDs retain their `id` query. Original source URLs are stored separately for citations.
- Shared product links, sufficiently descriptive exact copies, or close descriptions under the same name can merge products. Near checks use word-set overlap of at least 0.8 or normalized sequence similarity of at least 0.90, with a vocabulary minimum. Link grouping can be conservative with package monorepos. The earliest card survives a merge. Retired card IDs stay resolvable and chunk references follow the source memberships.
- Independence uses an exact statement fingerprint, shared project publication origin when GitHub and npm point to the same repository, and near copies on a linked product. Distinct sourced evidence can survive on one card. Treat `independent_source_id` as a conservative inference for gate review. The heuristic has limited author and syndication information.
- Data changes commit atomically with embeddings and the index revision. An interruption rolls back the index transaction. The run ledger records completion or failure, and a hard termination can leave an unfinished run row. Replaying the durable input is safe. Stable unchanged chunks keep their IDs. Changed text can supersede its old citation. Run a separate index build to change embedding versions.

## Evaluation

The [fixed 24-card fixture](../tests/fixtures/retrieval-v1.json) has 20 AI-proposed candidate queries and preliminary graded relevance labels. It is synthetic and kept apart from the real corpus. No student has verified these queries or judgments. Both students still need to contribute ten independently written queries each and verify graded relevance judgments, including difficult real-corpus cases.

Primary metric is **nDCG@5** because strongly supportive results should precede partial matches in the first evidence batch. The harness also reports precision, recall and mean reciprocal rank at five using the same corpus for keyword-only, vector-only and hybrid modes. Run `python -m jobs.ingestion.evaluate` with the prepared model and a dedicated `KB_EVAL_DATABASE_URL` ending in `/kb_eval`. Add `--gate` to compare to the versioned fixture floors. The harness protects the fixture from live-corpus writes by using a separate database and checks the corpus membership. CI uses the static test fixture and downloads only immutable, verified build-time model artifacts.

For student judgments copy the following fields into a separate evaluation file. Use grades 0 (irrelevant), 1 (partly useful), 2 (useful) and 3 (direct support).

| Query | Evidence ID or card ID | Grade | Supporting passage | Reviewer | Notes |
| --- | --- | --- | --- | --- | --- |
| Student-written query | Reviewed citation | 0–3 | Quote and URL | Student initials | Why the source supports the query |

## Measured Phase 2 run

Collection ID `p2-corpus-v1` used 82 operator-authorized scopes, 383 upstream pages, and 382 fetch steps including HN feed requests and the initial robots check. The local snapshot is `.idea-lab-data/p2-corpus-v1.jsonl`, SHA-256 `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`.

| Source | Raw fetched | Relevance screening rejected | Normalization rejected | Distinct indexed source records | Distinct cards with source |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hacker News | 120 | 0 | 6 | 114 | 113 |
| GitHub | 720 | 62 | 144 | 511 | 510 |
| npm | 4,320 | 2,135 | 311 | 1,866 | 1,571 |
| Total | 5,160 | 2,197 | 461 | 2,491 | 2,180 globally |

Source card memberships overlap. Ingestion recorded 305 duplicate product matches, 11 updates within the batch, and six merged card aliases. M5 returned zero source errors and zero upstream drops. First ingestion produced 2,537 chunks and 2,537 embeddings in 79.8 seconds. A replay took 2.2 seconds, added no source records or cards, and preserved all corpus counts and revision `d00cc656-0cfd-4c24-86af-362085c4d75d:1`.

| Retrieval on the synthetic fixture | nDCG@5 | Recall@5 | Precision@5 | MRR@5 | Median query |
| --- | ---: | ---: | ---: | ---: | ---: |
| Keyword | 0.898635 | 0.925 | 0.24 | 0.916667 | 20.23 ms |
| Vector | 0.993696 | 0.975 | 0.25 | 1.00 | 23.67 ms |
| Hybrid and reranked | 0.964580 | 1.000 | 0.26 | 0.975 | 23.39 ms |

Vector mode led on nDCG, and hybrid retrieved every labelled relevant item in the top five. The preliminary fixture floors are 0.89, 0.98 and 0.95 nDCG@5, respectively. They protect the versioned test fixture and need student agreement before serving as an academic baseline. The latency figures include database access and, for vector and hybrid, online query embedding on the local CPU.
