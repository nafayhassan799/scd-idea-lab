# Irtaza?s report sections ? working draft

For incorporation into the jointly reviewed final PDF, maximum ten pages excluding screenshots. Do not treat this draft as final approval or substitute synthetic metrics for human evaluation.

## Knowledge base and retrieval

The controlled collection layer uses the permitted Hacker News, GitHub and npm public-source paths and preserves source URLs and provenance. A replayed corpus import contained 2,180 distinct product cards referenced by 2,491 source records and 2,537 chunks; six additional unreferenced card rows were retained. These are measured counts for the documented snapshot, not present-day web counts. Search combines keyword and vector retrieval, filters and citation identity. A synthetic 20-query gate measured nDCG@5 of 0.90 keyword, 0.99 vector and 0.96 hybrid, with citation integrity 1.00. Irtaza's ten queries, mode responses and supplied judgments have been recorded; joint retrieval analysis and verification of both students' independently prepared inputs remain pending. The synthetic fixture gate is not the required human retrieval study.

For issue #18, an explicitly approved browser run collected three GitHub issues and one Hacker News comment relating to the existing Thunderbird Appointment family. The four observations map to one project-affiliated origin; the number of referenced product cards and source records did not increase. M7 retained an insufficient-evidence classification and M11?s fixed cohort failed the independence gate both before and after collection. These are real observations, not independent customer claims.

An Irtaza-only preliminary calculation on the ten saved student queries and their pooled, user-confirmed AI-assisted snippet grades gives nDCG@5 of 0.281510 keyword, 0.552363 vector and 0.433604 hybrid; P@5 is 0.50, 0.78 and 0.66 respectively. Grade 1 or above counts as relevant. The calculation matches each judgment to the saved card and evidence ID; recall uses the judged pool, not the entire corpus. These are not independently blinded grades or a joint 20-query result, and the original responses came from Nafay's shared-index run.

## Fine-tuning and scoring

We trained QLoRA adapters on a 1.5B-parameter Qwen model using versioned synthetic scoring candidates and rubrics. The 420 candidates include a 300-row training partition, 60 validation rows and 60 held-out rows; they have not established the Guide's corpus-derived dataset. The selected midpoint adapter saw 150 examples and has SHA-256 `63f44df27a93e5dcb1f4bae21ebf1f9f2a67fb361fbeced83db65ecd7dcf5c21`. Sixty student-supplied checks have since been recorded for the held-out cases, with preparation provenance outside the conversation not independently verified. In the controlled local comparison, the adapter returned 59/60 contract-valid outputs, MAE 0.8333 on 48 numeric pairs and 41/48 within one point; the base returned 0/60 strict contract-valid outputs. Twelve cases had previously been used in a disclosed regression benchmark. The hosted comparison is recorded below. See `docs/model-evaluation.md` for denominators, abstention results and limitations.

On the disclosed synthetic compact benchmark, the selected adapter produced valid contract output on 12/12 cases; six involved numeric scores, four within one point of the candidate reference, with matched MAE 1.3333 and median GPU latency 15.94 seconds. These are not human agreement measurements and cannot establish general performance. In one risk case the adapter returned 1 against a synthetic candidate reference of 4: a tuning limitation, though the base response was invalid and cannot support a numerical before/after claim for that case. A later live browser test using the selected adapter via an authenticated native CUDA bridge produced a feasibility score of 3.0, confidence 0.68, with two citations; the overall verdict remained insufficient evidence. The container CPU path timed out; deterministic scoring remains the default.

