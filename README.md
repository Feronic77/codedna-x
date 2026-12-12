# CodeDNA X

Explore historical Python dependency graphs and investigate what happens when a commit is omitted. Each comparison pins its baseline to an immutable Git commit. A reconstructed tree can exist even when its tests cannot run.

## Run locally

Use Git 2.50 or newer, Python 3.12+ and uv. From the project directory:

```powershell
uv sync --locked
uv run python -m codedna.demo
uv run uvicorn codedna.app:app --host 127.0.0.1 --port 8765
```

Open [the dashboard](http://127.0.0.1:8765) or [the interactive API reference](http://127.0.0.1:8765/docs). Choose invoice-ledger, select “Correct the single-item pricing offset” in the timeline and reconstruct history. Inspect the changed paths, replayed commit mapping and graph snapshots. To explore a different repository, enter its public GitHub HTTPS URL or absolute local working-tree path. The import pins committed data and excludes working-tree edits, Git hooks and credentials.

Git objects → historical AST graph → cited retrieval → omission replay → paired test report.

The default retriever uses CPU lexical cosine and graph neighbors. For neural vector retrieval, run Ollama locally, pull all-minilm, and set CODEDNA_OLLAMA=1 in the service environment. Answers list extracted evidence. Each commit message is the author's recorded text. Inferred developer motivation requires separate corroboration.

For the invoice demo, enable paired unittest runs with a local Linux Docker engine, the python:3.12-slim image and CODEDNA_ENABLE_TESTS=1 in the server environment. For upstream pytest suites, build an image with their dependencies. The [Click walkthrough](docs/click-reproduction.md) includes the image builds, GitHub authentication prerequisite, dashboard steps and measured results.

## Investigate a real regression

Ask “Trace ProgressBar.render_finish to paired test results” on the pinned Click revision in the walkthrough. CodeDNA X follows the function to the issue, closing PR and Git merge. Removing that merge and running the same upstream suite on both snapshots tests whether the recorded behavior survives.

![Paired pytest outcomes in the Click experiment dashboard](docs/click-paired-tests.png)

## Verify

```powershell
uv run python -m pytest -q
uv run ruff check
```

## Scope

Single-user loopback deployment. Standard SHA-1 repositories, first-parent timeline (200 revisions), up to 500 parsed Python files per snapshot, statically resolvable module imports. Replay supports linear and first-parent omission, applying a fix earlier, retaining an earlier function body and reversing a selected decision. The alternative tree and replay mapping are reported before the temporary object store is removed. The dashboard exposes GitHub issue and PR evidence, conflict resolution, saved JSON reports, static debt signals and explainable risk scores. Full merge-DAG reconstruction, measured coverage and risk calibration remain open. Remote imports have a Git timeout and require operator supervision for disk usage.

See [architecture](ARCHITECTURE.md), [research](RESEARCH.md), [security](SECURITY.md) and [verification status](PROGRESS.md).

[Contributing](CONTRIBUTING.md) · [Portfolio and interview materials](docs/portfolio.md)

![Repository workspace captured during the browser test](docs/workspace.png)
