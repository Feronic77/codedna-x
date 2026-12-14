import os
import re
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
from .code_trace import HISTORY_LIMIT
from .conflict_diff import FILE_LIMIT, TOTAL_LIMIT, text_diff
from .debt import analyze_debt
from .decisions import trace
from .github_evidence import lookup
from .merge_edits import transfer_context
from .multihop import ask_chain
from .pytest_runner import run_upstream
from .replay import experiment
from .replay_history import replay_history
from .retain import retain_function
from .retrieve import ask
from .risk import assess_risk
from .sandbox import paired
from .store import Store, git
from .verifier import ImportClaim, PairedClaim, verify_claim

app = FastAPI(title="CodeDNA X", version="1.0.0")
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
    trace_offset: int = Field(default=0, ge=0, le=HISTORY_LIMIT)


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
    preserve_merges: bool = False
    resolutions: dict[str, dict[str, str]] = Field(default_factory=dict)
    reuse_resolutions_from: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")
    issue: int | None = Field(default=None, ge=1, le=999999999)


BlockChoices = list[Literal["replay", "base", "incoming", "empty", "custom"]]


class ConflictResolution(BaseModel):
    files: dict[str, str]
    choices: dict[str, BlockChoices | Literal["full_file"]] | None = None


class TransferResolution(BaseModel):
    files: dict[str, str | None]
    choices: dict[str, BlockChoices | Literal["full_file", "delete"]] | None = None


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
        repo,
        selected,
        store,
        key,
        body.query,
        historical=selected != head,
        trace_offset=body.trace_offset,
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


def run_experiment(
    key: str,
    body: Intervention,
    retry_of=None,
    conflict_resolutions=(),
    approvals=(),
    merge_resolutions=None,
    proposal_only=False,
):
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
            or body.preserve_merges
            or body.resolutions
            or body.reuse_resolutions_from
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
    reuse_contexts = {}
    saved_choices = []
    resolution_text = body.resolutions.copy()
    if body.reuse_resolutions_from:
        source = store.report(key, body.reuse_resolutions_from, include_retry=True)
        reusable = source.get("_reusable")
        if not reusable or source["status"] != "Reconstructed":
            raise ValueError("This report has no reusable conflict resolutions")
        for commit, files in reusable["resolutions"].items():
            if commit not in resolution_text:
                resolution_text[commit] = files
                reuse_contexts[commit] = reusable["contexts"][commit]
        saved_choices = source.get("conflict_resolutions", [])
    replacements = {
        commit: {path: text.encode() for path, text in paths.items()}
        for commit, paths in resolution_text.items()
    }
    replacement_size = sum(
        len(content) for paths in replacements.values() for content in paths.values()
    )
    transfer_size = sum(
        len(content.encode())
        for entry in (merge_resolutions or {}).values()
        for content in entry["files"].values()
        if content is not None
    )
    if replacement_size + transfer_size > TOTAL_LIMIT:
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
        None if proposal_only else runner,
        omit_merge=body.omit_merge,
        preserve_merges=body.preserve_merges,
        resolutions=replacements,
        apply_after=body.apply_after,
        revert_decision=body.revert_decision is not None,
        include_diff=bool(
            conflict_resolutions or body.reuse_resolutions_from or approvals
        ),
        approvals={item["review"]["commit"]: item for item in approvals},
        merge_resolutions=merge_resolutions,
        reuse_contexts=reuse_contexts,
    )
    review = result.get("merge_review", {})
    if proposal_only:
        if review.get("resolution", {}).get("conflict_report") != retry_of:
            raise ValueError("The transfer conflict changed. Start a fresh replay.")
        if not review["can_apply"]:
            raise ValueError(review["reason"])
    if citation:
        result["citation"] = citation
        result["citation_revision"] = evidence_revision
    if retry_of:
        result["retry_of"] = retry_of
    applied = {
        step["original"]: step for step in result["replay"] if step.get("resolutions")
    }
    reused = {
        commit for commit, step in applied.items() if step.get("reused_resolution")
    }
    if body.reuse_resolutions_from:
        result["reuse_resolutions_from"] = body.reuse_resolutions_from
    choices = [item for item in saved_choices if item["commit"] in reused]
    choices.extend(
        item for item in conflict_resolutions if item["commit"] not in reused
    )
    if choices:
        result["conflict_resolutions"] = choices
    saved_result = result
    if (
        result["status"] == "Conflict"
        or review.get("can_apply")
        or review.get("can_resolve")
    ):
        settings = body.model_dump() | {"baseline": baseline, "suite_commit": suite}
        if merge_resolutions:
            settings["merge_resolutions"] = merge_resolutions
        saved_result = {**result, "_retry": settings}
    elif result["status"] == "Reconstructed" and applied:
        settings = body.model_dump(exclude={"resolutions", "reuse_resolutions_from"})
        settings.update(baseline=baseline, suite_commit=suite)
        saved_result = {
            **result,
            "_reusable": {
                "settings": settings,
                "resolutions": {commit: resolution_text[commit] for commit in applied},
                "contexts": {
                    commit: step["resolution_context"]
                    for commit, step in applied.items()
                },
            },
        }
    saved = store.save_report(key, mode, saved_result)
    return {**result, "report_id": saved["id"]}


def conflict_request(store, key, report_id, files):
    report = store.report(key, report_id, include_retry=True)
    if "_retry" not in report or report["status"] != "Conflict":
        raise ValueError("This report has no guided conflict retry")
    validate_replacements(report, files)
    return report


