# Progress

## Environment and research

Windows 11 Home build 26300. Intel Core i5-13450HX, 10 cores and 16 logical processors. Approximately 16 GiB RAM and 24 GiB free storage. NVIDIA RTX 5050 Laptop GPU with 8151 MiB VRAM, plus Intel integrated graphics. Python 3.12.10, Git 2.56.1, GitHub CLI authenticated, Codex-bundled Node 24.22.3, pnpm and uv available. npm absent from PATH. WSL is uninstalled. Docker and Ollama are unavailable on PATH. No Git author identity is configured. No system software was installed. Prior art and the testable differentiator are recorded in RESEARCH.md.

## Verified implementation

Local ingestion copies only committed Git metadata and object data into a managed bare repository. The source-fingerprint test covers staged, unstaged and untracked content and every regular file inside .git. Public HTTPS ingestion was also exercised against pallets/itsdangerous at 672971d66a2ef9f85151e53283113f33d642dabd (15 parsed Python files).

Tests cover timeline order, commit-scoped AST definitions and import edges, absence of future evidence, cited retrieval, successful omission replay, conflict paths, source preservation after replay, sandbox packaging, disabled execution, and API integration. The final local suite passed 10 tests and skipped the Linux Docker integration test. Ruff passed. Edge browser automation imported the registered fixture into the view, inspected a dependency, retrieved evidence and reconstructed history. The screenshot is in docs/workspace.png.

Replay uses git merge-tree with the original parent explicitly named as the merge base, then commit-tree in a disposable bare repository. This keeps checkout filters and imported files out of the host working tree. The dependency explorer uses bundled HTML/CSS/JavaScript. The default answer generator extracts observed facts with citations. The optional embedding backend requires Ollama. No imported code ran on this host.

## Pending and next verification

Run the CI Docker integration test on Linux with the base image present. It expects the baseline to pass and the alternative to fail on the same controlled regression suite. This comparison has not yet run here. Probe Ollama embeddings, measure vector-only against graph-assisted retrieval on labeled questions, and validate Docker Compose deployment. Expand snapshot coverage, import resolution, redaction and resource controls before broader use. GitHub metadata enrichment, additional historical interventions and the advanced analysis modules remain pending. No remote repository was created.
