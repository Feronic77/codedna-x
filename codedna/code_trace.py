"""Discover verified issue candidates from a pinned Python file or function."""

import ast
import re
from difflib import unified_diff
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import quote

from .analysis import redact, snapshot
from .decisions import trace
from .github_evidence import REMOTE, _get
from .retain import resolve_function
from .store import git, out

HISTORY_LIMIT = 60
PR_LIMIT = 12
PR_HINT = re.compile(
    r"^Merge pull request #([1-9][0-9]{0,8})\b|\(#([1-9][0-9]{0,8})\)$"
)
ISSUE_HINT = re.compile(
    r"\b(?:clos(?:e[sd]?)|fix(?:e[sd])?|resolv(?:e[sd]?))\s+#([1-9][0-9]{0,8})\b",
    re.IGNORECASE,
)


def _definition(repo, revision, path, symbol):
    known = git(repo, "cat-file", "-s", f"{revision}:{path}", check=False)
    if known.returncode or int(known.stdout) > 250000:
        return None
    try:
        content = git(repo, "cat-file", "blob", f"{revision}:{path}").stdout
        node = resolve_function(ast.parse(content), symbol)
    except (SyntaxError, RecursionError, ValueError):
        return None
    body = node.body
    if ast.get_docstring(node, clean=False) is not None:
        body = body[1:]
    lines = content.decode("utf-8", "replace").splitlines()
    return (
        node.lineno,
        [ast.dump(statement) for statement in body],
        lines[node.lineno - 1 : node.end_lineno],
    )


def _pull_issues(slug, number, sha):
    try:
        pr = _get(f"/repos/{slug}/pulls/{number}")
    except (URLError, TimeoutError, ValueError):
        return []
    if (
        pr.get("merged") is not True
        or pr.get("merge_commit_sha") != sha
        or pr.get("html_url", "").lower()
        != f"https://github.com/{slug}/pull/{number}".lower()
    ):
        return []
    return list(dict.fromkeys(map(int, ISSUE_HINT.findall(pr.get("body") or ""))))[:5]


def discover(repo, selected, paths, symbol, store, key, *, historical):
    graph = snapshot(repo, selected)
    candidates = []
    for node in graph["nodes"]:
        path = node["path"]
        if paths and not any(
            path == requested
            or ("/" not in requested and PurePosixPath(path).name == requested)
            for requested in paths
        ):
            continue
        if symbol and (
            not any(
                item["name"] == symbol.rsplit(".", 1)[-1] for item in node["symbols"]
            )
            or not _definition(repo, selected, path, symbol)
        ):
            continue
        candidates.append(path)
    if len(candidates) != 1:
        return (
            None,
            None,
            "The Python file or function is missing or ambiguous at this revision.",
        )
    path = candidates[0]
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    if not remote:
        return None, None, "A public GitHub origin is required for the closure chain."
    slug = "/".join(remote.groups())
    history = out(
        repo,
        "log",
        f"-{HISTORY_LIMIT}",
        "--first-parent",
        "--format=%H%x09%s",
        selected,
        "--",
        path,
    )
    matches = []
    for row in history.splitlines():
        sha, _, subject = row.partition("\t")
        hint = PR_HINT.search(subject)
        if not hint:
            continue
        before = after = None
        if symbol:
            parent = git(repo, "rev-parse", f"{sha}^1", check=False)
            if not parent.returncode:
                before = _definition(repo, parent.stdout.decode().strip(), path, symbol)
            after = _definition(repo, sha, path, symbol)
            if after is None or (before and before[1] == after[1]):
                continue
        matches.append((sha, int(hint[1] or hint[2]), before, after))
    # Prefer candidates with stored experiments, but require independent GitHub verification.
    matches.sort(key=lambda entry: not store.reports_for_intervention(key, entry[0]))
    for sha, pr_number, before, after in matches[:PR_LIMIT]:
        for number in _pull_issues(slug, pr_number, sha):
            finding = trace(repo, selected, number, historical=historical)
            if finding.get("decision", {}).get("commit") != sha:
                continue
            if finding["chain"]["closing_pull_request"]["number"] != pr_number:
                continue
            if not any(item["path"] == path for item in finding["files"]):
                continue
            code = None
            if after:
                changes = list(unified_diff(before[2] if before else [], after[2], n=0))
                code = {
                    "kind": "code",
                    "relation": "implementation changed in merge",
                    "text": f"{symbol} · {path}",
                    "path": path,
                    "commit": sha,
                    "url": f"https://github.com/{slug}/blob/{sha}/{quote(path)}#L{after[0]}",
                    "changes": [
                        redact(row)[:200]
                        for row in changes[2:]
                        if row.startswith(("+", "-"))
                    ][:14],
                    "diff_url": finding["decision"]["url"],
                }
            return finding, code, None
    return (
        None,
        None,
        "No closing issue and PR were verified in the bounded history for this code.",
    )
