# Reviewed scheduling discussion evidence

The existing corpus contains the Thunderbird Appointment family at `card_8d750dba58fc6713d6a549cb5b45d70e`, linked to `https://github.com/thunderbird/appointment`. A Codex-assisted read-only review on 2026-12-06 identified GitHub issues #722, #1040 and #905 and Hacker News comment #47786264 as a small, directly related candidate scope. The GitHub API identifies the three issue authors as contributors or members. The Hacker News comment identifies its author as the project head, and GitHub issue #722 has the same public account name.

All four candidates are conservatively assigned the same non-personal origin label. They must not be counted as four independent sources; the product affiliation is mapped to the existing product listing's independence ID. The HN comment is a project statement, not proof of an independent customer problem. The issue descriptions are public but may contain third-party or personal details, so use only sanitized local evidence and do not send them to a hosted model without separate authorization.

The original proposal is deliberately fail-closed and cannot be configured as the M5 allow-list. The separate `reviewed-scheduling-allowlist.json` records Codex's review authorized by Irtaza and conservatively binds all four reports to the same project-affiliated origin and canonical source. It does not itself grant a run permission: M3 must still display and approve the exact plan. A separately approved run collected these four records; see the live measurements below.

Read-only baseline on 2026-12-06: live knowledge revision `ef760286-c067-4c8a-b448-bb3f02b75711:1` had 2,180 distinct product cards referenced by 2,491 source records; the card table also had six aliases, for 2,186 stored card rows. The proposed family has one source record, `github:524992125`, with independence ID `origin_7e7dae17c940f2765914e2b7b018a636` and the Thunderbird Appointment repository URL. At that baseline the deployed knowledge schema had no `discussion_evidence` table. These are before-ingestion measurements, not an after-ingestion comparison or an approval of the proposal.

The index requires an explicit origin-to-product-source affiliation and verifies that the named source belongs to the selected canonical family. Differently worded observations with the same reviewed origin inherit that product source's independence ID; a conflicting prior identity or exact duplicate statement fails closed. Existing discussion rows with unknown reviewed origin must be reviewed before ingestion. This deliberately conservative first path does not certify independent users: it groups an observation with a product source unless a future separately reviewed mechanism proves independence. An isolated synthetic PostgreSQL regression verified the mapping, replay, citation retrieval and unchanged product counts, and an M11 regression rejects multiple cross-platform observations with the same origin. The reviewed mapping and M3 approval path were subsequently verified with the live records below.

