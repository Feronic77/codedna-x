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
