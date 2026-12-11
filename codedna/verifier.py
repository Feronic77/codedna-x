"""Check bounded claims against pinned repository facts or saved test observations."""

from collections import defaultdict
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, Field

from .analysis import snapshot
from .debt import trace_importers
from .github_evidence import REMOTE
from .store import git

VERIFIED = "Experimentally verified"
SUPPORTED = "Supported by repository evidence"
INFERRED = "Inferred"
CONTRADICTED = "Contradicted"
UNKNOWN = "Insufficient evidence"


class ImportClaim(BaseModel):
    kind: Literal["direct_import", "potential_impact"]
    source: str = Field(min_length=1, max_length=1024)
    target: str = Field(min_length=1, max_length=1024)


class PairedClaim(BaseModel):
    kind: Literal["paired_outcome"]
    report_id: str = Field(pattern="^[0-9a-f]{32}$")
    baseline: Literal["passed", "failed"]
    alternative: Literal["passed", "failed"]


def _result(text, classification, explanation, evidence=()):
    return {
        "text": text,
        "classification": classification,
        "explanation": explanation,
        "evidence": list(evidence),
    }


def _test_side(side):
    code = side.get("exit_code")
    counts = side.get("counts")
    if counts:
        try:
            total, failed, errors, skipped = (
                int(counts[k]) for k in ("tests", "failures", "errors", "skipped")
            )
        except (KeyError, TypeError, ValueError):
            return None
        if (
            min(total, failed, errors, skipped) < 0
            or errors
            or total <= skipped
            or failed + skipped > total
        ):
            return None
        if code == 0 and failed == 0:
            return "passed"
        if code == 1 and failed:
            return "failed"
        return None
    status = side.get("status")
    if (code, status) == (0, "Passed"):
        return "passed"
    if (code, status) == (1, "Failed"):
        return "failed"
    return None


def paired_observation(repo, revision, store, key, report_id):
    try:
        report = store.report(key, report_id)
    except ValueError:
        return None, "No matching saved report in this repository."
    baseline = report.get("baseline")
    if (
        not baseline
        or git(
            repo, "merge-base", "--is-ancestor", baseline, revision, check=False
        ).returncode
    ):
        return None, "The report baseline is outside the selected revision's history."
    tests = report.get("tests") or {}
    suite = tests.get("suite_commit") or tests.get("probe_sha256")
    if (
        report.get("status") != "Reconstructed"
        or tests.get("status") != "Completed"
        or not suite
        or not tests.get("image")
        or not report.get("alternative_tree")
    ):
        return (
            None,
            "The report lacks a completed comparison with suite and image provenance.",
        )
    original = tests.get("baseline") or {}
    alternative = tests.get("alternative") or {}
    measured = (_test_side(original), _test_side(alternative))
    if None in measured:
        return None, "At least one snapshot lacks a definitive pass or failure."
    proof = {
        "kind": "experiment",
        "report_id": report_id,
        "baseline": baseline,
        "alternative_tree": report["alternative_tree"],
        "image": tests["image"],
        "suite": suite,
        "suite_commit": tests.get("suite_commit"),
        "outcomes": measured,
        "baseline_counts": original.get("counts"),
        "alternative_counts": alternative.get("counts"),
        "baseline_exit": original["exit_code"],
        "alternative_exit": alternative["exit_code"],
        "text": f"Saved paired run: original {measured[0]}, alternative {measured[1]}.",
    }
    return proof, None


def _paired(repo, revision, store, key, claim):
    text = f"In report {claim.report_id}, the original {claim.baseline} and the alternative {claim.alternative}."
    proof, reason = paired_observation(repo, revision, store, key, claim.report_id)
    if proof is None:
        return _result(text, UNKNOWN, reason)
    measured = proof["outcomes"]
    return _result(
        text,
        VERIFIED if measured == (claim.baseline, claim.alternative) else CONTRADICTED,
        f"The saved run recorded that the original {measured[0]} and the alternative {measured[1]}. "
        "This finding applies to the recorded snapshots, suite, and image.",
        [proof],
    )


def verify_claim(repo, revision, store, key, claim):
    if isinstance(claim, PairedClaim):
        return _paired(repo, revision, store, key, claim)
    text = (
        f"{claim.source} directly imports {claim.target}."
        if claim.kind == "direct_import"
        else f"A change in {claim.target} could affect {claim.source}."
    )
    graph = snapshot(repo, revision, src_layout=True)
    reverse = defaultdict(list)
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    for edge in graph["edges"]:
        proof = {
            **edge,
            "path": edge["source"],
            "commit": revision,
            "text": f"{edge['source']} imports {edge['target']}",
        }
        if remote:
            slug = "/".join(remote.groups())
            proof["url"] = (
                f"https://github.com/{slug}/blob/{revision}/{quote(edge['source'])}#L{edge['line']}"
            )
        reverse[edge["target"]].append(proof)
    if claim.kind == "direct_import":
        direct = [
            edge for edge in reverse[claim.target] if edge["source"] == claim.source
        ]
        if direct:
            return _result(
                text,
                SUPPORTED,
                "A resolved static import exists at the selected commit.",
                direct[:3],
            )
    else:
        for impact in trace_importers(reverse, claim.target):
            if impact["path"] == claim.source:
                return _result(
                    text,
                    INFERRED,
                    f"A {impact['hops']}-hop static import path suggests possible exposure.",
                    impact["chain"],
                )
    return _result(
        text,
        UNKNOWN,
        "No matching resolved import evidence was found within the supported scope.",
    )