A read-only public metadata check found further candidate GitHub issues [#1910](https://github.com/thunderbird/appointment/issues/1910), [#1903](https://github.com/thunderbird/appointment/issues/1903), [#1865](https://github.com/thunderbird/appointment/issues/1865) and [#713](https://github.com/thunderbird/appointment/issues/713) with GitHub `author_association` reported as `NONE`. That field does not prove independence, and these items have not been added to the reviewed list or collected through M5. Their relationship to the project, duplication and safety still require review; do not count them as independent on this metadata alone.

Irtaza confirmed on 2026-12-06 that these candidates should be treated as affiliated until stronger evidence verifies otherwise. The conservative product-source mapping therefore applies; none of these candidates is approved for collection merely by this decision.

`contracts.discussion_approval` defines a bounded plan fingerprint tying a run to its exact topic, destinations, canonical card and product source. M3 stores an immutable plan and owner-scoped decision, displays the exact destinations, rejects changed plans or mismatched approval hashes, and only dispatches an approved plan held under an unexpired worker lease. A separate M5 dispatch helper validates the bounded budget and returned identities; synthetic tests exercise the actual M5 API, allow-list and usage ledger. Discussion collection is disabled unless a reviewed policy and distinct M6 write credential are configured; the old npm-search approval cannot authorize it. The flow was subsequently deployed to an isolated M10 browser stack and tested with live sources.

M6 has an internal ingestion endpoint, disabled unless configured with a distinct write credential and a reviewed policy binding the exact destinations and canonical product family. Synthetic API and isolated PostgreSQL tests cover access control, policy matching, attachment, replay, citation retrieval and unchanged product counts. The endpoint trusts an authenticated M3 caller to have checked its persisted decision; an approval hash alone is not proof of human consent. The connected worker and endpoint were subsequently deployed with this feature enabled for the isolated workflow.

A coordinator helper reads the approved plan from the lease-holding M3 worker, fetches only its approved M5 targets and rechecks the lease and plan before calling M6. Synthetic tests verify that a missing approval or lost lease prevents indexing. A controlled synthetic cross-service test exercised this helper through the real M5 and M6 handlers against a separate PostgreSQL database; the subsequent limited live deployment is described below.

## Enable collection on an isolated deployment

Load the canonical product family before enabling collection. Mount the same reviewed JSON file read-only in Orchestrator (M3), Tools (M5), and Knowledge (M6). Set the policy path independently for each service.

| Service | Configuration |
| --- | --- |
| M3 | `DISCUSSION_COLLECTION_ENABLED=1`, `DISCUSSION_POLICY`, `KB_API_URL=http://kb:8000`, and `KB_DISCUSSION_TOKEN` |
| M5 | `TOOLS_DISCUSSION_ALLOWLIST` |
| M6 | `KB_DISCUSSION_POLICY` and the same `KB_DISCUSSION_TOKEN` as M3 |
| UI | Build with `VITE_DISCUSSION_COLLECTION=1` to display the scheduling option. |

Use a dedicated secret for the M6 write token. On Kubernetes, apply [the optional M3-to-M6 network policy](../../k8s/validation/discussion-policy.yaml) after configuring the services. A user must still approve the exact plan in the browser before any requests run.

## Irtaza's Phase 7 live measurement, 2026-12-06

In the isolated browser stack, Codex acting on Irtaza's authorization approved the exact four-link M3 plan in run `1800617426b844ab81d5188f00584e06`. M5 made three GitHub issue requests and one HN comment request: five pages, four steps, no retries, $0.00 hosted spend. M6 indexed four genuine citations: `ev_b44635e8bdbc79dcda1a951090372044` (#1040), `ev_f771a4de2af4fc94c8bde73e7bdf8d2f` (#722), `ev_43dc705f3c18f368132a9ef6531a6607` (#905), and `ev_a42d2d8ad1dd95e306706ee2f45d6172` (HN #47786264). All map to canonical card `card_8d750dba58fc6713d6a549cb5b45d70e` and the product's same origin `origin_7e7dae17c940f2765914e2b7b018a636`. All have published dates; the HN item has no updated date. The evidence references are not independent customers.

A separate real browser run `412805bcdbe046f294745d82d2b8e296` declined the displayed plan and continued to a verdict without an M5/M6 collection step. The opt-in browser tests are in `services/ui/tests/discussion-live.spec.js`; their approved test performs external reads and must not be run without authorization. M6 resolved all four citation IDs; keyword queries `General Availability`, `appointment scheduling`, and `urgent booking` returned collected GitHub citations under the canonical card.

| Measured value | Before | After |
| --- | --- | --- |
| Index revision | `ef760286-c067-4c8a-b448-bb3f02b75711:1` | `ef760286-c067-4c8a-b448-bb3f02b75711:2` |
| Canonical cards referenced by product source records | 2,180 | 2,180 |
| Product source records | 2,491 | 2,491 |
| Stored card rows including aliases | 2,186 | 2,186 |
| Discussion records | 0 | 4 |
| M7 planning niche assigned cards | 291 | 291 |
| M7 supported pains / candidate gaps | 0 / 0 | 0 / 0 |

The M7 refresh (`p7-discussion-refresh-20261206`, analysis `analysis_22635d8940fd49c0592cc9b2c0c3dbea`) used the revised live corpus. Both snapshots had 1,639 assigned cards, 541 unassigned, 64 ambiguous, 79 overlaps and 14 niches classified insufficient evidence; the planning trend and gaps also remained insufficient. The report's as-of date is 2026-12-05 UTC. These values do not assert that no later evidence could change the analysis.

A fixed-cohort call to the real M11 service used actual M6 citations and synthetic abstentions, not manufactured scores. Before: one product citation, one origin, one platform, evidence gate failed. After: the product citation plus four discussions, one origin across GitHub and HN, evidence gate still failed. Both verdicts were `INSUFFICIENT_EVIDENCE`. This proves the extra affiliated observations did not create independent sources in this cohort; human judgments and hosted comparison remain pending.

Six source-only derivative service images were built from previously verified base images, scanned with the cached Trivy database (zero CRITICAL findings), published to the local registry and manually deployed for this live verification. A direct full tools-image rebuild failed because the configured package index did not supply `pydantic-core==2.50.5`; these overlays are not a new successful Jenkins delivery build. The UI approval feature was enabled only in the isolated browser deployment.
