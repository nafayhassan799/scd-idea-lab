# Phase 1 scout and Tool Layer contract

Internal JSON APIs use `schema_version: "1"`, the shared [Pydantic models](../contracts/scouting.py), and OpenAPI at `/openapi.json` on each service. Requests may omit the version to use version 1. Unknown fields and versions are rejected. Each service exposes unauthenticated `GET /health` and `GET /ready`. Readiness checks local configuration and writable ledger for M5, and M5 readiness for M4.

| Service | Endpoint | Authentication | Purpose |
| --- | --- | --- | --- |
| M5 | `PUT /budgets` | `TOOLS_BUDGET_TOKEN` | Enroll a run or job or apply its recorded approval. Returns caps and cumulative usage. |
| M5 | `POST /fetch` | `TOOLS_FETCH_TOKEN` | Fetch or serve cached public data for one allow-listed operation. |
| M4 | `POST /scout` | `SCOUTS_API_TOKEN` | Collect from selected sources in parallel through M5. |

Send credentials with `Authorization: Bearer <service-token>` on the appropriate job, run or operator path. The M5 budget credential belongs to the trusted control plane. The existing public gateway and UI do not route to these endpoints. The loopback ports are for local development.

Internal service callers are trusted to forward their assigned scopes. Before bridging live student runs, M3 must resolve end-user ownership and forward the scope associated with the stored run.

## Budget and operations

```json
{"schema_version":"1","scope":{"kind":"run","id":"run-90"},"pages":8,"steps":16}
```

`PUT /budgets` returns the same fields, `approval_id`, `pages_used`, and `steps_used`. Defaults are 8 pages and 16 steps. The scope kind and ID form the budget key. One step is reserved per authorized fetch, including cache hits. Each upstream attempt, retry and runtime robots request reserves a page before DNS and HTTP. A denied local rate limit does not consume a page.

M3 should enroll the scope before scouting, pause on `approval_required` or `budget_exhausted` when more work is proposed, and write the real approval in its own run state before calling the issuer. On approval, send the same scope with the stored `approval_id` and unchanged or expanded limits, up to 50 pages and 100 steps. Identical requests preserve counters. Changing an approved budget or decreasing an existing cap returns 409. On decline, do not issue the approval. An approval ID is a control-plane assertion, and M5 does not share M3's approval store. In Phase 1 the operations are free. M5 reserves page and step units, and traces report zero model tokens and cost. A future hosted model operation needs its own typed provider adapter, credential, and atomic reservation and reconciliation for projected tokens and money before dispatch.

```json
{"schema_version":"1","scope":{"kind":"run","id":"run-90"},"parent_step":"scouting-1","operation":"github_search","query":"task scheduling","limit":2,"tier":"standard"}
```

| Operation | Parameters | Fixed provider route |
| --- | --- | --- |
| `hn_show` | `limit` 1–20, default 3, `offset` 0–199, default 0 | `hacker-news.firebaseio.com/v0/showstories.json` |
| `hn_item` | `item_id`, positive JSON integer | `hacker-news.firebaseio.com/v0/item/{id}.json` |
| `github_search` | `query`, `limit` 1–20, `page` 1–5, default 1 | `api.github.com/search/repositories`, forces `is:public` |
| `npm_search` | `query`, `limit` 1–20, `offset` 0–200, default 0 | `registry.npmjs.org/-/v1/search` |

The query accepts 2–80 characters made of letters, numbers, spaces, underscores and hyphens, starting with a letter or number. Send public search keywords. Deep tier, a limit over 5, and proceeding past the first page of any source require approval even when a caller requests standard tier. Scouts accepts optional `hn_offset`, `github_page`, and `npm_offset` for those pages. The standard allowance can be smaller than a full scout request. Use a smaller limit or fewer sources when a run has little headroom.

Fetch success returns `scope`, `step_id`, `source`, `status`, `cache_hit`, `fetched_at`, `records`, `item_ids`, `dropped_count`, `has_more` and `warning`. `hn_show` supplies item IDs for separately budgeted fetches. The other operations supply normalized records. Status `fresh` includes cached data within its TTL. Stale data keeps its original timestamps and carries the error that caused fallback. Expired data can be served for a further 24 hours on timeout, outage or rate limiting. A successful empty result returns an empty list.

An API failure uses its HTTP status and a compact versioned body such as:

```json
{"schema_version":"1","code":"approval_required","message":"This operation needs a recorded approval.","retry_after_seconds":null}
```

