FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.17 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/* && useradd -m analyst
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY codedna ./codedna
RUN mkdir /state && chown analyst /state
USER analyst
ENV CODEDNA_STATE=/state
CMD ["/app/.venv/bin/uvicorn","codedna.app:app","--host","0.0.0.0","--port","8765"]
