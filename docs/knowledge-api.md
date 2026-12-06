# Internal knowledge API v1

M6 runs on internal service `kb:8000` in Compose and Kubernetes. `GET /health` reports process liveness. `GET /ready` checks the loaded model's index in Postgres. Search, evidence, cards and metrics require `Authorization: Bearer <KB_API_TOKEN>`. The analytics endpoints use a separate credential. The [Pydantic contract](../contracts/knowledge.py) and OpenAPI define request bounds and field types.

## Search and citations

```json
{
  "schema_version": "1",
  "scope": {"kind": "run", "id": "run-90"},
  "parent_step": "evidence-lookup",
  "query": "track household spending and recurring expenses",
  "filters": {
    "sources": ["github", "npm"],
    "niches": ["finance"],
    "published_from": "2025-01-01T00:00:00Z",
    "published_until": null
  },
  "limit": 5,
  "mode": "hybrid"
}
```

`POST /search` accepts a 2–500 character query and a limit of 1–30. Modes are `hybrid` (default), `keyword`, and `vector`. The source, date, and niche filter families combine with AND. Alternatives within a source or niche list combine with OR. The publication window includes its lower bound and excludes its upper bound. Date-filtered results require a known published date. npm search provides a version update date, so its publication date remains null. Tags combine validated source tags with rule-derived candidate categories useful for filtering. M7 can introduce its own taxonomy after agreeing on a mapping.

The response returns ordered `hits`, an index revision, model revision, retrieval algorithm version, UTC retrieval time, latency, and cache status. Each hit contains:

- `evidence` in the existing strict `contracts.verdict.EvidenceItem` shape. Pass the nested object to M11 with no modification.
- `chunk_id` and `record_id` plus source-supplied name, niche tags, and publication and fetch timestamps.
- A relative ranking score for the selected retrieval mode. Treat the numeric value as a retrieval score.

`GET /evidence/{evidence_id}` resolves the stored chunk and public provenance. An empty filter match returns `hits: []`. `GET /cards/{card_id}` returns the authoritative card ID, representative source article, and all source memberships with their independent evidence IDs. Retired card identifiers resolve through aliases. Both lookup endpoints return 404 for an unknown ID. The API returns 422 for invalid requests and 401 for missing or invalid service credentials.

## Ranking and state

PostgreSQL full text search builds an English `tsvector` from the recorded name and quote, with greater weight on the name. Query terms form an OR query, and candidates are ordered by `ts_rank_cd`. pgvector supplies exact cosine ranking of stored 384-dimensional MiniLM vectors. Candidates below 0.17 cosine similarity are omitted from the vector list. Both paths apply the same filters before ranking. Hybrid search uses reciprocal rank fusion with rank constant 20 and relative keyword/vector weights 1.0/0.9. It then reranks the merged subset by whole-token title and quote coverage and removes repeat hits from the same card and inferred evidence group. Candidate budgets range from 60 to 150 per path. Corpus size makes an exact vector scan practical for this phase.

Redis TTL defaults to 300 seconds. The key covers the folded query, normalized filters, limit, mode, database generation and revision, model variant and retrieval version. A commit that changes indexed data advances the revision. Search reads revision and candidates in an MVCC snapshot and stores results under the revision used. Each response carries its own scope and timestamp, including on cache hits. Search stays ready during a Redis outage and queries Postgres directly. The `cache_errors` metric records affected searches.

`GET /metrics` reports source and tag coverage, last successful ingestion, source observations, index revision, and process-level request counts, cache hits, cache errors and mean search latency. A fresh source observation ages to stale after 24 hours. Source status is tracked independently of whether its last accepted cards are still indexed. Search traces omit query text, tokens and credentials. M13 stream ingestion is an integration task.

## Private analytics export

`GET /revision` returns `index_revision` and `model_revision` in the versioned response to authenticated M9 callers using `KB_API_TOKEN`.
`GET /revision` returns the current index and embedding model revisions with `KB_API_TOKEN`, the same authorization used for search and citations. M9 uses this stable, backwards-compatible endpoint to pin its read sequence without requiring the separate analytics credential. The additional coverage revision remains on the analytics endpoints.

`GET /analytics/state` returns the index, model and coverage revisions. Coverage changes when effective source health or the last successful observation changes, even when the same cards remain indexed. `GET /analytics/records?limit=80` exports canonical memberships, source timestamps, original citations and the average of each record?s stored MiniLM chunk vectors. The first page includes corpus counts and source coverage. Continue with `next_cursor` and the first page?s `index_revision`, and restart if any revision changes. Each page uses a read-only repeatable-read transaction. Both analytics endpoints require `Authorization: Bearer <KB_ANALYTICS_TOKEN>` and use [shared analytics contracts](../contracts/trends.py).

The additive migration adds `source_record.updated_at`. To backfill an existing volume, build the current KB and ingestion images and replay the original Phase 2 JSONL. Records with matching fingerprints fill a previously null update date without replacing their cards, memberships, chunks, or citations. An actual metadata change increments the index revision once per ingest. An unchanged second replay produces zero backfills and no revision change. npm version dates remain separate from publication dates.

For container workflow and environment configuration see [README](../README.md). See [the dataset and evaluation notes](knowledge-dataset.md) for the reproducible collection and gate.
