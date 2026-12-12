# CodeDNA X v0.1.0

CodeDNA X is a local workbench for tracing how Python repositories evolved and testing alternative versions of their history. It connects Git revisions, Python source, and GitHub issue and pull request evidence with test results from isolated Docker runs.

## The Click investigation

Starting from `ProgressBar.render_finish`, CodeDNA X traced Click issue #3571 to its closing PR #3769 and merge commit. The experiment omitted the merge, resolved the downstream changelog conflict, and reused that resolution two merges later. At that later revision, the same upstream pytest suite ran against both snapshots.

| Snapshot | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Original | 1,971 | 0 | 25 |
| Replay with the fix omitted | 1,965 | 6 | 25 |

All six failures checked whether the progress bar reached its final position. The report records the pinned commits, suite, and runner image. [Walkthrough and screenshots](https://github.com/Feronic77/codedna-x/blob/main/docs/click-reproduction.md) · [Structured results](https://github.com/Feronic77/codedna-x/blob/main/docs/click-results.json)

## Included

- GitHub and local repository import, historical Python dependency views, and cited Q&A. The evidence trace can start with a function and follow its history to a verified merge and saved experiment.
- Four Git interventions covering commit omission, earlier fix application, retention of an earlier function body, and reversal of a selected historical change.
- Guided three-way conflict editing, diff previews, saved resolutions, paired test execution, and downloadable experiment reports.
- Architecture traces and explainable static signals for debt and change risk.

## Getting started

The built-in invoice demo runs locally with Git, Python, and uv. Use a Linux Docker engine for paired test execution, GitHub CLI authentication for issue closure traces, and Ollama for optional vector search. [Setup and demo](https://github.com/Feronic77/codedna-x#run-locally)

This release targets one operator on loopback and Python repositories. Replay follows first-parent history. Risk scores are heuristics, and test reports do not measure coverage. [Security model](https://github.com/Feronic77/codedna-x/blob/main/SECURITY.md)
