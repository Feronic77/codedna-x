import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .analysis import revision, snapshot, timeline
from .github_evidence import lookup
from .replay import experiment
from .retrieve import ask
from .sandbox import paired
from .store import Store

app = FastAPI(title="CodeDNA X")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def same_origin(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse(
                {"detail": "Cross-origin writes disabled"}, status_code=403
            )
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse({"detail": "JSON required"}, status_code=415)
    return await call_next(request)


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


def registry():
    return Store(os.getenv("CODEDNA_STATE", ".codedna"))


class Import(BaseModel):
    source: str = Field(min_length=1, max_length=2048)


class Question(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    commit: str | None = None
    hybrid: bool = True


class Intervention(BaseModel):
    omit: str = Field(pattern="^[0-9a-f]{40}$")
    tests: bool = False


@app.get("/api/repositories")
def repositories():
    return registry().list()


@app.post("/api/repositories")
def ingest(body: Import):
    return registry().ingest(body.source)


@app.get("/api/repositories/{key}/history")
def history(key: str):
    return timeline(*registry().resolve(key))


@app.get("/api/repositories/{key}/graph")
def graph(key: str, commit: str | None = None):
    repo, head = registry().resolve(key)
    return snapshot(repo, revision(repo, head, commit))


@app.post("/api/repositories/{key}/ask")
def question(key: str, body: Question):
    repo, head = registry().resolve(key)
    selected = revision(repo, head, body.commit)
    github = lookup(repo, selected, body.query, historical=selected != head)
    if github is not None:
        return github
    return ask(repo, selected, body.query, body.hybrid)


@app.post("/api/repositories/{key}/experiments")
def run(key: str, body: Intervention):
    return experiment(
        *registry().resolve(key), body.omit, paired if body.tests else None
    )


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).parent / "web", html=True),
    name="dashboard",
)