def validate_replacements(conflict, files):
    if (
        not files
        or set(files) != set(conflict["paths"])
        or not all("draft" in item for item in conflict["conflict_files"])
    ):
        raise ValueError("Provide a replacement for each editable conflict file")
    if any(
        re.search(r"(?m)^(?:<{7,}|\|{7,}|>{7,})(?:[ \t]|\r?$)", text)
        for text in files.values()
        if text is not None
    ):
        raise ValueError("Remove Git conflict markers before retrying")


@app.post("/api/repositories/{key}/experiments/{report_id}/preview")
def preview_conflict(key: str, report_id: str, body: ConflictResolution):
    store = registry()
    report = conflict_request(store, key, report_id, body.files)
    if sum(len(text.encode()) for text in body.files.values()) > 1024**2:
        raise ValueError("Resolution content exceeds 1 MiB")
    repo, _ = store.resolve(key)
    return text_diff(
        repo, report["baseline"], sorted(body.files), replacements=body.files
    )


def resolution_choices(conflict, body):
    if body.choices is not None and set(body.choices) != set(body.files):
        raise ValueError("Provide choices for exactly the resolved files")
    files = []
    for item in conflict["conflict_files"]:
        path = item["path"]
        choices = body.choices[path] if body.choices is not None else "unrecorded"
        if body.files[path] is None:
            if not item.get("allow_delete") or choices not in ("delete", "unrecorded"):
                raise ValueError(
                    "Deletion is only available for a modify/delete conflict"
                )
            choices = "delete"
        elif choices == "delete":
            raise ValueError("Deletion requires a null replacement")
        if isinstance(choices, list):
            starts = re.findall(r"(?m)^<{7,}(?:[ \t]|\r?$)", item["draft"])
            if not choices or len(choices) != len(starts):
                raise ValueError("Provide exactly one choice per conflict block")
            files.append(
                {
                    "path": path,
                    "mode": "blocks",
                    "blocks": [
                        {"block": index, "choice": choice}
                        for index, choice in enumerate(choices, start=1)
                    ],
                }
            )
        else:
            files.append({"path": path, "mode": choices})
    return files


@app.post("/api/repositories/{key}/experiments/{report_id}/resolve")
def resolve_conflict(key: str, report_id: str, body: ConflictResolution):
    report = conflict_request(registry(), key, report_id, body.files)
    settings = report["_retry"]
    settings["resolutions"][report["failed"]] = body.files
    resolution = {
        "conflict_report": report_id,
        "commit": report["failed"],
        "files": resolution_choices(report, body),
    }
    return run_experiment(
        key,
        Intervention.model_validate(settings),
        retry_of=report_id,
        conflict_resolutions=[*report.get("conflict_resolutions", []), resolution],
        approvals=report.get("approved_merges", []),
        merge_resolutions=settings.pop("merge_resolutions", None),
    )


@app.post("/api/repositories/{key}/experiments/{report_id}/resolve-merge-edits")
def resolve_merge_edits(key: str, report_id: str, body: TransferResolution):
    report = registry().report(key, report_id, include_retry=True)
    review = report.get("merge_review", {})
    if not review.get("can_resolve") or "_retry" not in report:
        raise ValueError("This report has no editable transfer conflict")
    validate_replacements(review, body.files)
    for text in body.files.values():
        if text is not None and (
            "\0" in text or len(text.encode()) > FILE_LIMIT or redact(text) != text
        ):
            raise ValueError("Provide unmasked text up to 128 KiB per file")
    settings = report["_retry"]
    resolutions = settings.pop("merge_resolutions", {})
    resolutions[review["commit"]] = {
        "context": transfer_context(review),
        "files": body.files,
        "audit": {
            "conflict_report": report_id,
            "files": resolution_choices(review, body),
        },
    }
    return run_experiment(
        key,
        Intervention.model_validate(settings),
        retry_of=report_id,
        conflict_resolutions=report.get("conflict_resolutions", []),
        approvals=report.get("approved_merges", []),
        merge_resolutions=resolutions,
        proposal_only=True,
    )


@app.post("/api/repositories/{key}/experiments/{report_id}/apply-merge-edits")
def apply_merge_edits(key: str, report_id: str):
    report = registry().report(key, report_id, include_retry=True)
    review = report.get("merge_review")
    if not review or not review["can_apply"] or "_retry" not in report:
        raise ValueError("This report has no applicable merge edits")
    approval = {"report_id": report_id, "review": review}
    return run_experiment(
        key,
        Intervention.model_validate(report["_retry"]),
        retry_of=report_id,
        conflict_resolutions=report.get("conflict_resolutions", []),
        approvals=[*report.get("approved_merges", []), approval],
        merge_resolutions=report["_retry"].pop("merge_resolutions", None),
    )


@app.get("/api/repositories/{key}/experiments")
def experiment_reports(key: str):
    return registry().report_list(key)


@app.get("/api/repositories/{key}/experiments/{report_id}")
def experiment_report(key: str, report_id: str):
    return registry().report(key, report_id)


@app.get("/api/repositories/{key}/experiments/{report_id}/history")
def experiment_history(key: str, report_id: str):
    store = registry()
    report = store.report(key, report_id)
    repo, head = store.resolve(key)
    return replay_history(repo, head, report)


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).parent / "web", html=True),
    name="dashboard",
)
