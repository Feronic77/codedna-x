"""Build a synthetic tree by transplanting one earlier Python function body."""

import ast
import io
import tokenize
from pathlib import PurePosixPath
from urllib.parse import quote

from .analysis import revision
from .github_evidence import REMOTE
from .replay import complete_experiment, isolated_repo
from .store import git, out


def _source(repo, commit, path):
    listing = git(
        repo, "--literal-pathspecs", "ls-tree", "-z", commit, "--", path
    ).stdout
    entry, _, name = listing.rstrip(b"\0").partition(b"\t")
    if name != path.encode("utf-8") or not entry.startswith(
        (b"100644 blob ", b"100755 blob ")
    ):
        raise ValueError("Select a tracked regular Python file in both revisions")
    mode, _, oid = entry.decode("ascii").split()
    if int(out(repo, "cat-file", "-s", oid)) > 1024**2:
        raise ValueError("Python source exceeds 1 MiB")
    return mode, oid, git(repo, "cat-file", "blob", oid).stdout


def function_scope(tree, parents):
    scope = tree.body
    for parent in parents:
        matches = [
            node
            for node in scope
            if isinstance(node, ast.ClassDef) and node.name == parent
        ]
        if len(matches) != 1:
            raise ValueError("Class path is missing or ambiguous")
        scope = matches[0].body
    return scope


def resolve_function(tree, symbol):
    *parents, name = symbol.split(".")
    scope = function_scope(tree, parents)
    matches = [
        node
        for node in scope
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    if len(matches) != 1:
        raise ValueError("Function is missing or ambiguous")
    return matches[0]


def _body(source, node):
    lines = source.splitlines(keepends=True)
    first = node.body[0]
    start, end = first.lineno - 1, node.body[-1].end_lineno
    indent = lines[start][: first.col_offset]
    if not indent or indent.strip(b" \t") or first.lineno == node.lineno:
        raise ValueError("Retaining an inline function body is unsupported")
    return lines, start, end, indent


def retain_function(repo, baseline, previous, path, symbol, runner=None):
    revision(repo, baseline, previous)
    if previous == baseline:
        raise ValueError("Select an earlier source revision")
    if (
        not path.endswith(".py")
        or "\\" in path
        or "\0" in path
        or PurePosixPath(path).is_absolute()
        or ".." in PurePosixPath(path).parts
        or not all(part.isidentifier() for part in symbol.split("."))
    ):
        raise ValueError(
            "Supply a repository-relative Python file and qualified function name"
        )
    mode, baseline_blob, current = _source(repo, baseline, path)
    _, previous_blob, old = _source(repo, previous, path)
    try:
        current_encoding = tokenize.detect_encoding(io.BytesIO(current).readline)[0]
        old_encoding = tokenize.detect_encoding(io.BytesIO(old).readline)[0]
        target, donor = (
            resolve_function(ast.parse(source), symbol) for source in (current, old)
        )
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("Both source files must parse as Python") from exc
    target_lines, start, end, indent = _body(current, target)
    donor_lines, donor_start, donor_end, donor_indent = _body(old, donor)
    if (
        current_encoding != old_encoding
        or indent != donor_indent
        or type(target) is not type(donor)
        or ast.dump(target.args) != ast.dump(donor.args)
    ):
        raise ValueError(
            "Function signatures, body indentation, and source encoding must match"
        )
    replacement = b"".join(donor_lines[donor_start:donor_end])
    if replacement == b"".join(target_lines[start:end]):
        raise ValueError("The selected function bodies are identical")
    if end < len(target_lines) and not replacement.endswith((b"\n", b"\r")):
        replacement += b"\r\n" if target_lines[start].endswith(b"\r\n") else b"\n"
    modified = (
        b"".join(target_lines[:start]) + replacement + b"".join(target_lines[end:])
    )
    try:
        ast.parse(modified)
    except SyntaxError as exc:
        raise ValueError("The retained body does not parse in the baseline") from exc

    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    evidence = {
        "path": path,
        "symbol": symbol,
        "baseline": {"commit": baseline, "line": target.lineno, "blob": baseline_blob},
        "previous": {"commit": previous, "line": donor.lineno, "blob": previous_blob},
    }
    if remote:
        slug = "/".join(remote.groups())
        for source in (evidence["baseline"], evidence["previous"]):
            source["url"] = (
                f"https://github.com/{slug}/blob/{source['commit']}/{quote(path)}#L{source['line']}"
            )
    with isolated_repo(repo) as lab:
        git(lab, "read-tree", baseline)
        blob = (
            git(lab, "hash-object", "-w", "--stdin", input_bytes=modified)
            .stdout.decode()
            .strip()
        )
        git(lab, "update-index", "--cacheinfo", mode, blob, path)
        tree = out(lab, "write-tree")
        commit = out(
            lab,
            "commit-tree",
            tree,
            "-p",
            baseline,
            "-m",
            "Retain previous function body",
        )
        return complete_experiment(
            lab,
            baseline,
            commit,
            {
                "intervention": "retain_function",
                "baseline": baseline,
                "function": evidence,
                "replacement_blob": blob,
                "replay": [],
                "tests": {"status": "Not run"},
            },
            runner,
        )
