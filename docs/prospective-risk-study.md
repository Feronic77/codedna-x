# Prospective change-risk study

Compare CodeDNA X's existing change-risk score and a churn-only baseline on Black, Packaging, and attrs. The score weights and churn definition are frozen for this study. The capture stores both rank intervals for each indexed production file and pins the model commit and upstream revision. [Capture script](../evaluation/risk_snapshot.py)

## Scoring plan

- Use the 30-day UTC window recorded in the snapshot. At the end, inspect the first-parent history after each pinned head. Include fixes merged inside the window and verify each PR and merge commit through GitHub and the local Git diff.
- Label a fix when the repository's public issue or PR describes corrected software behavior. Review the issue or PR without consulting the frozen file rankings. Record the issue or PR link and every changed production Python path in its first-parent diff. Keep documentation, infrastructure, and test-only changes outside the target set.
- Count a file once per repository if one or more eligible fixes touched it. Score files from the frozen roster. List changed paths that were added later, renamed, or absent from that roster separately when their identity cannot be established by exact path.
- Compare the two tied-rank midpoints for each target. Report wins, ties, and losses per repository and across repositories. Include the number of eligible fixes, the roster sizes, and any excluded cases. A window with zero verified targets yields no ranking comparison.

The original capture stays in the ignored workspace state. The SHA-256 recorded with the study identifies that snapshot. A later rerun can reproduce rankings from the pinned revisions and model commit. The comparison measures the ordering of verified targets, while unlabeled files remain of unknown defect status.

## First registered window

The window opens at `2026-12-12T04:48:52.483466Z` and closes at `2027-01-11T04:48:52.483466Z`. The frozen model commit is `4c5717196836fc5bd6d7b0a0d4c6f9729d62b1c5`.

| Repository | Pinned head | Indexed production files |
| --- | --- | ---: |
| Black | `6afc958c2591bde57e9ff1c10896e8e2ff5b0dd1` | 433 |
| Packaging | `08c75d0881f9190add04c162b930c27b0fd759a3` | 46 |
| attrs | `d58e3a2c63cb392ffae9503ba49f547a3033a403` | 32 |

The local artifact is `.codedna/risk-prospective-2026-12-12.json`. Its SHA-256 is `077e6a4c48fe1ddb938222ea0114999d07b0cfabbf3fec1567f943ecff173a69`. The window is open and outcomes are pending.

## Produce the final comparison

After the window closes, record each repository's observed default-branch head and UTC observation time. Review the PRs and write an independent JSON file under `.codedna/`. Use the repository slug as the top-level key. Each entry has a full Git SHA in `head`, a timezone-aware timestamp in `observed_at`, a `fixes` array of objects with `pr` and `paths`, and an optional `excluded` array with `pr` and `reason`. Include every frozen repository, using an empty list when no verified fixes are eligible.

```powershell
uv run python -m evaluation.risk_followup .codedna/risk-prospective-2026-12-12.json .codedna/risk-followup-labels.json .codedna/risk-followup-report.json --sha256 077e6a4c48fe1ddb938222ea0114999d07b0cfabbf3fec1567f943ecff173a69
```

The scorer validates the original snapshot checksum before reading outcome labels. It refuses to score an open window. It confirms reviewed first-parent history with Git, verifies each labeled PR's merge SHA and timestamp through GitHub, and checks the labeled paths against the merge diff. The report preserves both input checksums, deduplicates target paths, lists paths outside the frozen roster, and reports rank wins, ties, and losses. Selection of eligible fixes and complete path labeling are part of the independent review. The scorer verifies the supplied labels.
