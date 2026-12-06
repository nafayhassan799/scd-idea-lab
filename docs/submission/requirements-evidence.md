# Phase 8 requirements-to-evidence checklist

> Historical snapshot: this file contains earlier PR and evaluation statuses. The maintained post-merge checklist is [final-requirements-checklist.md](final-requirements-checklist.md).

Status as of 2026-12-06. Completed observations identify the exact snapshot; they do not imply that a later integrated branch has been delivered or academically evaluated. Source documents: repository-root `Project.pdf` (sections 1?6) and `Project_Guide.pdf` (sections 1?12), plus both student distribution documents.

| Requirement | Status | Evidence / remaining action |
| --- | --- | --- |
| Two contributors, branches, PRs and cross-review | Partial | Git and PR history; both students verify roles and sign the contribution table. PR #21 is ready; shared integration PR needs review. |
| All ten user scenarios U1?U10 | Partial | Existing integration tests and Nafay?s documentation; capture and jointly review each current-head demonstration, especially Discover, Challenge, what-if and history. |
| Controlled collection from >=3 sources and >=1,500 deduplicated cards | Observed, review required | `docs/phase7-progress.md`: 2,180 referenced cards, 2,491 source records, 2,537 chunks, six extra unreferenced card rows; confirm source coverage and access terms in the preserved corpus. |
| M6 hybrid retrieval and 20 handwritten queries | Technical fixture passed; human work pending | Synthetic 20-query nDCG@5 keyword .90, vector .99, hybrid .96 with citation integrity 1.00; these are not independent student judgments. Each student must write and judge 10 real queries. |
| M7 trends and issue #18 | Observed on isolated deployment | `docs/discussion-evidence/README.md`: four affiliated observations, same origin; 291 planning cards and no supported pains/gaps. New merged source needs CI and shared-branch deployment. |
| M9 six evidenced scores or abstentions; deterministic M11 gates | Technical checks and limited live observation | `docs/phase7-progress.md`, `docs/m10-native-resource-evidence.md`, scorer and verdict tests; one real feasibility score, overall insufficient evidence. All scenarios still need final shared integration verification. |
| M10 1B?3B LoRA/QLoRA, >=300 examples and >=60 human checks | Partial | `docs/model-training.md`, `docs/model-dataset.md`: 420 AI-assisted synthetic candidates, 300 train rows, zero human checks; selected adapter saw 150 examples. This does not establish the Guide?s corpus-derived or human-check minimum. Two students must contribute and verify their data independently. |
| Base/tuned/hosted comparison on human-checked cases | Pending | Compact synthetic results exist, not an academic comparison; 60 independent checks and authorized hosted provider/budget are outstanding. |
| Independent verdict reference and before/after confusion matrices | Pending | Separate student worksheets under `evaluation/`; do not invent labels or infer matrices from fixtures. |
| AgenticOps, evaluation and drift | Partly observed | `docs/phase7-progress.md`, `docs/evaluation-api.md`, stored drift results. Nightly build 3 was a live corpus capture plus fixture gates, not human-labelled evaluation. Verify current integration dashboard/replay and preserve trace screenshots. |
| Jenkins build/tag/scan/push/deploy, failure, rollback and nightly | Observed for specific revisions | Build 8 passed at `1adb639`; build 9 deliberately failed; separate rollout rollback and nightly build 3 observed. Later source-only derivatives were manually built/deployed, not Jenkins build 8. Current combined branch has not undergone delivery. |
| Direct tools Docker build and scan | Pending current branch | Public PyPI provides pinned pydantic-core; the Dockerfile selects it with an overridable index. Hosted PR #26 job 145999921987 directly built the tools image for head `90ec675` and archived a Trivy report with 0 CRITICAL and 54 HIGH findings. This is GitHub CI, not Jenkins; the final head must be rechecked. |
| Kubernetes readiness, ingress, network policy and resource measurements | Partly observed | See `docs/phase7-progress.md` and `docs/m10-native-resource-evidence.md`; verify final head and capture screenshot evidence without redoing already proven checks unnecessarily. |
| PR checks, protected main, intentional conflict and failing Actions | Partial | Inspect repository branch protection and PR #24/#25 evidence with Nafay. Exercise code stays isolated; screenshot both required demos. |
| Report <=10 pages excluding screenshots; architecture, worked verdict, matrices, limits | Draft pending | `report-irtaza-draft.md` supplies Irtaza?s sections. Nafay assembles final PDF with both students, actual labels and screenshots. |
| Screenshots, 3 decision records, AI log, signed contribution table | Partial | `evidence-captions.md`, `docs/decisions/`, `docs/ai-usage.md`; actual screenshots and signatures need collection and review. |
| Model artifact handoff | Partial | `model-handoff.md`: preserve selected adapter and verified manifests; choose permitted storage and verify access/checksums before handoff. No weights committed or uploaded by this packet. |

## Update: current PR #26 scan and review

At source head `a5fa98fddcf0462bf5d157b7367b3b530545101a`, the tools runtime uses Ubuntu 24.04 and its GitHub Actions Trivy artifact reported zero HIGH and zero CRITICAL entries. This replaces the earlier Debian tools-image snapshot for the current PR head; it is not a new Jenkins delivery or proof about other images. The full review of the earlier 54 package findings is in [tools-vulnerability-review.md](tools-vulnerability-review.md). PR #26 is open against `main`, mergeable, review required, with 24 successful checks and a cancelled SonarCloud analysis as checked on 2026-12-06. No merge was performed. Human evaluation and final report requirements above remain pending.

### Newer PR #26 head

PR #26 advanced to `6f7dbe60b8beddf2cf5925efd1a6a1dcadc63dfb` with M10 runtime dependency and offline-adapter smoke-test changes. Its newly built tools-image scan in GitHub run `47631016553` again reports zero HIGH and zero CRITICAL entries. The archived report SHA-256 is `97663a8c605103cf0b53818e6c21ff8e28be8423180a2f3f1d65dd78d22fabee` and image ID is `sha256:b2f19693e71566a6768f8060e70a18f7c1a3134b0a2b179b7c2d66a05ef9fad7`. This is a scan of the tools image, not the model image. At the time checked the model-image and browser/Postgres jobs were still running, SonarCloud was cancelled, and review remained required. No merge or new Jenkins delivery was performed.

## Real-corpus contribution preparation

Corpus-derived contribution validation requires a pinned snapshot and trusted, exact-revision M6 evidence manifest. The initial contribution remains private and unvalidated. Existing synthetic candidates have not been relabelled as real.
