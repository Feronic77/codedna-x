# CodeDNA X

**Counterfactual Software Evolution and Intelligence Engine Using Temporal Graph RAG**

**Windows portfolio build 1.0.0** · Extract the ZIP first. With Git, Python 3.12+ and uv installed, double-click **Start CodeDNA.cmd**. Keep the terminal open. First launch may download locked dependencies. The launcher picks a free local port, opens the dashboard and keeps demo data in `.codedna/showcase` by default. Press Ctrl+C in the terminal to stop.

[Two-minute walkthrough and results](docs/submission.md) · [Interview and résumé material](docs/portfolio.md) · [Architecture](ARCHITECTURE.md)

CodeDNA X traces how Python repositories evolved and tests what would happen if a historical change had landed differently. In Click, omitting the progress-bar fix brought back six regression failures. The same pytest suite had zero failures on the original snapshot. [Reproduce the Click experiment](docs/click-reproduction.md) · [Inspect the measured results](docs/click-results.json)

## Run locally

Install Git 2.50 or newer, Python 3.12 or newer, and uv. The built-in invoice demo can be replayed without Docker, Ollama, or GitHub authentication once the project is cloned.

```powershell
# From the extracted folder containing pyproject.toml
uv sync --locked
uv run python -m codedna.demo
uv run uvicorn codedna.app:app --host 127.0.0.1 --port 8765
```

1. Open the dashboard and choose **invoice-ledger**.
2. Set **Historical revision** to **Correct the single-item pricing offset**.
3. In the counterfactual laboratory, keep **Omit commit** and **Replay only**, then select **Run experiment**. The report shows the changed paths and replayed commits.

For a first-parent omission report, open **Merge history** to follow the original parent links and see which commits were omitted, replayed directly, or linked through the ancestry of a replayed merge.

To preserve branch structure, choose **Omit commit**, open **Merge and conflict options**, and select **Rebuild both branches of downstream merges**. After running the experiment, open **Merge history** to compare original and rebuilt parents. This mode handles up to 200 affected descendants. If a recorded merge differs from Git's clean automatic result, compare the original edits with the proposed changes under **Review merge edits**. Select **Apply merge edits and retry** to carry them forward in a fresh replay. [Replay rules](ARCHITECTURE.md#branch-preserving-omission)

If the historical edits conflict with the rebuilt merge, choose a version or edit each block, then select **Review resolved merge edits**. You can reopen the original conflict to try a different choice. The saved proposal requires approval before tests can run. [Try the controlled Click example](docs/click-reproduction.md#controlled-merge-edit-conflict)

If Git also reports a conflict on the original parents, the dashboard can propose the recorded resolution when the base, both parent files and the conflict drafts match. Review the input IDs and both diffs before applying it. [Matching rules](ARCHITECTURE.md#matching-a-conflict-in-the-original-history)

[Dashboard](http://127.0.0.1:8765) · [Interactive API reference](http://127.0.0.1:8765/docs)

To explore a different repository, enter its public GitHub HTTPS URL or absolute local working-tree path. Imports use committed data and bypass working-tree edits, Git hooks, and credentials.

Git objects → historical AST graph → cited retrieval → omission replay → paired test report.

The default retriever uses CPU lexical cosine and graph neighbors. For neural vector retrieval, run Ollama locally, pull all-minilm, and set CODEDNA_OLLAMA=1 in the service environment. Answers list extracted evidence. Each commit message is the author's recorded text. Inferred developer motivation requires separate corroboration.

For the invoice demo, enable paired unittest runs with a local Linux Docker engine, the python:3.12-slim image and CODEDNA_ENABLE_TESTS=1 in the server environment. For upstream pytest suites, build an image with their dependencies. The [Click walkthrough](docs/click-reproduction.md) includes the image builds, GitHub authentication prerequisite, dashboard steps and measured results.

## Investigate a real regression

Ask “Trace ProgressBar.render_finish to paired test results” on the pinned Click revision in the walkthrough. CodeDNA X follows the function to the issue, closing PR and Git merge. Removing that merge and running the same upstream suite on both snapshots tests whether the recorded behavior survives.

![Paired pytest outcomes in the Click experiment dashboard](docs/click-paired-tests.png)

For a renamed Python function, ask with its name at the selected revision. If the rename also changed one statement, the dashboard can show both definitions under **Inferred**. In this [controlled Click example](docs/click-edited-rename.png) the original issue and merge are verified. The benchmark deliberately has no paired reports, so the test question remains **Insufficient evidence**. [How the tracer decides](ARCHITECTURE.md#following-a-renamed-function)

When a method moves between classes or modules, ask with its current name. For example, use `Trace Group.invoke to paired test results` in Click. For a top-level function, include a path to disambiguate it, as in `Trace sign in signing.py to paired test results`. The tracer can follow a unique unchanged definition and labels the move **Inferred**. [Move rules and limits](ARCHITECTURE.md#following-a-function-between-classes-and-modules)

## Verify

```powershell
uv run python -m pytest -q
uv run ruff check
```

To check historical citations against public Click and ItsDangerous data, run the live benchmark with GitHub CLI signed in. It builds controlled renames, moves and copies in temporary repositories and writes 24 labeled results under the ignored data directory.

```powershell
New-Item -ItemType Directory -Force .codedna | Out-Null
uv run python -m evaluation.history_trace .codedna/history-trace.json --edited-move --edited-symbol --scope-move
```

## Scope

Single-user loopback deployment. Standard SHA-1 repositories, first-parent timeline (200 revisions), up to 500 parsed Python files per snapshot, statically resolvable module imports. Replay supports linear, first-parent and branch-preserving omission, applying a fix earlier, retaining an earlier function body and reversing a selected decision. The alternative tree and replay mapping are reported before the temporary object store is removed. The dashboard exposes GitHub issue and PR evidence, conflict resolution, saved JSON reports, static debt signals and explainable risk scores. The optional pytest image measures line coverage under `src/` in the pytest process. Reconstruction with changed historical conflict inputs, merges with more than two parents and risk calibration remain open. Remote imports have a Git timeout and require operator supervision for disk usage.

See [architecture](ARCHITECTURE.md), [research](RESEARCH.md), [security](SECURITY.md) and [verification status](PROGRESS.md).

[Contributing](CONTRIBUTING.md) · [Portfolio and interview materials](docs/portfolio.md)

![Invoice demo workspace from a fresh checkout](docs/workspace.png)
