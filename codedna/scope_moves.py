"""Find a unique unchanged Python definition across two adjacent Git trees."""

import ast
from copy import copy
from dataclasses import dataclass
from io import BytesIO

from .analysis import files
from .retain import resolve_function
from .store import git

MAX_FILES = 500
MAX_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class Location:
    commit: str
    path: str
    symbol: str
    line: int


def function_shape(node, *, header=False):
    """Ignore the leaf name so a renamed copy also counts against uniqueness."""
    unnamed = copy(node)
    unnamed.name = ""
    if header:
        unnamed.body = []
    return ast.dump(unnamed)


def _sources(repo, sha):
    sources = {}
    total = 0
    for path, oid, size in files(repo, sha):
        if not path.endswith(".py"):
            continue
        total += size
        if (
            len(sources) >= MAX_FILES
            or total > MAX_BYTES
            or size > 250000
            or "\ufffd" in path
        ):
            raise ValueError("Cannot establish uniqueness in a partial Python tree")
        sources[path] = (oid, size)
    return sources


def _blobs(repo, objects):
    """Read each distinct, size-checked blob once, using only object IDs as input."""
    request = "".join(oid + "\n" for oid in objects).encode("ascii")
    stream = BytesIO(git(repo, "cat-file", "--batch", input_bytes=request).stdout)
    for oid, size in objects.items():
        if stream.readline() != f"{oid} blob {size}\n".encode("ascii"):
            raise ValueError("Unexpected Git blob header")
        data = stream.read(size)
        if stream.read(1) != b"\n":
            raise ValueError("Incomplete Git blob")
        yield oid, data


def _definitions(body, prefix=""):
    for node in body:
        if isinstance(node, ast.ClassDef):
            yield from _definitions(node.body, prefix + node.name + ".")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield prefix + node.name, node


def _inspect(data, target, shape):
    tree = ast.parse(data)
    names, matches = set(), []
    scopes = {node: symbol for symbol, node in _definitions(tree.body)}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        symbol = scopes.get(node)
        if symbol is None:
            # Nested and conditional definitions can be copies, never endpoints.
            if function_shape(node) == shape:
                raise ValueError("Competing definition outside a supported scope")
            continue
        if node.name == target.name:
            names.add(symbol)
        if function_shape(node) == shape:
            # Also reject repeated definitions of a name or its enclosing class.
            resolve_function(tree, symbol)
            matches.append((symbol, node.lineno))
    return names, matches


def _locate(sha, sources, index):
    occupied, matches = set(), []
    for path, (oid, _) in sources.items():
        names, found = index[oid]
        occupied.update((path, name) for name in names)
        matches.extend(Location(sha, path, name, line) for name, line in found)
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous definition")
    return matches[0], occupied


def moved_from(repo, commit, path, symbol, target):
    """Require a removed source, a new destination and exactly one match per tree."""
    body = (
        target.body[1:]
        if ast.get_docstring(target, clean=False) is not None
        else target.body
    )
    if sum(1 for stmt in body for _ in ast.walk(stmt)) < 7:
        return None
    parent = git(repo, "rev-parse", "--verify", "--quiet", commit + "^1", check=False)
    if parent.returncode:
        return None
    previous = parent.stdout.decode("ascii").strip()
    try:
        before, after = _sources(repo, previous), _sources(repo, commit)
        if not any(after.get(p) != blob for p, blob in before.items()):
            return None
        objects = dict(before.values())
        objects.update(after.values())
        shape = function_shape(target)
        index = {
            oid: _inspect(data, target, shape) for oid, data in _blobs(repo, objects)
        }
        old, prior = _locate(previous, before, index)
        new, present = _locate(commit, after, index)
    except (ValueError, SyntaxError, RecursionError):
        # A skipped or unreadable source could contain a competing definition.
        return None
    if (
        new != Location(commit, path, symbol, target.lineno)
        or old.symbol.split(".")[-1] != target.name
        or (old.path, old.symbol) in present
        or (path, symbol) in prior
    ):
        return None
    return old
