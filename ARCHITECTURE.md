# Architecture

GitHub HTTPS clone or local Git import → managed bare object store → Git history and on-demand Python AST snapshots → hybrid retrieval → cited report.

Counterfactual runs clone the managed object store into a temporary workspace, omit one non-root commit on a linear history, and cherry-pick its descendants in order. Conflicts terminate replay and retain paths and failed commit in the report. The original imported ref remains pinned. Paired tests use the same baseline suite and image across both trees. Docker is an optional local execution dependency.

SQLite registry schema: repositories(id TEXT PRIMARY KEY, name TEXT, head TEXT). Object storage is keyed by repository ID. Commit identity and ancestry live in Git. Graph snapshot nodes have a path and symbols, and edges have source, target and import line. The commit tree provides temporal identity, including when an import disappears. Current graph snapshots and experiment reports are computed on demand. Durable reports and interval materialization can follow without changing evidence IDs.

| Method | Route | Purpose |
| --- | --- | --- |
| POST | /api/repositories | Import public GitHub HTTPS or local directory |
| GET | /api/repositories | List imports |
| GET | /api/repositories/{id}/history | Inspect pinned history |
| GET | /api/repositories/{id}/graph | Compute graph at a selected pinned-history commit |
| POST | /api/repositories/{id}/ask | Retrieve and synthesize source/history evidence at a selected commit |
| POST | /api/repositories/{id}/experiments | Omit a commit and compare both resulting trees |

A single FastAPI service and SQLite fit the local machine and keep setup tractable. Browser assets are bundled separately. Ollama and Docker remain optional. Prefer qwen3:4b and all-minilm on the 8 GiB NVIDIA GPU. Use a smaller quantized model or the extractive mode when memory is constrained. Confirm GPU residency using ollama ps after provisioning. model availability and throughput need measurement on the actual machine.