Validation gives 422. Missing or incorrect service credentials give 401. Unregistered scopes, approval requirements and denied destinations give 403. Budget conflicts give 409. Page or step exhaustion and provider rate limits give 429. Provider errors, disallowed same-host redirects and unusable robots policies give 502. Readiness problems give 503 and outbound timeouts give 504. Rate limit responses include `Retry-After` when known. Errors omit credentials, raw provider responses and submitted values.

## Scout response and provenance

```json
{"schema_version":"1","scope":{"kind":"job","id":"scout-demo-1"},"sources":["hackernews","github","npm"],"query":"task scheduling","limit_per_source":2,"npm_offset":0}
```

M4 returns `scope`, `step_id`, `parent_step`, and one result per requested source in request order. Each contains `source`, `status` (`fresh`, `stale` or `unavailable`), `records`, `errors`, `fetched_at`, `has_more`, and `dropped_count`. One failing source can report `unavailable` alongside successful sources in a 200 response. Partial HN collection retains usable records and scoped errors. An empty successful result differs from an unavailable result. GitHub and npm apply the query. Hacker News samples the current Show HN feed because its official API has no text search.

Each record supplies `source`, `native_id`, `record_id`, canonical `url`, cleaned `title`, cleaned `text`, `tags`, untrusted `related_urls`, source timestamps, original `fetched_at`, `content_sha256`, and `sanitized`. HN uses the discussion URL and keeps the outbound product link as metadata. GitHub uses the numeric repository ID across renames. npm uses the package name and version update date, with initial publication left null. The content hash helps detect exact copied text. A platform record ID represents a source record. Phase 2 must cluster duplicates and syndicated records before assigning an independent source ID for the verdict gate. The knowledge base should derive stable card and chunk IDs and retain the original supporting quote and public URL.

M5 emits one versioned JSON-line trace per fetch. M4 emits one per source with matching scope and parent step IDs. Events include source, operation, timing, pages, retry count, cache flag, sanitization count and error. Both write to stderr so the CLI can emit clean JSON on stdout. M13 ingestion, dashboard and replay remain integration work.

## Provider policies checked on 2026-12-05

| Source | Access and collection | M5 policy |
| --- | --- | --- |
| Hacker News | Official Firebase API publicly exposes recent Show HN IDs and story records without a key. Its documentation lists no published rate limit. The live API host's robots file allows JSON routes and disallows other routes. [Official API](https://github.com/HackerNews/API). | Recheck recognized robots directives hourly and stop live collection if they change. 30 attempts/minute, 240/hour. Five-minute result TTL. |
| GitHub | Public REST repository search accepts unauthenticated requests. GitHub documents 60 unauthenticated REST requests per hour and a separate search quota. Optional `TOOLS_GITHUB_TOKEN` is used only at `api.github.com` and public results are still checked. The API host returned 404 for robots. [Search API](https://docs.github.com/en/rest/search/search#search-repositories), [rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api), [API terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#h-api-terms). | Eight attempts/minute and 45/hour with a conservative fallback hold on 403. Honor upstream retry or reset headers. 15-minute TTL. |
| npm | Official anonymous public package search provides package descriptions and provenance. The registry URL for robots returned JSON metadata for a package named `robots.txt`. Use only the documented search API. [Registry API](https://api-docs.npmjs.com/), [npm terms for public APIs](https://docs.npmjs.com/policies/open-source-terms/), [crawler policy](https://docs.npmjs.com/policies/crawlers/). | At least one second between attempts, 30/minute and 300/hour. 15-minute TTL. |

[Product Hunt](https://api.producthunt.com/v2/docs) requires an access token for its GraphQL API, with noncommercial use by default. [Reddit](https://support.reddithelp.com/hc/en-us/articles/14945211791892-Reddit-Data-API-Wiki) documents OAuth and its Data API policy. The [YC directory](https://www.ycombinator.com/companies) is a public website. This phase uses npm for its documented anonymous search endpoint and skips directory scraping. Collection is restricted to public metadata and upstream citations. Review relevant licensing and redistribution or training rights before publishing a dataset or using source material for fine-tuning.

## Boundaries

M5 checks all resolved addresses, pins the connection to a validated public IP and verifies TLS for the provider host. It rejects redirects and ignores proxy environment variables. Caches store only normalized results. Upstream attempts have a four-second cap each, at most one retry on transient failures, and an 11-second operation deadline. M4 applies a 45-second collection window per source and leaves upstream retries to M5. The Compose profile attaches M4 only to an internal network. Cluster-level enforcement depends on the future default-deny NetworkPolicy.

The sanitizer strips HTML markup and suppresses fields with recognized model-directed text. All fetched material remains untrusted. M12 must keep instructions and tools separate from evidence, verify claims and citations, and handle obfuscated and novel injection cases.
