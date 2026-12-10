# Progress

## Environment and research

Windows 11 Home build 26300. Intel Core i5-13450HX, 10 cores and 16 logical processors. Approximately 16 GiB RAM and 24 GiB free storage. NVIDIA RTX 5050 Laptop GPU with 8151 MiB VRAM, plus Intel integrated graphics. Python 3.12.10, Git 2.56.1, GitHub CLI authenticated, Codex-bundled Node 24.22.3, pnpm and uv available. npm absent from PATH. WSL is uninstalled. Docker and Ollama are unavailable on PATH. No Git author identity is configured. No system software was installed. Prior art and the testable differentiator are recorded in RESEARCH.md.

## Verified implementation

Local ingestion copies only committed Git metadata and object data into a managed bare repository. The source-fingerprint test covers staged, unstaged and untracked content and every regular file inside .git. Public HTTPS ingestion was also exercised against pallets/itsdangerous at 672971d66a2ef9f85151e53283113f33d642dabd (15 parsed Python files).

Tests cover timeline order, commit-scoped AST definitions and import edges, absence of future evidence, cited retrieval, successful omission replay, conflict paths, source preservation after replay, sandbox packaging, disabled execution, and API integration. The final local suite passed 10 tests and skipped the Linux Docker integration test. Ruff passed. Edge browser automation imported the registered fixture into the view, inspected a dependency, retrieved evidence and reconstructed history. The screenshot is in docs/workspace.png.

Replay uses git merge-tree with the original parent explicitly named as the merge base, then commit-tree in a disposable bare repository. This keeps checkout filters and imported files out of the host working tree. The dependency explorer uses bundled HTML/CSS/JavaScript. The default answer generator extracts observed facts with citations. The optional embedding backend requires Ollama. No imported code ran on this host.

## Pending and next verification

Run the CI Docker integration test on Linux with the base image present. It expects the baseline to pass and the alternative to fail on the same controlled regression suite. This comparison has not yet run here. Probe Ollama embeddings, measure vector-only against graph-assisted retrieval on labeled questions, and validate Docker Compose deployment. Expand snapshot coverage, import resolution, redaction and resource controls before broader use. GitHub metadata enrichment, additional historical interventions and the advanced analysis modules remain pending. No remote repository was created.

## Runtime verification · 2026-12-10

### Docker pricing experiment

With CODEDNA_ENABLE_TESTS=1, the application reconstructed the alternative from invoice-ledger head 8384267f4c43f9fe8e81b58ff505c495485be30e, omitting pricing fix 80e39bf5b248df5758e7ee350eb22f9f18bb6f9c. The paired runner returned Unavailable. No test pass, failure or timing was observed. Windows reported WSL uninstalled. Docker CLI, Docker Desktop and the engine service were absent.

### Docker Compose deployment

Verified the downloaded standalone Compose v5.8.1 CLI against its published SHA-256 digest. Configuration validation passed. A real isolated-project up --build --detach attempt exited 1 while connecting to the missing docker_engine named pipe. Image build, startup and HTTP checks remain pending. After WSL 2 and Docker Desktop are available, check port 8765 for the existing native service before retrying deployment.

### Ollama semantic search

Installed Ollama 0.40.21 for the current Windows user, then pulled all-minilm:latest (45 MB, ID 1b226e2802db). The live API integration test passed in 58.94 seconds including fixture creation and model startup. For the paraphrase “Which revision fixed the amount charged for one product?”, the pricing-fix commit 65715d0002aee6be8b2dde59bf2e6c95b7880b0b ranked first in both embedding-only and hybrid mode. Querying the earliest revision returned only evidence from that revision. Ollama reported 100% GPU placement. This is one labeled question and cannot establish a retrieval quality advantage. Reproduce with CODEDNA_OLLAMA=1 and uv run python -m pytest -qs tests/test_ollama.py. Enable that variable in the API server environment to use semantic retrieval there.

The integration test uncovered an incorrect fixture lookup also present in the Docker test. Both checks now pass the repository ID to the API or registry. The Docker runtime outcome still needs measurement. Next action requires the owner to enable WSL in elevated PowerShell and start Docker Desktop using Linux containers.

## Docker verification completed

Linux Docker Engine 29.10.1 and Compose v5.8.1 were reachable from the per-user Docker Desktop installation. The Windows-hosted CodeDNA runner executed invoice-ledger's baseline test suite in separate restricted Linux containers. Both runs used python:3.12-slim image sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 and suite commit 8384267f4c43f9fe8e81b58ff505c495485be30e.

| Version | Observed result | Wall time including container lifecycle |
| --- | --- | --- |
| Original head 8384267f4c43f9fe8e81b58ff505c495485be30e | Passed | 0.875 s |
| Omit fix 80e39bf5b248df5758e7ee350eb22f9f18bb6f9c, resulting tree 766fbe50bd1262106acc27e21fc7b75472b858e3 | Failed | 0.828 s |

The fixture checks that a single item priced at 1 totals 1. The independent automated Docker integration test reproduced the expected pair (1 passed in 5.27 s).

Compose built and started project codedna-verify. Port 8765 was occupied, so CODEDNA_PORT=8766 published the container on loopback. Edge browser automation received HTTP 200, inspected invoice.py's dependency on price.py, retrieved cited evidence, and reconstructed the omission experiment. The composed dashboard remains running at http://127.0.0.1:8766. Paired execution was verified through the host runner; the web container has no Docker socket mount.
