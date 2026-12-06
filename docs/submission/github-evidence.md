# Existing GitHub evidence to capture

Read-only metadata checked on 2026-12-06. Links identify real GitHub records; they are not screenshots, proof of branch protection, or a fresh Jenkins delivery.

| Requirement | Direct record | Observed status / capture needed |
| --- | --- | --- |
| Merged integration PR | [PR #26](https://github.com/nafayhassan799/scd-idea-lab/pull/26) | Merged as `07ff5fe`; 24 check runs succeeded. A separate SonarCloud analysis was cancelled. Capture the merged PR and checks view. |
| Successful application checks | [PR checks workflow](https://github.com/nafayhassan799/scd-idea-lab/actions/runs/47631016491) and [scouting/knowledge workflow](https://github.com/nafayhassan799/scd-idea-lab/actions/runs/47631016553) | These are the actual hosted runs for the final PR head. Capture a successful job and the PR check summary. |
| Intentional Actions failure | [Backend failing job](https://github.com/nafayhassan799/scd-idea-lab/actions/runs/47551705888/job/145772658306) and [browser integration failing job](https://github.com/nafayhassan799/scd-idea-lab/actions/runs/47551705888/job/145772658238) | Both failures are associated with the isolated [PR #25](https://github.com/nafayhassan799/scd-idea-lab/pull/25). Capture the actual failure and explain that it is an academic exercise. |
| Conflict exercise | [PR #24](https://github.com/nafayhassan799/scd-idea-lab/pull/24) | The draft is currently mergeable. Its resolution commit is `96f2ed6`; find the actual conflict and resolution evidence and capture it. The present mergeable state alone is not a screenshot of a conflict. |
| Audit branch | [PR #27](https://github.com/nafayhassan799/scd-idea-lab/pull/27) | Teammate draft with an earlier audit integration and a prompt punctuation fix. Its status and final shared integration remain subject to review. |
| Main protection | [Repository branch settings](https://github.com/nafayhassan799/scd-idea-lab/settings/branches) | API protection returned 404 and the rules endpoint returned an empty list. A repository administrator must verify effective settings and capture them; neither response proves main is protected. |
| Jenkins delivery | [Delivery PR #21](https://github.com/nafayhassan799/scd-idea-lab/pull/21) | The PR remains open. Historical Jenkins build 8, failure 9 and nightly build 3 are described in the project evidence; their localhost links require the preserved Jenkins environment for capture. |

The browser access host was unavailable when capture was attempted. No screenshot files were created, and the submission screenshot checklist remains open.
