"""Discover verified issue candidates from a pinned Python file or function."""

import ast
import re
from copy import copy
from difflib import unified_diff
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import quote

from .analysis import redact, snapshot
from .decisions import trace
from .github_evidence import REMOTE, _get, public_pull_records
from .retain import function_scope, resolve_function
from .store import git

HISTORY_LIMIT = 60
PR_LIMIT = 12
FILE_MATCH_LIMIT = 5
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


def _read_python(repo, revision, path):
    known = git(repo, "cat-file", "-s", f"{revision}:{path}", check=False)
    if known.returncode or int(known.stdout) > 250000:
        return None
    try:
        content = git(repo, "cat-file", "blob", f"{revision}:{path}").stdout
        return ast.parse(content), content.decode("utf-8", "replace").splitlines()
    except (SyntaxError, RecursionError, ValueError):
        return None


def _definition(source, symbol):
    if source is None:
        return None
    tree, lines = source
    try:
        node = resolve_function(tree, symbol)
    except ValueError:
        return None
    body = node.body
    if ast.get_docstring(node, clean=False) is not None:
        body = body[1:]
    return (
        node.lineno,
        [ast.dump(statement) for statement in body],
        lines[node.lineno - 1 : node.end_lineno],
    )


def _previous_symbol(before, after, symbol):
    if before is None or after is None:
        return None
    parents = symbol.split(".")[:-1]
    try:
        previous = function_scope(before[0], parents)
        current = function_scope(after[0], parents)
        target = resolve_function(after[0], symbol)
    except ValueError:
        return None

    def fingerprint(node):
        unnamed = copy(node)
        unnamed.name = ""
        return ast.dump(unnamed)

    def functions(scope):
        return [
            node
            for node in scope
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

    shape = fingerprint(target)
    predecessors = [node for node in functions(previous) if fingerprint(node) == shape]
    successors = [node for node in functions(current) if fingerprint(node) == shape]
    if len(predecessors) != 1 or successors != [target]:
        return None
    old = predecessors[0]
    if any(getattr(node, "name", None) == old.name for node in current):
        return None
    if sum(getattr(node, "name", None) == old.name for node in previous) != 1:
        return None
    return ".".join([*parents, old.name])


def _function_history(repo, selected, path, symbol):
    for sha, subject, current_path, previous_path in _path_history(
        repo, selected, path
    ):
        current = _read_python(repo, sha, current_path)
        after = _definition(current, symbol)
        if after is None:
            return
        previous = _read_python(repo, sha + "^1", previous_path)
        before = _definition(previous, symbol)
        if before is None:
            old_symbol = _previous_symbol(previous, current, symbol)
            if old_symbol:
                symbol = old_symbol
                continue
        if before is None or before[1] != after[1]:
            yield sha, subject, current_path, symbol, before, after
        if before is None:
            return


def _pull_issues(slug, number, sha, records):
    if records is None:
        try:
            pr = _get(f"/repos/{slug}/pulls/{number}")
        except (URLError, TimeoutError, ValueError):
            return []
    else:
        pr = records.get(number, {})
    if (
        pr.get("merged") is not True
        or pr.get("merge_commit_sha") != sha
        or pr.get("html_url", "").lower()
        != f"https://github.com/{slug}/pull/{number}".lower()
    ):
        return []
    return list(dict.fromkeys(map(int, ISSUE_HINT.findall(pr.get("body") or ""))))[:5]


def discover(repo, selected, paths, symbol, store, key, *, historical, offset=0):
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
            or not _definition(_read_python(repo, selected, path), symbol)
        ):
            continue
        candidates.append(path)
    if len(candidates) != 1:
        return (
            [],
            "The Python file or function is missing or ambiguous at this revision.",
            None,
        )
    selected_path = candidates[0]
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    if not remote:
        return [], "A public GitHub origin is required for the closure chain.", None
    slug = "/".join(remote.groups())
    matches = []
    history = (
        _function_history(repo, selected, selected_path, symbol)
        if symbol
        else (
            (sha, subject, path, None, None, None)
            for sha, subject, path, _ in _path_history(repo, selected, selected_path)
        )
    )
    for sha, subject, path, historical_symbol, before, after in history:
        hint = PR_HINT.search(subject)
        if not hint:
            continue
        matches.append(
            (sha, int(hint[1] or hint[2]), path, historical_symbol, before, after)
        )
    # Prefer candidates with stored experiments, but require independent GitHub verification.
    matches.sort(key=lambda entry: not store.reports_for_intervention(key, entry[0]))
    results = []
    seen = set()
    offset = 0 if symbol else offset
    stop = min(offset + PR_LIMIT, len(matches))
    records = public_pull_records(slug, [entry[1] for entry in matches[offset:stop]])
    verified_prs = 0
    for index in range(offset, stop):
        sha, pr_number, path, historical_symbol, before, after = matches[index]
        count = len(results)
        for number in _pull_issues(slug, pr_number, sha, records):
            if number in seen:
                continue
            finding = trace(
                repo, selected, number, historical=historical, descriptions=False
            )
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
                    "text": f"{historical_symbol} · {path}",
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
            seen.add(number)
            results.append(
                (
                    {
                        **finding,
                        "trace_path": path,
                        "trace_selected_path": selected_path,
                    },
                    code,
                )
            )
            if symbol:
                return results, None, None
        verified_prs += len(results) > count
        if verified_prs == FILE_MATCH_LIMIT:
            stop = index + 1
            break
    next_offset = stop if not symbol and stop < len(matches) else None
    reason = (
        None
        if results
        else "No closing issue and PR were verified in this part of the history."
    )
    return results, reason, next_offset
