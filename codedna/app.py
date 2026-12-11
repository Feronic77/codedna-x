import os
import re
from difflib import unified_diff
from functools import partial
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi import Path as ApiPath
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .analysis import redact, revision, snapshot, timeline
from .debt import analyze_debt
from .decisions import trace
from .github_evidence import lookup
from .multihop import ask_chain
from .pytest_runner import run_upstream
from .replay import CONFLICT_PREVIEW_LIMIT, experiment
from .retain import retain_function
from .retrieve import ask
from .risk import assess_risk
from .sandbox import paired
from .store import Store, git
from .verifier import ImportClaim, PairedClaim, verify_claim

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
    query: str | None = Field(default=None, min_length=1, max_length=500)
    claim: ImportClaim | PairedClaim | None = Field(default=None, discriminator="kind")
    commit: str | None = None
    hybrid: bool = True


class PreviousFunction(BaseModel):
    revision: str = Field(pattern="^[0-9a-f]{40}$")
    path: str = Field(max_length=1024)
    symbol: str = Field(max_length=256)


class Intervention(BaseModel):
    omit: str | None = Field(default=None, pattern="^[0-9a-f]{40}$")
    revert_decision: str | None = Field(default=None, pattern="^[0-9a-f]{40}$")
    retain: PreviousFunction | None = None
    tests: bool = False
    baseline: str | None = None
    apply_after: str | None = None
    suite_commit: str | None = None
    runner: Literal["pytest", "unittest"] | None = None
    omit_merge: bool = False
    resolutions: dict[str, dict[str, str]] = Field(default_factory=dict)
    issue: int | None = Field(default=None, ge=1, le=999999999)


class ConflictResolution(BaseModel):
    files: dict[str, str]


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


@app.get("/api/repositories/{key}/debt")
def debt(key: str, commit: str | None = None, focus: str | None = None):
    repo, head = registry().resolve(key)
    return analyze_debt(repo, revision(repo, head, commit), focus)


@app.get("/api/repositories/{key}/risk")
def risk(key: str, commit: str | None = None):
    store = registry()
    repo, head = store.resolve(key)
    selected = revision(repo, head, commit)
    report = assess_risk(repo, selected)
    report["test_runs"] = store.pytest_baselines(key, selected)
    return report


@app.post("/api/repositories/{key}/ask")
def question(key: str, body: Question):
    store = registry()
    repo, head = store.resolve(key)
    selected = revision(repo, head, body.commit)
    if body.claim:
        if body.query:
            raise ValueError("Submit a question or a structured claim")
        claim = verify_claim(repo, selected, store, key, body.claim)
        return {
            "retriever": "Claim verifier",
            "classification": claim["classification"],
            "answer": claim["explanation"],
            "evidence": claim["evidence"],
            "claims": [claim],
        }
    if not body.query:
        raise ValueError("Enter a question or claim")
    chain = ask_chain(
        repo, selected, store, key, body.query, historical=selected != head
    )
    if chain is not None:
        return chain
    github = lookup(repo, selected, body.query, historical=selected != head)
    result = (
        github if github is not None else ask(repo, selected, body.query, body.hybrid)
    )
    result["claims"] = [
        {
            "text": hit["text"],
            "classification": result["classification"],
            "evidence": [hit],
        }
        for hit in result["evidence"]
    ]
    return result


@app.get("/api/repositories/{key}/decisions/{number}")
def decision(
    key: str, number: int = ApiPath(ge=1, le=999999999), commit: str | None = None
):
    store = registry()
    repo, head = store.resolve(key)
    selected = revision(repo, head, commit)
    result = trace(repo, selected, number, historical=selected != head)
    if "decision" in result:
        result["experiments"] = [
            entry
            for entry in store.decision_reports(key, result["decision"]["commit"])
            if selected == head
            or not git(
                repo,
                "merge-base",
                "--is-ancestor",
                entry["baseline"],
                selected,
                check=False,
            ).returncode
        ]
    return result


@app.post("/api/repositories/{key}/experiments")
def run(key: str, body: Intervention):
    return run_experiment(key, body)


