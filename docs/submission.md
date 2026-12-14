# CodeDNA X · Project report and demonstration

**Counterfactual Software Evolution and Intelligence Engine Using Temporal Graph RAG**

Python portfolio edition 1.0.0 · December 14, 2026

## Research question

Would a downstream regression test still pass if an earlier fix had never landed? Git records the history developers chose. CodeDNA X builds a second history in temporary storage, holds the test suite fixed and records the difference. A passing experiment measures behavior for those snapshots. It cannot establish what the developers would have done in a different history.

## Two-minute demonstration

1. From the extracted folder, start **Start CodeDNA.cmd** for replay only. For measured tests, open PowerShell in that folder with Docker Desktop running in Linux mode and the local `python:3.12-slim` image available. Use the following commands instead.

   ```powershell
   $env:CODEDNA_ENABLE_TESTS = '1'
   uv run --locked --no-dev python -m codedna.launch
   ```

2. Choose **invoice-ledger** at its latest revision. In **Dependency explorer**, select **price.py**. The invoice module and regression test both import the pricing function.
3. Set **Historical revision** to **Correct the single-item pricing offset**. Only one Python file exists there. The later invoice and test files disappear from the graph.
4. Open **Experiment lab**. Keep **Omit commit** and leave **Baseline revision** at the newest commit, **Pin single-item price in a regression test**. Select **unittest** if enabled, otherwise keep **Replay only**. Run the experiment.
5. Explain why the replay fails. The original returns 1 for a single item. Omitting the correction restores the extra unit, so the same test receives 2. In replay-only mode, inspect the diff and use the recorded demonstration for measured outcomes. Download the JSON report or reopen it from **Saved experiments**.

## Method

The service pins Git objects without running imported Python. It parses definitions and imports at the selected revision. Temporal retrieval combines history, graph neighbors and lexical similarity or optional local embeddings. A GitHub issue link requires independent closure and ancestry checks. Possible moves are labeled inferred. Missing evidence stays explicit.

The experiment engine supports omission, applying a fix earlier, retaining a previous function and reversing a decision. An optional branch replay preserves two-parent merges within a bounded window. Conflict choices are reviewable. Docker runs share a suite and image with networking disabled, no host mounts and resource limits. See the [architecture](../ARCHITECTURE.md) and [security model](../SECURITY.md).

## Evidence from Click

Tracing `ProgressBar.render_finish` identified [issue #3571](https://github.com/pallets/click/issues/3571) and [PR #3769](https://github.com/pallets/click/pull/3769). The experiment omitted merge `150d1071d69c5cdad7de78590013ffe56cf9e3bb` at baseline `f36d58bbd7f188178de2d4fe1d0292c510375ca7`. The replay reused a reviewed changelog resolution. The baseline test suite stayed fixed so the regression tests survived removal of the fix.

| Snapshot | Passed | Failed | Skipped | Errors | Seconds |
|---|---:|---:|---:|---:|---:|
| Original | 1,971 | 0 | 25 | 0 | 6.562 |
| Replay | 1,965 | 6 | 25 | 0 | 6.282 |

All six failures concern the progress bar's final position. The measured times are single runs. [Machine-readable results](click-results.json) · [Reproduction](click-reproduction.md) · [ItsDangerous investigation](itsdangerous-issue-150-investigation.md)

![Click paired test report](click-paired-tests.png)

## Evaluation and limits

The Click and ItsDangerous benchmark passed 24 labeled questions and checked 31 citation chains. It used an empty experiment registry, so every question required abstention on paired outcomes. A separate [confirmation set](heldout-evaluation.md) met six of nine labels. Missing closure evidence and revision cutoffs mattered. These scores measure the selected cases only.

The application runs locally for one operator and analyzes Python. Static imports can miss dynamic behavior. Changed historical conflict inputs and merges with more than two parents can stop reconstruction. Risk is a heuristic ranking. The [511-file study](prospective-risk-study.md) closes January 11, 2027. No future prediction accuracy is claimed.

[Prior art](../RESEARCH.md) · [Verification history](../PROGRESS.md) · [Presentation and interview notes](portfolio.md)
