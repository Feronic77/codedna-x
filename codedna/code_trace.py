"""Discover verified issue candidates from a pinned Python file or function."""

import ast
import re
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import quote

from .analysis import redact, snapshot
from .decisions import trace
from .github_evidence import REMOTE, _get, public_pull_records
from .retain import function_scope, resolve_function
from .scope_moves import function_shape, moved_from
from .store import git, out

HISTORY_LIMIT = 60
MAX_SCOPE_MOVES = 4
MOVED = "Moved definition"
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
RENAME = re.compile(rb"R(?:0?8[0-9]|0?9[0-9]|100)")
COPY = re.compile(rb"C[0-9]{1,3}")


def _tree_entries(repo, revision):
    entries = {}
    for entry in git(repo, "ls-tree", "-r", "-z", revision).stdout.split(b"\0"):
        if entry:
            metadata, _, path = entry.partition(b"\t")
            mode, kind, oid = metadata.split()
            entries[path] = (mode, kind, oid)
    return entries


def _unique_move(repo, commit, source, destination):
    """Reject copies and competing changes before following a Git rename."""
    parent = commit + "^1"
    before, after = _tree_entries(repo, parent), _tree_entries(repo, commit)
    old, new = source.encode("utf-8"), destination.encode("utf-8")
    if old not in before or new not in after or old in after or new in before:
        return False
    old_mode, _, old_oid = before[old]
    new_mode, _, new_oid = after[new]
    if not {old_mode, new_mode} <= {b"100644", b"100755"}:
        return False

    def locations(entries, oid):
        return {
            path
            for path, (_, kind, value) in entries.items()
            if kind == b"blob" and value == oid
        }

    if locations(before, old_oid) != {old} or locations(after, new_oid) != {new}:
        return False
    if old_oid == new_oid:
        return True
    if locations(after, old_oid) or locations(before, new_oid):
        return False

    changes = git(
        repo,
        "diff",
        "--no-renames",
        "--diff-filter=AD",
        "--name-status",
        "-z",
        parent,
        commit,
    ).stdout.split(b"\0")
    python_paths = {
        (status, path)
        for status, path in zip(changes[::2], changes[1::2])
        if path.endswith(b".py")
    }
    return python_paths == {(b"D", old), (b"A", new)}


def _path_history(repo, selected, current_path):
    history = git(
        repo,
        "--literal-pathspecs",
        "log",
        f"-{HISTORY_LIMIT}",
        "--first-parent",
        "--diff-merges=first-parent",
        "--follow",
        "--find-renames=80%",
        "--format=%H%x00%s",
        "--name-status",
        "-z",
        selected,
        "--",
        current_path,
    ).stdout
    fields = iter(history.split(b"\0"))
    field = next(fields, b"")
    inferred_move = False
    while COMMIT.fullmatch(field):
        commit = field.decode("ascii")
        subject = next(fields, b"").decode("utf-8", "replace")
        status = next(fields, b"").lstrip(b"\n")
        path = next(fields, b"").decode("utf-8", "replace")
        previous_path = current_path
        if RENAME.fullmatch(status):
            destination = next(fields, b"").decode("utf-8", "replace")
            if destination != current_path or not _unique_move(
                repo, commit, path, destination
            ):
                return
            previous_path = path
            inferred_move |= status != b"R100"
        elif COPY.fullmatch(status):
            destination = next(fields, b"").decode("utf-8", "replace")
            if destination != current_path:
                return
            # A copy starts its own lineage even when Git offers to follow its source.
            status = b"A"
        elif path != current_path or status not in {b"A", b"M"}:
            return
        yield commit, subject, current_path, previous_path, inferred_move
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


def _body(node):
    if ast.get_docstring(node, clean=False) is not None:
        return node.body[1:]
    return node.body


def _definition(source, symbol):
    if source is None:
        return None
    tree, lines = source
    try:
        node = resolve_function(tree, symbol)
    except ValueError:
        return None
    return (
        node.lineno,
        [ast.dump(statement) for statement in _body(node)],
        lines[node.lineno - 1 : node.end_lineno],
    )


def _statements(node):
    return [(ast.dump(stmt), sum(1 for _ in ast.walk(stmt))) for stmt in _body(node)]


def _one_statement_edit(before, after):
    """Require one local edit with enough unchanged structure on both sides."""
    shorter, longer = sorted((before, after), key=len)
    if len(shorter) < 2 or len(longer) - len(shorter) > 1:
        return False
    start = 0
    while start < len(shorter) and before[start] == after[start]:
        start += 1
    if start == len(longer):
        return False
    tail = len(longer) - start - 1
    if tail and before[-tail:] != after[-tail:]:
        return False

    # Two trivial lines around a large rewrite are weak evidence of identity.
    anchors = longer[:start] + longer[start + 1 :]
    if len({shape for shape, size in anchors if size >= 4}) < 2:
        return False
    retained = sum(size for _, size in anchors)
    if len(before) == len(after) and shorter[start][1] > retained:
        return False
    return longer[start][1] <= retained


