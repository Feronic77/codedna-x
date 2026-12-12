# Held-out repository evaluation

This benchmark uses Black, Packaging, and attrs. They were outside the previous trace benchmark and risk pilot. The labels were committed before the first scored run. They pin four first-parent windows, 11 merged fix PRs, nine distinct file targets within those windows, and 16 retrieval questions. [Frozen labels](../evaluation/heldout_labels.json)

## Reproduce

Use a local checkout with the development dependencies installed and an authenticated GitHub CLI for issue closure queries. The benchmark imports the public histories into an ignored local registry and pins every request to a labeled revision. It analyzes source and Git objects as data.

```powershell
uv run python -m evaluation.heldout .codedna/heldout-risk.json --mode risk
uv run python -m evaluation.heldout .codedna/heldout-trace.json --mode trace
uv run python -m evaluation.heldout .codedna/heldout-trace-paged.json --mode trace --follow-pages
```

To reproduce the released baseline, copy `evaluation/heldout.py` and `evaluation/heldout_labels.json` into a fresh `v0.2.0` checkout and run the first two commands. The evaluator stores run output and imported objects under `.codedna/`.

## Change-risk ranking

Each model ranks indexed production files using only evidence at the start of the window. At the end, we check which files the known fixes touched, counting each target once per window. Ranks retain ties. The comparison uses the midpoint of each tied interval.

| Window | First-parent commits | Candidate files | Targets | Heuristic wins / ties / losses |
| --- | ---: | ---: | ---: | ---: |
| Black 2024 | 35 | 256 | 3 | 2 / 0 / 1 |
| Packaging 2026 | 44 | 43 | 4 | 2 / 0 / 2 |
| attrs 2025 | 16 | 27 | 1 | 0 / 1 / 0 |
| attrs 2026 | 13 | 28 | 1 | 0 / 1 / 0 |
| **Total** | **108** | | **9** | **4 / 2 / 3** |

For Black's comment handling file, the heuristic ranked the target sixth and churn tied it across ranks 25–256. For Packaging's ranges file, churn ranked the target first and the heuristic ranked it third. These windows were selected around known fixes, and other files have no exhaustive defect labels. The results measure relative rank on this labeled set. They cannot establish defect probabilities or general predictive superiority. [Black PR #4363](https://github.com/psf/black/pull/4363) · [Packaging PR #1511](https://github.com/pypa/packaging/pull/1511)

## Repository retrieval

The evaluator checks exact labeled issue, PR, merge, and file links. It also checks whether the cited merge is reachable at the requested snapshot and the cited line exists in that tree. Historical cutoffs, missing functions, and a deliberately unrelated file provide negative controls. The empty experiment registry requires abstention about paired test outcomes on every question.

The v0.2 behavior passed 15 of 16 labels. The Black `linegen.py` question found the f-string fix but the older case-block formatting fix was beyond the initial 12 PR candidates. In the bounded file history, that fix was the 28th candidate. [Black f-string fix](https://github.com/psf/black/pull/4401) · [Black case-block fix](https://github.com/psf/black/pull/4024)

The dashboard now offers **Search more changes** for file traces. In Edge, continuing at offsets 7, 16, and 24 recovered issue #3850 while keeping issue #4350 visible and keeping the same pinned revision.

With continuation enabled, the same frozen suite passed **16 of 16** questions. Both runs abstained on missing paired test outcomes for all 16 questions. This result measures retrieval across pages when requested. The older Black fix still requires continuation.

## Independent confirmation

Nine new questions about typing-extensions and Jinja were committed as `4be9d10` before scoring. Run the same evaluator with the new labels and a separate empty report registry. [Confirmation labels](../evaluation/v03_confirmation_labels.json)

```powershell
uv run python -m evaluation.heldout .codedna/v03-confirmation-results.json --mode trace --follow-pages --labels evaluation/v03_confirmation_labels.json --state .codedna/v03-confirmation-state
```

| Repository | First page | With continuation | Abstained on paired outcomes |
| --- | ---: | ---: | ---: |
| typing-extensions | 4 / 5 | 5 / 5 | 5 / 5 |
| Jinja | 1 / 4 | 1 / 4 | 4 / 4 |
| **Total** | **5 / 9** | **6 / 9** | **9 / 9** |

The typing-extensions file trace recovered issue #556 on the second page while retaining issue #645. The two requests took 36.288 and 41.430 seconds, for 77.718 seconds of response time. This was one local run with live GitHub responses and no saved experiment reports. [Older fix](https://github.com/python/typing_extensions/pull/557) · [Later fix](https://github.com/python/typing_extensions/pull/646)

The three Jinja misses were retained. GitHub's PR metadata associated issues #2027 and #1253 with the labeled PRs, but the issues' explicit close events had no recorded PR closer. The #1253 close event and its merge were also outside the selected revision. As a result, the verified closure required by the labels was unavailable. The unrelated-file case correctly abstained and also lacked the expected partial evidence chain. [Jinja issue #2027](https://github.com/pallets/jinja/issues/2027) · [Jinja issue #1253](https://github.com/pallets/jinja/issues/1253)

### Batched PR lookups

A separate before-and-after check on all nine confirmation queries returned the same citations, choices, offsets, classifications, and label outcomes. The two file queries were then timed serially with the same pinned repositories and label definitions.

| File trace | Requests | Candidate baseline | Batched lookup |
| --- | ---: | ---: | ---: |
| typing-extensions ambiguity | 2 | 95.84 s | 18.06 s |
| Jinja utils | 1 | 72.29 s | 23.67 s |

The baseline used a clean checkout of `a6366d0`. These are single live-network measurements. An earlier comparison with concurrent checks had different timings, including a slower Jinja response. The batching reduces the number of PR lookup requests, and elapsed time still varies with network conditions and local load.
