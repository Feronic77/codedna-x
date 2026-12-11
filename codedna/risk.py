"""Explain revision-scoped change risk with capped, inspectable drivers."""

import re
from collections import defaultdict
from urllib.parse import quote

from .analysis import snapshot, timeline
from .debt import analyze_debt, churn_history
from .github_evidence import REMOTE
from .store import git

DEFECT_WINDOW = 120
DEFECT_SUBJECT = re.compile(
    r"\b(?:fix(?:es|ed)?|bug(?:fix)?s?|regressions?|(?:don't|do not) allow)\b",
    re.IGNORECASE,
)
NON_DEFECT_SUBJECT = re.compile(
    r"\b(?:typos?|docs?|docstrings?|documentation|links?)\b", re.IGNORECASE
)


def _driver(label, value, cap, weight, evidence=()):
    return {
        "label": label,
        "value": value,
        "weight": weight,
        "points": round(weight * min(value / cap, 1), 2),
        "cap": cap,
        "evidence": evidence,
    }


def assess_risk(repo, revision):
    graph = snapshot(repo, revision, src_layout=True)
    debt = analyze_debt(repo, revision, graph=graph)
    commits, history = churn_history(repo, revision, DEFECT_WINDOW)
    fixes = {
        row["commit"]: row["message"]
        for row in timeline(repo, revision)
        if DEFECT_SUBJECT.search(row["message"])
        and not NON_DEFECT_SUBJECT.search(row["message"])
    }
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    root = "https://github.com/" + "/".join(remote.groups()) if remote else None
    test_paths = {node["path"] for node in graph["nodes"] if node["test"]}
    inbound = defaultdict(dict)
    for edge in graph["edges"]:
        source, target = edge["source"], edge["target"]
        if source == target or source in inbound[target]:
            continue
        entry = {"path": source, "line": edge["line"]}
        if root:
            entry["url"] = f"{root}/blob/{revision}/{quote(source)}#L{edge['line']}"
        inbound[target][source] = entry

    modules = []
    for row in debt["modules"]:
        path = row["path"]
        if path in test_paths:
            continue
        source_links = list(inbound[path].values())
        importers = [entry for entry in source_links if entry["path"] not in test_paths]
        tests = [entry for entry in source_links if entry["path"] in test_paths]
        defect_matches = [
            {"commit": event["commit"], "subject": fixes[event["commit"]]}
            for event in history[path]
            if event["commit"] in fixes
        ]
        if root:
            for event in defect_matches[:5]:
                event["url"] = f"{root}/commit/{event['commit']}"
        drivers = [
            _driver("Branch points", row["branch_points"], 20, 25),
            _driver("Churn lines", row["churn"], 100, 25, row["recent_changes"]),
            _driver(
                "Direct production importers", len(importers), 5, 20, importers[:10]
            ),
            _driver(
                "Possible defect-fix commits",
                len(defect_matches),
                3,
                20,
                defect_matches[:5],
            ),
            {
                "label": "Direct test importers",
                "value": len(tests) if test_paths else None,
                "points": round(10 / (1 + len(tests)), 2) if test_paths else None,
                "weight": 10,
                "evidence": tests[:10],
            },
        ]
        # Renormalize over available inputs when the revision has no indexed tests.
        available = [driver for driver in drivers if driver["points"] is not None]
        score = round(
            100
            * sum(d["points"] for d in available)
            / sum(d["weight"] for d in available),
            2,
        )
        modules.append(
            {"path": path, "url": row.get("url"), "score": score, "drivers": drivers}
        )
    modules.sort(key=lambda row: (-row["score"], row["path"]))
    return {
        "revision": revision,
        "modules": modules,
        "churn_commits": debt["commits_examined"],
        "defect_commits": len(commits),
        "indexed_test_files": len(test_paths),
        "skipped": graph["skipped"],
    }
