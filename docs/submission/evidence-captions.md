# Screenshot and evidence capture index

No screenshots are claimed here unless a file is linked. Capture from the preserved original system or GitHub, remove secrets and personal information, and record timestamp, commit and run identity. Keep screenshots outside the ten-page report limit.

| Required capture and one-line caption | Status / source to capture |
| --- | --- |
| Protected main and required checks: ?Main requires reviewed, passing pull requests.? | Pending verification of actual settings; GitHub branch protection. |
| Conflict exercise: ?The isolated exercise shows the intended conflict and its resolution.? | PR #24; coordinate with Nafay, do not merge demonstration code into application. |
| GitHub Actions pass and deliberate failure: ?The checks pass on the application PR and fail on the deliberate exercise.? | PR #26's final head had 24 successful checks and a separate cancelled SonarCloud analysis; PR #25 has a deliberate failure. Capture actual job pages. |
| Jenkins pass/fail: ?Build 8 delivered; controlled build 9 stopped at the verdict gate.? | Preserved Jenkins records, controller currently stopped. |
| Pods, rollout and rollback: ?The deployment recovered the prior image after the controlled bad rollout.? | Preserved Jenkins/cluster logs; obtain actual screenshot when needed. |
| NetworkPolicy: ?M5 could reach its allowed endpoint while a non-M5 pod was denied.? | `docs/phase7-progress.md` and archived logs; screenshot pending. |
| Profile, Discover, verdict, Challenge, what-if v2, insufficient evidence | Nafay to capture each current shared integration UI. |
| Trace, dashboard, drift | Capture a real run and `data/evaluation/runs/phase6/live-drift.json`; distinguish old snapshots. |
| Retrieval and model comparison | Capture actual retrieval and the completed 60-case synthetic base/tuned/hosted comparison in `docs/model-evaluation.md`. Irtaza-only pooled retrieval metrics are preliminary and AI-assisted; the joint study remains pending. Hosted and local inputs differ because M5 filters some fields; Free-plan status was confirmed by Irtaza. |
| Discussion approval and affiliation | Browser run `1800617426b844ab81d5188f00584e06`; screenshot pending, see `docs/discussion-evidence/README.md`. |

No screenshots were invented or recreated for this index.

The in-app browser host was unavailable during the post-merge check, so no screenshot files were produced by that attempt. [GitHub evidence links](github-evidence.md) identify the actual records to capture; links and API summaries are not substitutes for the required screenshots.
