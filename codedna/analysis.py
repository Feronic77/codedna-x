"""Read commit-scoped evidence without importing project modules."""

import ast
import re
from pathlib import PurePosixPath

from .store import git, out


def redact(message):
    message = re.sub(
        r"(?i)(?:gh[pousr]_[a-z0-9]{12,}|github_pat_[a-z0-9_]{16,}|AKIA[A-Z0-9]{16}|sk-[a-z0-9_-]{16,})",
        "[redacted]",
        message,
    )
    message = re.sub(
        r"(?i)(password|token|api[_-]?key)(\s*[:=]\s*)\S+",
        r"\1\2[redacted]",
        message,
    )
    return message


def timeline(repo, head):
    rows = out(repo, "log", "-200", "--first-parent", "--format=%H%x09%aI%x09%s", head)
    entries = []
    for line in rows.splitlines():
        sha, date, *subject = line.split("\t", 2)
        message = subject[0] if subject else ""
        message = redact(message)
        entries.append({"commit": sha, "date": date, "message": message})
    return entries


def revision(repo, head, selected):
    if selected is None:
        return head
    if (
        not re.fullmatch("[0-9a-f]{40}", selected)
        or git(
            repo, "merge-base", "--is-ancestor", selected, head, check=False
        ).returncode
    ):
        raise ValueError("Select a commit from this history")
    return selected


def files(repo, commit):
    records = git(repo, "ls-tree", "-rlz", commit).stdout.split(b"\0")
    for record in filter(None, records):
        header, path = record.split(b"\t", 1)
        mode, kind, oid, size = header.split()
        if mode in (b"100644", b"100755") and kind == b"blob":
            yield path.decode("utf-8", "replace"), oid.decode(), int(size)


def snapshot(repo, commit, *, src_layout=False):
    nodes, imports, warnings = [], [], []
    for path, oid, size in files(repo, commit):
        if not path.endswith(".py"):
            continue
        if size > 250000 or len(nodes) >= 500:
            warnings.append(path)
            continue
        try:
            tree = ast.parse(git(repo, "cat-file", "blob", oid).stdout)
        except (SyntaxError, ValueError, RecursionError):
            warnings.append(path)
            continue
        module = path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")
        package = module if path.endswith("/__init__.py") else module.rpartition(".")[0]
        symbols = []
        branches = 0
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols.append(
                    {"name": n.name, "line": n.lineno, "kind": type(n).__name__}
                )
            if isinstance(
                n, (ast.If, ast.For, ast.While, ast.ExceptHandler, ast.IfExp)
            ):
                branches += 1
            if isinstance(n, ast.Import):
                imports.extend((path, a.name, n.lineno) for a in n.names)
            if isinstance(n, ast.ImportFrom):
                parts = package.split(".")
                prefix = ".".join(parts[: len(parts) - n.level + 1]) if n.level else ""
                base = ".".join(filter(None, [prefix, n.module]))
                imports.extend(
                    (path, ".".join(filter(None, [base, a.name])), n.lineno)
                    for a in n.names
                )
        nodes.append(
            {
                "path": path,
                "module": module,
                "symbols": symbols,
                "branches": branches,
                "test": PurePosixPath(path).name.startswith("test_"),
            }
        )
    modules = {n["module"]: n["path"] for n in nodes}
    if src_layout:
        modules = {
            **{
                name.removeprefix("src."): path
                for name, path in modules.items()
                if name.startswith("src.")
            },
            **modules,
        }
    edges = []
    for source, target, line in imports:
        dest = modules.get(target) or modules.get(target.rpartition(".")[0])
        if (
            dest
            and (edge := {"source": source, "target": dest, "line": line}) not in edges
        ):
            edges.append(edge)
    return {"commit": commit, "nodes": nodes, "edges": edges, "skipped": warnings}
