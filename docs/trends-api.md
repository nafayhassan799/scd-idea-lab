# Internal trends API v1

M7 listens on `http://trends:8000` inside the analytics network. It reads only M6's authenticated analytics export. Its own read and refresh credentials have separate scopes. All reads return schema version `1` and successful analytics responses include scope, parent step, analysis ID, index revision, embedding model revision, analysis and taxonomy versions, UTC as-of date, and analysis timestamp. The [typed contracts](../contracts/trends.py) and OpenAPI define the wire format.

| Endpoint | Access | Response |
| --- | --- | --- |
| `GET /health` | Internal network | Liveness |
| `GET /ready` | Internal network | 200 when an analysis matches the current M6 index revision and model, otherwise 503 |
| `GET /niches` | `TRENDS_API_TOKEN` | Named niches, counts, terms, optional profile matches, and `next_offset` |
| `GET /niches/{niche_id}` | `TRENDS_API_TOKEN` | Niche fields and up to five representative cards with original M6 citations |
| `GET /niches/{niche_id}/trends` | `TRENDS_API_TOKEN` | UTC monthly activity, source coverage, missing-date counts, and comparison |
| `GET /niches/{niche_id}/gaps` | `TRENDS_API_TOKEN` | Paginated, source-backed pains and feature hypotheses or an explicit abstention |
| `GET /metrics` | `TRENDS_API_TOKEN` | Corpus counts, coverage, classifications, refresh and request counters, and mean handling time |
| `POST /refresh` | `TRENDS_REFRESH_TOKEN` | Counts, revisions and elapsed time for the published analysis |

Use `Authorization: Bearer <token>`. Use repeated `sources`, `skills` or `interests` keys for list values. Reuse the selected `scope_id` and `parent_step` across related reads. The default scope for an uncorrelated read is a generated job ID. The following requests show a Discover flow and a bounded refresh.

```http
GET /niches?scope_id=discover-42&parent_step=discover-niches&skills=accessibility&interests=screen%20reader&limit=5
GET /niches/niche_accessibility_v1?scope_id=discover-42&analysis_id=<id-from-list>
GET /niches/niche_accessibility_v1/trends?scope_id=discover-42&analysis_id=<id-from-list>&sources=github&from_month=2026-06-01&until_month=2026-12-01
GET /niches/niche_accessibility_v1/gaps?scope_id=discover-42&analysis_id=<id-from-list>&limit=10
```

```json
{"schema_version":"1","scope":{"kind":"job","id":"refresh-42"},"parent_step":"knowledge-ingestion"}
```

## Filters, availability, and scheduling

Dates are first-of-month in UTC, with an inclusive start and exclusive end. The default trend display spans 13 months including the current incomplete month. Explicit ranges may cover up to 36 months. An explicit date filter on list or detail selects memberships with a known publication or update event in the interval. A gap date filter selects known **report** dates and rechecks independent support. With no date filter, gaps may carry explicitly undated support. Unknown-date counts in trends describe the selected sources for that niche. Pagination applies to list and gaps. Pass the same filters and `analysis_id` with each `next_offset`.

Profile matches use whole tokens from the niche label and representative terms. Matching input phrases appear as `profile_matches`. Ranking is by the number of matching phrases, then unique card count, then niche ID. Send only operational skills and interest terms. M9 owns feasibility and scoring.

Refresh admits one request at a time, reads at most 6,000 memberships by default and uses a 90-second analysis budget. `TRENDS_MAX_RECORDS` accepts 1–20,000. The tool verifies the revision after export and retries one revision change before returning 409. Snapshot replacement is atomic. An unready or superseded snapshot returns 503, and an explicitly outdated `analysis_id` returns 409 when a current snapshot exists. Restart the read sequence after a 409. After a 503 wait for an entitled operator or scheduled job to refresh. Caller errors use 401 for credentials, 404 for unknown niches and 422 for invalid inputs. The scheduled job can run `python -m services.trends.refresh` with `TRENDS_URL=http://trends:8000` and the refresh token. Trigger it after a successful ingestion as well as on the daily schedule. An optional UTC `as_of` bounds dated observations in the current corpus. It does not reconstruct the corpus or source availability at a past date.

## Interpreting results

Monthly totals count distinct canonical products and source memberships with at least one qualifying event. Per-source event counts distinguish Hacker News submission, GitHub repository creation, GitHub push and npm version update. Treat all of these as observations of the source. Products with unknown publication dates stay unknown. Zero means no matching observation in the snapshot. Coverage spans are the oldest and newest observed events and do not imply complete coverage between those endpoints.

The comparison uses unique products with a publication or creation event in each of the preceding and recent complete windows. The current UTC month is excluded. Fresh sources must have a first observation on or before the start of the prior window and a final observation in or beyond the last month of the recent window. Both windows need two distinct products each and eight counted across the pair by default. The ratio divides recent by prior. Rising requires a ratio of at least 1.35 and growth of at least three. Saturated means a 0.85–1.15 plateau with at least 24 recent products observed across all three months at the default window width. It is a supply proxy within this corpus. Flat covers the remaining comparisons with a ratio of at least `1 / growth_ratio`, including increases below the absolute growth threshold. Sparse comparisons, missing or stale coverage, and larger declines return `insufficient_evidence` with a reason. Override clustering and comparison settings using [`TRENDS_SETTINGS_JSON`](decisions/0004-seeded-niche-analytics.md).

Gaps distinguish `reported_pain` from `candidate_feature_gap`. Each result contains a deterministic ID, a niche ID, counts of qualifying origins and canonical products, strength, date bounds where known, undated count, claim excerpts, original M6 citations and observed counterevidence where available. Confidence indicates evidence strength. The query-selected corpus is a limited sample of public product materials. Read the exact evidence before turning any result into a product hypothesis.

## Integration for M3, M8 and M13

- **M3 Orchestrator** calls the list with the authorized profile's bounded skills and interests, then fetches detail, trends, and gaps under the same analysis ID and run scope. Save the revision, model, as-of date, reason codes and evidence IDs with the run. Keep the recorded path available when the live service is unavailable and represent abstentions directly in the Discover result.
- **M8 Ideation** consumes niche label, description, terms and selected evidence. Carry the original `EvidenceItem` with candidate features and counterevidence so M11/M12 can resolve the same IDs. A reported pain can motivate a hypothesis. A feature gap is provisional. When a response abstains, describe missing evidence and leave the feature claim unresolved.
- **M13 AgenticOps** imports successful `tool_call` events from the trends container logs. Correlate `scope` and `parent_step` with the run or ingestion job and preserve the emitted `step_id`, `agent=trends`, operation, UTC timestamp, latency, analysis ID and index revision. The endpoints and structured logs can be integrated without forwarding tokens or profile text. M13 trace ingestion and application wiring are future integrations.
