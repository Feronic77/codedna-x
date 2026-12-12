"""Run the separately labeled retrieval and change-risk benchmark."""

import argparse
import json
import re
from pathlib import Path
from time import perf_counter
from urllib.parse import quote

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from codedna.app import app
from codedna.risk import assess_risk
from codedna.store import Store, git, out
from codedna.verifier import UNKNOWN
from evaluation.risk_backtest import rank_interval

LABELS = Path(__file__).with_name("heldout_labels.json")


def changed(repo, sha):
    return set(
        out(repo, "diff", "--no-renames", "--name-only", sha + "^1", sha).splitlines()
    )


def risk_window(repo, window):
    start, end = window["start"], window["end"]
    commits = set(
        out(repo, "rev-list", "--first-parent", f"{start}..{end}").splitlines()
    )
    if start not in out(repo, "rev-list", "--first-parent", end).splitlines():
        raise ValueError(f"Window {window['id']} does not follow a single mainline")
    positives = set()
    for fix in window["fixes"]:
        sha = fix["merge"]
        if sha not in commits or not set(fix["paths"]) <= changed(repo, sha):
            raise ValueError(f"Invalid fix or file label for {sha}")
        positives.update(fix["paths"])

    modules = assess_risk(repo, start)["modules"]
    metrics = {
        "risk": {module["path"]: module["score"] for module in modules},
        "churn": {
            module["path"]: next(
                driver["value"]
                for driver in module["drivers"]
                if driver["label"] == "Churn lines"
            )
            for module in modules
        },
    }
    targets = []
    for path in sorted(positives & metrics["risk"].keys()):
        ranks = {name: rank_interval(values, path) for name, values in metrics.items()}
        midranks = {name: sum(interval) / 2 for name, interval in ranks.items()}
        scores = {name: values[path] for name, values in metrics.items()}
        targets.append(
            {"path": path, "ranks": ranks, "midranks": midranks, "scores": scores}
        )
    return {
        "window_commits": len(commits),
        "candidate_files": len(modules),
        "unscored_targets": sorted(positives - metrics["risk"].keys()),
        "targets": targets,
    }


def verified_chain(repo, revision, origin, chain):
    nodes = chain["nodes"]
    if [node["kind"] for node in nodes] not in (
        ["issue", "pull_request", "commit"],
        ["issue", "pull_request", "commit", "code"],
    ):
        return None
    issue, pull, commit = nodes[:3]
    number = issue["url"].removeprefix(f"{origin}/issues/")
    pr = pull["url"].removeprefix(f"{origin}/pull/")
    sha = commit["text"]
    if (
        not re.fullmatch(r"[0-9]+", number)
        or not re.fullmatch(r"[0-9]+", pr)
        or not re.fullmatch(r"[0-9a-f]{40}", sha)
        or commit["url"] != f"{origin}/commit/{sha}"
        or git(
            repo, "merge-base", "--is-ancestor", sha, revision, check=False
        ).returncode
    ):
        return None
    path = None
    if len(nodes) == 4:
        code = nodes[-1]
        path = code["path"]
        link = f"{origin}/blob/{sha}/{quote(path)}"
        suffix = code["url"].removeprefix(link)
        if code["commit"] != sha or path not in changed(repo, sha):
            return None
        if suffix:
            line = re.fullmatch(r"#L([1-9][0-9]*)", suffix)
            if not line or int(line[1]) > len(
                out(repo, "show", f"{sha}:{path}").splitlines()
            ):
                return None
        elif git(repo, "cat-file", "-e", f"{sha}:{path}", check=False).returncode:
            return None
    return (int(number), int(pr), sha, path)


def label_matches(hit, labels):
    if hit is None:
        return False
    number, pr, sha, path = hit
    if number not in labels:
        return True
    label = labels[number]
    return (pr, sha) == (label["pr"], label["merge"]) and (
        path is None or path in label["paths"]
    )