def _edited_matches(target, functions):
    """Include unchanged copies so that they also block an ambiguous match."""
    header = function_shape(target, header=True)
    body = _statements(target)
    for node in functions:
        if header == function_shape(node, header=True):
            other = _statements(node)
            if body == other or _one_statement_edit(body, other):
                yield node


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

    def functions(scope):
        return [
            node
            for node in scope
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

    if any(getattr(node, "name", None) == target.name for node in previous):
        return None
    prior, present = functions(previous), functions(current)
    shape = function_shape(target)
    predecessors = [node for node in prior if function_shape(node) == shape]
    exact = bool(predecessors)
    if not exact:
        predecessors = list(_edited_matches(target, prior))
    if len(predecessors) != 1:
        return None
    old = predecessors[0]
    if any(getattr(node, "name", None) == old.name for node in current):
        return None
    if sum(getattr(node, "name", None) == old.name for node in previous) != 1:
        return None
    if exact:
        successors = [node for node in present if function_shape(node) == shape]
    else:
        if _statements(old) == _statements(target):
            return None
        successors = list(_edited_matches(old, present))
    if successors != [target]:
        return None
    return ".".join([*parents, old.name])


@dataclass(frozen=True)
class HistoryChange:
    commit: str
    subject: str
    path: str
    inferred_move: bool
    symbol: str | None = None
    before: tuple[int, list[str], list[str]] | None = None
    after: tuple[int, list[str], list[str]] | None = None
    lineage: tuple[tuple[dict, dict], ...] = ()


def _lineage_node(commit, path, symbol, line, relation):
    return {
        "kind": "lineage",
        "relation": relation,
        "commit": commit,
        "symbol": symbol,
        "line": line,
        "path": path,
        "text": f"{symbol} · {path} line {line} · {commit}",
    }


def _function_history(repo, selected, path, symbol):
    lineage = ()
    moves = 0
    inferred_move = False
    history = _path_history(repo, selected, path)
    # Switching to a predecessor's path must not restart the history budget.
    for _ in range(HISTORY_LIMIT):
        entry = next(history, None)
        if entry is None:
            return
        sha, subject, current_path, previous_path, edited_file = entry
        inferred_move |= edited_file
        current = _read_python(repo, sha, current_path)
        after = _definition(current, symbol)
        if after is None:
            return
        previous = _read_python(repo, sha + "^1", previous_path)
        before = _definition(previous, symbol)
        earlier_symbol = symbol
        if before is None:
            old_symbol = _previous_symbol(previous, current, symbol)
            if old_symbol:
                earlier_symbol = old_symbol
                before = _definition(previous, old_symbol)
                if before[1] != after[1]:
                    parent = out(repo, "rev-parse", sha + "^1")
                    pair = (
                        _lineage_node(
                            parent,
                            previous_path,
                            old_symbol,
                            before[0],
                            "Previous definition",
                        ),
                        _lineage_node(
                            sha, current_path, symbol, after[0], "Renamed definition"
                        ),
                    )
                    lineage = (pair, *lineage)
            elif moves < MAX_SCOPE_MOVES and current_path == previous_path:
                old = moved_from(
                    repo,
                    sha,
                    current_path,
                    symbol,
                    resolve_function(current[0], symbol),
                )
                if old:
                    pair = (
                        _lineage_node(
                            old.commit,
                            old.path,
                            old.symbol,
                            old.line,
                            "Previous definition",
                        ),
                        _lineage_node(sha, current_path, symbol, after[0], MOVED),
                    )
                    lineage = (pair, *lineage)
                    moves += 1
                    symbol = old.symbol
                    if old.path != current_path:
                        history = _path_history(repo, old.commit, old.path)
                    # An unchanged move alone is not an implementation change.
                    continue
        if before is None or before[1] != after[1]:
            yield HistoryChange(
                sha,
                subject,
                current_path,
                inferred_move,
                symbol,
                before,
                after,
                lineage,
            )
        if before is None:
            return
        symbol = earlier_symbol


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
            HistoryChange(sha, subject, path, inferred_move)
            for sha, subject, path, _, inferred_move in _path_history(
                repo, selected, selected_path
            )
        )
    )
    for change in history:
        hint = PR_HINT.search(change.subject)
        if not hint:
            continue
        matches.append((change, int(hint[1] or hint[2])))
    # Prefer candidates with stored experiments, but require independent GitHub verification.
    matches.sort(
        key=lambda entry: not store.reports_for_intervention(key, entry[0].commit)
    )
    results = []
    seen = set()
    offset = 0 if symbol else offset
    stop = min(offset + PR_LIMIT, len(matches))
    records = public_pull_records(slug, [entry[1] for entry in matches[offset:stop]])
    verified_prs = 0
    for index in range(offset, stop):
        change, pr_number = matches[index]
        sha, path = change.commit, change.path
        before, after = change.before, change.after
        count = len(results)
        for number in _pull_issues(slug, pr_number, sha, records):
            if number in seen:
                continue
            finding = trace(
                repo,
                selected,
                number,
                historical=historical,
                descriptions=False,
                explain_closure=False,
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
                    "text": f"{change.symbol} · {path}",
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
                        "trace_inferred_file_move": change.inferred_move,
                        "trace_lineage": change.lineage,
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
