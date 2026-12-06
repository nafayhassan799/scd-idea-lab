# Final submission requirements and evidence

Checked against `Project.pdf` sections 1–6, `Project_Guide.pdf` sections 2–12, and both student distribution documents on 2026-12-06. The named PDFs are local submission inputs and are not committed. A checked item below means only the described evidence exists; it does not imply the complete academic submission is ready.

## Integration and repository

| Requirement | Current evidence and remaining action |
| --- | --- |
| Shared integration and PR review | PR [#23](https://github.com/nafayhassan799/scd-idea-lab/pull/23) merged at `34ae515`; PR [#26](https://github.com/nafayhassan799/scd-idea-lab/pull/26) merged at `07ff5fe`. The final PR #26 head had 24 successful GitHub checks and one cancelled SonarCloud analysis; the cancelled analysis is not counted as a passing job. Teammate draft [PR #27](https://github.com/nafayhassan799/scd-idea-lab/pull/27) contains an earlier audit integration plus a prompt punctuation fix; at inspection it had 24 successful checks and a separate cancelled analysis. The separate post-merge submission branch contains the audit work and has not been merged to main. |
| Protected main, one peer approval and required checks | **Unverified.** The authenticated branch-protection endpoint returned 404 and the branch-rules endpoint returned an empty list; these responses do not establish that protection is absent or correctly configured. A repository administrator must verify actual settings and capture evidence. |
| Intentional conflict and failure exercises | [PR #24](https://github.com/nafayhassan799/scd-idea-lab/pull/24) remains an open draft whose current state is mergeable; retain evidence of the actual prior conflict and its resolution. [PR #25](https://github.com/nafayhassan799/scd-idea-lab/pull/25) remains a draft with two failed and 20 successful checks when inspected. Exact job links are in [GitHub evidence](github-evidence.md). Capture actual screenshots; do not merge exercise code into the application. |
| Repository artifacts and reproducibility | Source, Dockerfiles, workflows, Jenkinsfile, manifests, rubrics and existing synthetic model data are present. [Reproducibility](reproducibility.md) and the root README require final review against the delivered revision. Corpus-derived training data and independent access to model artifacts are still outstanding. |
| AI usage, decision records and signed contributions | [AI log](../ai-usage.md) exists and `docs/decisions/` contains eight records. Both students must check actual authorship, hours and sign the contribution table; do not invent signatures. |

## Product scenarios and modules

The system's CI and isolated historical runs are useful evidence, but they do not by themselves establish a current-head demonstration of every U1–U10 scenario. Record the exact revision and preserve actual screenshots.

| Project.pdf §2 | Status / evidence to complete |
| --- | --- |
| U1 profile and login | Implemented paths and tests exist; capture an actual profile/login demonstration on the agreed final deployment. |
| U2 Discover | Capture ranked idea/niche results and explain their citations and verdicts. |
| U3 live agents | Capture the live agent, tool and spend view. |
| U4 approval | Approval integration and a prior real discussion-collection run were demonstrated; capture the prompt and decision on the agreed deployment. |
| U5 Validate and clarification | Capture the idea submission, necessary clarification and final card. |
| U6 verdict card | Capture the six scores or abstentions, citations, gates, weights, confidence and stability. |
| U7 what-if and version 2 | Capture a proposed change and the resulting version; ensure the actual engine recalculates. |
| U8 Challenge | Capture the challenge and evidence-backed critic decision. |
| U9 comparison and history | Capture the two-idea six-dimension comparison and saved versions. |
| U10 insufficient evidence | Capture the actual card naming missing evidence without guessing. |

Modules M1–M14, interfaces, health/readiness and Kubernetes objects are represented by the merged source and its CI checks. The 24 passing PR checks are not proof that every module is running on the final deployment. See [evidence captions](evidence-captions.md), [phase 7 progress](../phase7-progress.md), and [native M10 evidence](../m10-native-resource-evidence.md).

## Data, scoring and evaluation

| Requirement | Status / evidence to complete |
| --- | --- |
| Three permitted public sources; 1,500+ deduplicated M6 cards; repeatable ingestion | The preserved snapshot hashes to `bbe346224cf145c310604f0d515cc6cb0620355aed4b7ca9b5f9d0a36e7bd650`. A recorded import reported 2,180 referenced cards, 2,491 source records and 2,537 chunks; report that revision and separately document source coverage, access policies and any extra unreferenced rows. |
| Hybrid retrieval and at least 20 handwritten queries | A synthetic 20-query retrieval gate exists. Irtaza's ten queries and 30 saved mode responses use revision `da2b671c-4092-4933-8e41-1057d14847b2:1`. Preliminary Irtaza-only nDCG@5 is 0.281510 keyword, 0.552363 vector and 0.433604 hybrid, based on user-confirmed AI-assisted snippet grades and a pooled reference. Obtain Nafay's query set and grades, reconcile provenance and calculate the joint results; these are not independent blinded grades and the synthetic gate is not the human study. |
| M7 analytics and independent evidence | A recorded issue #18 collection had four discussion observations attributed to one project-affiliated origin; no extra canonical products were counted. Preserve the insufficient-evidence and independence gates. Do not treat cross-platform mirrors or unverified author affiliation as independent sources. |
| Six versioned scoring rubrics | Rubrics and 0–5 anchors are present in `rubrics/m9`. Review worked examples and current contract alignment before final report. |
| 300+ knowledge-base-derived training examples, 60 hand checks, family-disjoint splits | **Not complete.** Irtaza's local working set has 74 unreviewed candidates over 56 families, 12 abstentions and no score 5. It has 53 evidence IDs; 72 of 74 records cite one claimed origin, 24 include evidence without a publication date, and 12 zero-differentiation cases warrant clone/negative-control review. Origin identifiers are not proof of independence. The separate Nafay set contains 150 unreviewed synthetic examples, not corpus-derived examples. Confirm whether Codex/template provenance satisfies the guide's hosted-drafting language. Do not train until source quality, label adjudication, coverage and idea-family leakage gates pass. |
| 60 student-supplied held-out scoring checks | A separately stored file with 30 per student passed assignment, schema and citation-ID validation and matched SHA-256 `bbb14a482d7699e2fd45e42b3fc52ef3142adf52bf2785ad650a478b5913029f`. Source-file preparation outside the conversation was not independently established. The 60 checks concern synthetic held-out cases, not verified real-corpus cases, and remain private and outside training. Twelve cases were previously used in a disclosed regression benchmark. |
| Base, tuned and hosted comparison | Base and selected adapter completed the 60-case CUDA paired run. Nafay supplied a CPU float16 replication, whose raw outputs were revalidated. A Groq hosted model completed the same 60 synthetic cases: 60/60 contract-valid, MAE 0.4375 on 48 scored pairs and 47/48 within one. M5 privacy filtering changed hosted prompt contents; local execution conditions also differ. Zero accounting relies on the user's Free-plan confirmation, not a provider billing receipt. See [model evaluation](../model-evaluation.md); citation-ID agreement is not semantic support verification. |
| Model artifact and runtime | Selected adapter SHA-256 is `63f44df27a93e5dcb1f4bae21ebf1f9f2a67fb361fbeced83db65ecd7dcf5c21`; its private ZIP was verified and made available to the teammate. The historic browser run used a temporary native CUDA bridge; the container CPU attempt timed out. Marker-accessible artifact storage, integrated production fallback and current deployment evidence need explicit verification. Deterministic scoring remains default. |
| Verdict reference, tuning, false-GO and confusion matrices | Both students supplied 18 individual decisions; a private comparison recorded 15 original matches. Both confirmed t05 NO-GO and t06 and f08 PIVOT for the original scopes. Nafay proposed separate 20-hour and 22-hour pilots, but their task breakdowns and assumptions remain to be agreed. Original decisions and separate references are preserved. The unchanged M11 baseline agrees on 5/6 tuning cases and 11/12 final cases, with 0/2 and 0/4 false GO on reference NO-GO respectively; judgments' original preparation is not independently verified. The final partition was measured before any new tuning and is therefore disclosed rather than claimed untouched. Any tuning and after matrices remain pending. |
| AgenticOps / drift / replay | A historical nightly live-corpus capture and behavior fixtures exist. They are not a completed human-reference verdict evaluation. Preserve actual trace, dashboard, drift and job evidence and record revision and dates. |

## Delivery, screenshots and reporting

| Requirement | Status / evidence to complete |
| --- | --- |
| Jenkins build, push, deploy, stop-on-failure, rollback and nightly | Delivery build 8, controlled failure build 9, a separate rollout rollback and nightly build 3 are historic observations at their recorded commits. Later M10 and discussion images were manually built/deployed and must not be called Jenkins build-8 artifacts. Final-main delivery was not rerun; do not imply it was. |
| Image scans | Archived PR #26 tools-image scans are documented in [the 54-finding review](tools-vulnerability-review.md). An Ubuntu tools-image scan recorded 0 HIGH and 0 CRITICAL for that image and run, not all project images or current deployments. PR CI checks are not a substitute for an archived final-head scan report for every deployed image. |
| Kubernetes and network policy | Historical rollout, rollback and cross-service network-policy results exist for the recorded cluster and images. The final report needs verified measurements for CPU/memory requests and limits and actual screenshots; avoid claiming that a local CUDA bridge was GPU execution inside the model image. |
| Screenshot appendix with one-line captions | **Pending actual files.** Required: branch protection and PR checks; conflict PR; successful and failing GitHub Actions; successful and failing Jenkins; pods; rollout and rollback; NetworkPolicy; profile, Discover, verdict, Challenge, what-if v2 and insufficient evidence; trace, dashboard and drift; retrieval and model comparison. See [capture index](evidence-captions.md). Exclude screenshots from the ten-page report limit. |
| Report: at most ten pages excluding screenshots | [Irtaza's sections](report-irtaza-draft.md) contain recorded results and limitations. Jointly assemble architecture, changes, modules, worked verdict, before/after confusion matrices, retrieval, model comparison and failure case, AgenticOps, platform/resource measurements and next steps. Missing joint retrieval and verdict results must remain marked pending, not fabricated. |
| Submission | Repository access for markers, final PDF, screenshot appendix, AI-usage log, at least three decision records and a signed contribution table must be checked before submission through GCR. |

## External or shared dependencies

- **Nafay / shared M6:** the read-only 12-search/12-lookup request was run and its export passed hash, revision, schema and pinned-snapshot checks. Nafay's 60-case CPU paired-model output was received and verified. His full retrieval judgments, the task breakdowns for the separate proposed t06 and f08 pilots, and decisions on the similarity flags remain shared inputs. Both students agreed on verdicts for the original scopes. Further independent evidence is still needed for many claims.
- **Both students:** adjudicate evidence and labels, reconcile verdicts and ideas, review screenshots and report, and sign the contribution table. The assistant must not manufacture these decisions.
- **Repository administrator:** verify and, if necessary, configure required branch protection and reviewer access; capture proof of actual settings.
- **Irtaza's authorization:** GroqCloud Free tier was authorized with a strict $0 cap; paid use is not authorized. Irtaza confirmed the account is Free and replaced the exposed key. The in-process M5 comparison completed using an account-visible model; zero ledger accounting depends on the user's Free-plan confirmation, not a verified provider bill. Explicit authorization is required before any public release of model weights or publication of private review material.
- **Model evaluation / platform:** retrieve real artifacts and marker-accessible model handoff. Reuse historical Jenkins and network-policy evidence; do not repeat prior demonstrations unless needed to fill a specific evidence gap.
