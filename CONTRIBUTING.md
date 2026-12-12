# Contributing

Use Git 2.50 or newer, Python 3.12 or newer, uv, and Node.js for the dashboard syntax check. Run these from the project root.

```text
uv sync --locked
uv run ruff check
node --check codedna/web/ui.js
uv run python -m pytest -q
```

GitHub Actions runs these checks on Windows and Linux. Its Linux job also checks paired Docker execution and starts the Compose dashboard with a seeded demo. Linux Docker and Ollama integration tests are opt-in during local development. The Click walkthrough documents the separate upstream pytest runner.

Use small synthetic Git fixtures for regression tests. For changes to replay or retrieval, include the relevant revision, expected observation and verification command in the change description. Report suspected vulnerabilities privately. [Project security](SECURITY.md) · [Click walkthrough](docs/click-reproduction.md)