| Comparison on student-supplied checks | MAE / within 1 | Strict contract / citations | Median latency / external API cost |
| --- | --- | --- | --- |
| Base, local 4-bit CUDA | Not measurable / 0 of 48 scored references | 0 of 60 valid; fenced responses failed strict JSON parsing | 8.17 s / $0 |
| Tuned, local 4-bit CUDA | 0.8333 on 48 pairs / 41 of 48 scored references | 59 of 60 valid; 63 of 63 numeric-output citations matched reference IDs | 6.83 s / $0 |
| Base, Nafay's CPU float16 run | Not measurable / 0 of 48 scored references | 0 of 60 valid | 42.87 s / $0 |
| Tuned, Nafay's CPU float16 run | 0.9792 on 48 pairs / 37 of 48 scored references | 56 of 60 valid; 64 of 64 numeric-output citations matched reference IDs | 40.71 s / $0 |
| Groq hosted, Free plan | 0.4375 on 48 pairs / 47 of 48 scored references | 60 of 60 valid; 65 of 65 numeric-output citations matched reference IDs | 0.362 s / $0 accounted under user-confirmed Free plan |

The CPU results come from Nafay's supplied per-case artifacts, whose references, raw predictions and aggregate metrics were revalidated locally; the CPU execution was not repeated here. Both runs used the same synthetic cases, prompt, context and output-token limit. CPU float16 used a 60-second timeout, while CUDA NF4 used 45 seconds. Twelve cases had been exposed in earlier regression; review preparation is not independently verified. Matching citation IDs does not prove semantic support. Irtaza separately confirmed 30 corpus-case reviews after seeing AI suggestions; these are AI-assisted rather than independently blinded, and an approved family-disjoint corpus evaluation split remains pending.

The hosted row used `qwen/qwen3.8-27b` through the in-process M5 provider with approved scopes and verified ledger and trace records. It used the same synthetic cases but M5 omitted free-text title, summary and nonessential profile fields, so hosted inputs differed from local inputs. The $0 ledger accounting is based on Irtaza's confirmation of Groq's Free plan, not an independently checked provider bill.

The 60 checks are student-supplied, but the source-file preparation method outside the conversation was not independently verified. Twelve test cases were previously observed in the disclosed regression benchmark. Citation-ID matches do not replace a semantic evidence review. Local external API cost is zero; this does not establish hardware, electricity or hosted cost.

## AgenticOps and evaluation

Trace records carry run, actor, tool/model, version and timing context. Evaluation includes retrieval, behavior and verdict-fixture gates, and post-ingestion drift comparisons. Nightly Jenkins build 3 used the evaluation image from delivery build 8 and captured the live revision `ef760286-c067-4c8a-b448-bb3f02b75711:1`; the comparison recorded no new, removed or changed cards and no warning/critical drift. This is a corpus comparison, not a human-labelled verdict agreement result. The independently labelled evaluation, tuning and before/after confusion matrices remain pending.

## Delivery, rollback and limitations

Jenkins delivery build 8 at `1adb639` built, scanned and published eight images, checked six rollout identities, refreshed trends and ran an evaluation fixture. Controlled build 9 failed the intended verdict gate and skipped deployment. A separate rollout with a missing image was rolled back and the original digest and readiness verified. Later M10 and discussion images were separately built and manually deployed; the six discussion derivatives were scanned but were not produced by build 8. Do not describe them as Jenkins-built.

The project retains limitations: discussion observations are affiliated rather than independent; the student-supplied scoring references require provenance qualification and verdict reconciliation remains pending; and a budget-authorized hosted comparison is missing. The shared integration PR has merged, but current-head deployment evidence and screenshots require review. The tools-image evidence below describes a separate hosted CI build, not Jenkins delivery. Request/limit figures should be taken only from recorded observations, including `docs/m10-native-resource-evidence.md`, rather than estimated.

## Updated tools-image scan evidence

The earlier Debian 13 tools-image report had 54 HIGH package findings across 14 distinct CVEs and no CRITICAL findings. The current PR #26 tools runtime at `a5fa98f` uses Ubuntu 24.04; the archived GitHub-hosted Trivy artifact reported zero HIGH and zero CRITICAL entries for that image. The reports cover different images and scan times; the earlier Debian findings must not be described as individually patched solely from this comparison. The full source-level review and remaining checks are in `docs/submission/tools-vulnerability-review.md`. No fresh Jenkins delivery or new deployed-image scan is claimed.