def run_experiment(key: str, body: Intervention, retry_of: str | None = None):
    store = registry()
    repo, head = store.resolve(key)
    baseline = revision(repo, head, body.baseline)
    selected = body.revert_decision or body.omit
    if body.revert_decision and (body.omit or body.apply_after is not None):
        raise ValueError("Select either a decision reversal or a commit replay")
    if body.retain:
        if (
            selected
            or body.apply_after is not None
            or body.omit_merge
            or body.resolutions
            or body.issue
        ):
            raise ValueError(
                "Function retention cannot be combined with commit replay options"
            )
    elif selected is None:
        raise ValueError("Select a commit to omit or apply earlier")
    elif body.apply_after is not None:
        revision(repo, head, body.omit)
    if body.suite_commit and body.runner != "pytest":
        raise ValueError("A separate suite revision requires the pytest runner")
    suite = revision(repo, head, body.suite_commit) if body.suite_commit else None
    mode = body.runner or ("unittest" if body.tests else "replay")
    runner = {
        "pytest": partial(run_upstream, suite_commit=suite),
        "unittest": paired,
    }.get(mode)
    if body.retain:
        result = retain_function(
            repo,
            baseline,
            body.retain.revision,
            body.retain.path,
            body.retain.symbol,
            runner,
        )
        saved = store.save_report(key, mode, result)
        return {**result, "report_id": saved["id"]}
    replacements = {
        commit: {path: text.encode() for path, text in paths.items()}
        for commit, paths in body.resolutions.items()
    }
    if (
        sum(
            len(content)
            for paths in replacements.values()
            for content in paths.values()
        )
        > 1024**2
    ):
        raise ValueError("Resolution content exceeds 1 MiB")
    citation = None
    if body.issue:
        evidence_revision = head if body.apply_after is not None else baseline
        result = lookup(
            repo,
            evidence_revision,
            f"Which PR closed issue #{body.issue}?",
            historical=evidence_revision != head,
        )
        hits = result["evidence"] if result else []
        if (
            not hits
            or hits[0]["closing_pull_request"]["merge_commit"]["sha"] != selected
        ):
            raise ValueError(
                "The issue does not verify the selected commit at the evidence revision"
            )
        citation = hits[0]
    result = experiment(
        repo,
        baseline,
        selected,
        runner,
        omit_merge=body.omit_merge,
        resolutions=replacements,
        apply_after=body.apply_after,
        revert_decision=body.revert_decision is not None,
    )
    if citation:
        result["citation"] = citation
        result["citation_revision"] = evidence_revision
    if retry_of:
        result["retry_of"] = retry_of
    saved_result = result
    if result["status"] == "Conflict":
        settings = body.model_dump() | {"baseline": baseline, "suite_commit": suite}
        saved_result = {**result, "_retry": settings}
    saved = store.save_report(key, mode, saved_result)
    return {**result, "report_id": saved["id"]}


def conflict_request(store, key, report_id, files):
    report = store.report(key, report_id, include_retry=True)
    if "_retry" not in report or report["status"] != "Conflict":
        raise ValueError("This report has no guided conflict retry")
    if (
        not files
        or set(files) != set(report["paths"])
        or not all("draft" in item for item in report["conflict_files"])
    ):
        raise ValueError("Provide a replacement for each editable conflict file")
    if any(
        re.search(r"(?m)^(?:<{7,}|\|{7,}|>{7,})(?:[ \t]|\r?$)", text)
        for text in files.values()
    ):
        raise ValueError("Remove Git conflict markers before retrying")
    return report


@app.post("/api/repositories/{key}/experiments/{report_id}/preview")
def preview_conflict(key: str, report_id: str, body: ConflictResolution):
    store = registry()
    report = conflict_request(store, key, report_id, body.files)
    if sum(len(text.encode()) for text in body.files.values()) > 1024**2:
        raise ValueError("Resolution content exceeds 1 MiB")
    repo, _ = store.resolve(key)
    baseline = report["baseline"]
    changes = []
    remaining = CONFLICT_PREVIEW_LIMIT
    for path, text in body.files.items():
        file = {"path": path}
        changes.append(file)
        entry = git(
            repo, "--literal-pathspecs", "ls-tree", baseline, "--", path
        ).stdout.split()
        if entry and entry[0] not in (b"100644", b"100755"):
            file["reason"] = "The original is not a regular file."
            continue
        size = (
            int(git(repo, "cat-file", "-s", entry[2].decode()).stdout) if entry else 0
        )
        if size > remaining or len(text.encode()) > CONFLICT_PREVIEW_LIMIT:
            file["reason"] = "File exceeds the text preview limits."
            continue
        remaining -= size
        try:
            original = (
                git(repo, "cat-file", "blob", entry[2].decode()).stdout.decode()
                if entry
                else ""
            )
        except UnicodeDecodeError:
            file["reason"] = "The original file is not UTF-8 text."
            continue
        if "\0" in original or "\0" in text:
            file["reason"] = "Binary content cannot be previewed."
            continue
        lines = unified_diff(
            original.splitlines(keepends=True),
            text.splitlines(keepends=True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
        patch = "".join(
            line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
            for line in lines
        )
        file["diff"] = redact(patch)[:CONFLICT_PREVIEW_LIMIT]
        if len(patch) > CONFLICT_PREVIEW_LIMIT:
            file["truncated"] = True
    return {"baseline": baseline, "files": changes}


@app.post("/api/repositories/{key}/experiments/{report_id}/resolve")
def resolve_conflict(key: str, report_id: str, body: ConflictResolution):
    report = conflict_request(registry(), key, report_id, body.files)
    settings = report["_retry"]
    settings["resolutions"][report["failed"]] = body.files
    return run_experiment(
        key, Intervention.model_validate(settings), retry_of=report_id
    )


@app.get("/api/repositories/{key}/experiments")
def experiment_reports(key: str):
    return registry().report_list(key)


@app.get("/api/repositories/{key}/experiments/{report_id}")
def experiment_report(key: str, report_id: str):
    return registry().report(key, report_id)


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).parent / "web", html=True),
    name="dashboard",
)
