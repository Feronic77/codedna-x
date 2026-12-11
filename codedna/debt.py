"""Measure snapshot signals and infer reach through reverse import edges."""

import re
from collections import defaultdict, deque
from urllib.parse import quote

from .analysis import snapshot
from .github_evidence import REMOTE
from .store import git

WINDOW = 30
MAX_HOPS = 3


def churn_history(repo, revision, window=WINDOW):
    records = git(
        repo,
        "log",
        f"-{window}",
        "--first-parent",
        "--diff-merges=first-parent",
        "--root",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--numstat",
        "-z",
        "--format=format:%x00%H%x00",
        revision,
    ).stdout.split(b"\0")
    history = defaultdict(list)
    commits = []
    for record in records:
        if re.fullmatch(rb"[0-9a-f]{40}", record):
            commits.append(record.decode("ascii"))
            continue
        fields = record.lstrip(b"\n").split(b"\t", 2)
        if not commits or len(fields) != 3:
            continue
        added, removed, path = fields
        if added.isdigit() and removed.isdigit():
            history[path.decode("utf-8", "replace")].append(
                {"commit": commits[-1], "added": int(added), "removed": int(removed)}
            )
    return commits, history


def trace_importers(reverse, focus):
    seen = {focus}
    queue = deque([(focus, [])])
    result = []
    while queue:
        target, chain = queue.popleft()
        if len(chain) == MAX_HOPS:
            continue
        for edge in reverse[target]:
            source = edge["source"]
            if source in seen:
                continue
            seen.add(source)
            route = [edge, *chain]
            result.append({"path": source, "hops": len(route), "chain": route})
            queue.append((source, route))
    return result


def analyze_debt(repo, revision, focus=None, *, graph=None):
    graph = snapshot(repo, revision) if graph is None else graph
    commits, history = churn_history(repo, revision)
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    root = "https://github.com/" + "/".join(remote.groups()) if remote else None
    reverse = defaultdict(list)
    for edge in graph["edges"]:
        proof = dict(edge)
        if root:
            proof["url"] = (
                f"{root}/blob/{revision}/{quote(edge['source'])}#L{edge['line']}"
            )
        reverse[edge["target"]].append(proof)

    modules = []
    for node in graph["nodes"]:
        path = node["path"]
        events = history[path]
        added = sum(event["added"] for event in events)
        removed = sum(event["removed"] for event in events)
        references = [dict(event) for event in events[:3]]
        if root:
            for event in references:
                event["url"] = f"{root}/commit/{event['commit']}"
        row = {
            "path": path,
            "branch_points": node["branches"],
            "added": added,
            "removed": removed,
            "churn": added + removed,
            "touches": len(events),
            "direct_importers": len({e["source"] for e in reverse[path]} - {path}),
            "recent_changes": references,
        }
        if root:
            row["url"] = f"{root}/blob/{revision}/{quote(path)}"
        modules.append(row)
    modules.sort(key=lambda row: (-row["churn"], -row["branch_points"], row["path"]))
    if focus is not None and not any(row["path"] == focus for row in modules):
        raise ValueError("Select a Python module present at this revision")
    if focus is None and modules:
        focus = modules[0]["path"]
    return {
        "revision": revision,
        "history_limit": WINDOW,
        "commits_examined": len(commits),
        "oldest_examined": commits[-1] if commits else None,
        "impact_hop_limit": MAX_HOPS,
        "modules": modules,
        "focus": focus,
        "inferred_impact": trace_importers(reverse, focus) if focus else [],
        "skipped": graph["skipped"],
    }
