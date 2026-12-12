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
from .store import git

HISTORY_LIMIT = 60
PR_LIMIT = 12
PR_HINT = re.compile(
    r"^Merge pull request #([1-9][0-9]{0,8})\b|\(#([1-9][0-9]{0,8})\)$"
)
ISSUE_HINT = re.compile(
    r"\b(?:clos(?:e[sd]?)|fix(?:e[sd])?|resolv(?:e[sd]?))\s+#([1-9][0-9]{0,8})\b",
    re.IGNORECASE,
)
COMMIT = re.compile(rb"[0-9a-f]{40}")


def _unique_move(repo, commit, source, destination):
    """Accept an exact move only when the blob identifies one path in each tree."""
    parent = commit + "^1"
    blob = git(repo, "rev-parse", f"{parent}:{source}", check=False)
    if blob.returncode:
        return False
    oid = blob.stdout.strip()
    for revision, path in ((parent, source), (commit, destination)):
        entries = git(repo, "ls-tree", "-r", "-z", revision).stdout.split(b"\0")
        matches = [
            name
            for item in entries
            if item
            for metadata, _, name in (item.partition(b"\t"),)
            if metadata.endswith(b" " + oid)
        ]
        if matches != [path.encode("utf-8")]:
            return False
    return True


def _path_history(repo, selected, current_path):
    history = git(
        repo,
        "log",
        f"-{HISTORY_LIMIT}",
        "--first-parent",
        "--diff-merges=first-parent",
        "--follow",
        "--find-renames=100%",
        "--format=%H%x00%s",
        "--name-status",
        "-z",
        selected,
        "--",
        current_path,
    ).stdout
    fields = iter(history.split(b"\0"))
    field = next(fields, b"")
    while COMMIT.fullmatch(field):
        commit = field.decode("ascii")
        subject = next(fields, b"").decode("utf-8", "replace")
        status = next(fields, b"").lstrip(b"\n")
        path = next(fields, b"").decode("utf-8", "replace")
        previous_path = current_path
        if status == b"R100":
            destination = next(fields, b"").decode("utf-8", "replace")
            if destination != current_path or not _unique_move(
                repo, commit, path, destination
            ):
                return
            previous_path = path
        elif status == b"C100":
            destination = next(fields, b"").decode("utf-8", "replace")
            if destination != current_path:
                return
            # A copy starts its own lineage even when Git offers to follow its source.
            status = b"A"
        elif path != current_path or status not in {b"A", b"M"}:
            return
        yield commit, subject, current_path, previous_path
        if status == b"A":
            return
        current_path = previous_path
        field = next(fields, b"")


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
    selected_path = candidates[0]
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    if not remote:
        return None, None, "A public GitHub origin is required for the closure chain."
    slug = "/".join(remote.groups())
    matches = []
    for sha, subject, path, previous_path in _path_history(
        repo, selected, selected_path
    ):
        hint = PR_HINT.search(subject)
        if not hint:
            continue
        before = after = None
        if symbol:
            parent = git(repo, "rev-parse", f"{sha}^1", check=False)
            if not parent.returncode:
                before = _definition(
                    repo, parent.stdout.decode().strip(), previous_path, symbol
                )
            after = _definition(repo, sha, path, symbol)
            if after is None or (before and before[1] == after[1]):
                continue
        matches.append((sha, int(hint[1] or hint[2]), path, before, after))
    # Prefer candidates with stored experiments, but require independent GitHub verification.
    matches.sort(key=lambda entry: not store.reports_for_intervention(key, entry[0]))
    for sha, pr_number, path, before, after in matches[:PR_LIMIT]:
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
            return (
                {
                    **finding,
                    "trace_path": path,
                    "trace_selected_path": selected_path,
                },
                code,
                None,
            )
    return (
        None,
        None,
        "No closing issue and PR were verified in the bounded history for this code.",
    )