def score_question(repo, revision, origin, labels, question, answer):
    hits = [
        verified_chain(repo, revision, origin, chain)
        for chain in answer.get("chains", [])
    ]
    validated = {hit for hit in hits if hit is not None}
    requires = set(question["issues"])
    code = {number for number, _, _, path in validated if path}
    closures = {number for number, _, _, path in validated if path is None}
    choices = {choice["issue"] for choice in answer.get("trace_choices", [])}
    passed = (
        all(label_matches(hit, labels) for hit in hits)
        and answer["classification"] == UNKNOWN
        and requires <= code
        and (bool(requires) or not code)
        and closures == set(question.get("closure", []))
        and (not question.get("choices") or requires <= choices)
    )
    return {
        "id": question["id"],
        "revision": revision,
        "query": question["query"],
        "expected_issues": sorted(requires),
        "classification": answer["classification"],
        "answer": answer["answer"],
        "choices": sorted(choices),
        "cited": [list(hit) if hit is not None else None for hit in hits],
        "passed": passed,
    }


def repository(store, origin):
    for item in store.list():
        repo, head = store.resolve(item["id"])
        if out(repo, "config", "--get", "remote.origin.url") == origin:
            return item["id"], repo, head
    item = store.ingest(origin)
    return item["id"], *store.resolve(item["id"])


def trace_answers(client, key, revision, question, follow_pages):
    route = f"/api/repositories/{key}/ask"
    payload = {"commit": revision, "query": question["query"]}
    durations = []

    def request(data):
        started = perf_counter()
        response = client.post(route, json=data)
        durations.append(round(perf_counter() - started, 3))
        response.raise_for_status()
        return response.json()

    first_page = request(payload)
    answer = {
        **first_page,
        "chains": list(first_page.get("chains", [])),
        "trace_choices": list(first_page.get("trace_choices", [])),
    }
    visited = [0]
    if follow_pages and question.get("choices"):
        expected = set(question["issues"])
        offset = answer.get("next_trace_offset")
        while offset is not None and expected - {
            choice["issue"] for choice in answer.get("trace_choices", [])
        }:
            if offset <= visited[-1]:
                raise ValueError("Trace continuation did not advance")
            visited.append(offset)
            page = request({**payload, "trace_offset": offset})
            answer["chains"].extend(page["chains"])
            answer.setdefault("trace_choices", []).extend(page.get("trace_choices", []))
            offset = page.get("next_trace_offset")
    return first_page, answer, visited, durations


def evaluate(state, mode, follow_pages=False, labels_path=LABELS):
    result = {}
    windows = json.loads(labels_path.read_text(encoding="utf-8"))["windows"]
    with MonkeyPatch.context() as environment, TestClient(app) as client:
        environment.setenv("CODEDNA_STATE", str(state.resolve()))
        store = Store(state)
        for window in windows:
            slug = window["repository"]
            origin = f"https://github.com/{slug}"
            key, repo, head = repository(store, origin)
            if git(
                repo, "merge-base", "--is-ancestor", window["end"], head, check=False
            ).returncode:
                raise ValueError(f"Pinned revision missing from {slug}")
            row = {"repository": slug, "end": window["end"]}
            if "start" in window:
                row["start"] = window["start"]
            if mode in {"all", "risk"}:
                row["risk"] = risk_window(repo, window)
            if mode in {"all", "trace"}:
                if store.report_list(key):
                    raise ValueError("Use a benchmark state without saved experiments")
                labels = {
                    issue: fix
                    for fix in window["fixes"]
                    + window.get("additional_trace_labels", [])
                    for issue in fix["issues"]
                }
                cases = []
                for question in window["questions"]:
                    revision = out(repo, "rev-parse", question.get("at", window["end"]))
                    first_page, answer, pages, durations = trace_answers(
                        client, key, revision, question, follow_pages
                    )
                    case = score_question(
                        repo, revision, origin, labels, question, answer
                    )
                    case["trace_offsets"] = pages
                    case["response_seconds"] = durations
                    case["first_page_passed"] = (
                        case["passed"]
                        if len(pages) == 1
                        else score_question(
                            repo, revision, origin, labels, question, first_page
                        )["passed"]
                    )
                    cases.append(case)
                    print(
                        window["id"],
                        case["id"],
                        case["passed"],
                        case["choices"],
                        flush=True,
                    )
                row["trace"] = cases
            result[window["id"]] = row
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--state", type=Path, default=Path(".codedna/v03-evaluation"))
    parser.add_argument("--mode", choices=("all", "risk", "trace"), default="all")
    parser.add_argument("--follow-pages", action="store_true")
    parser.add_argument("--labels", type=Path, default=LABELS)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(
            evaluate(args.state, args.mode, args.follow_pages, args.labels), indent=2
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
