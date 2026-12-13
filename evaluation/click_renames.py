"""Audit four hand-picked upstream Click renames using only local Git and ASTs."""

import argparse
import ast
import json
import os
from itertools import islice

from codedna.analysis import revision
from codedna.code_trace import _function_history
from codedna.retain import resolve_function
from codedna.store import Store, git, out

SAMPLES = (
    (
        "a1d726b5a244a831533e4d27a5be3975288de698",
        "src/click/_unicodefun.py",
        "_verify_python3_env",
        "_verify_python_env",
    ),
    (
        "988c683963b14ced1b32a8cda9f9b466c32d9df1",
        "src/click/parser.py",
        "normalize_opt",
        "_normalize_opt",
    ),
    (
        "edcd2dc240f7f97ca5ef5b3c1f43c34234e2fee3",
        "tests/test_commands.py",
        "test_base_command",
        "test_custom_parser",
    ),
    (
        "d5e2fbf6774e19db6492a410e0f955d865822736",
        "click/core.py",
        "MultiCommand._make_parser",
        "MultiCommand.make_parser",
    ),
)


def audit(repo, head, commit, path, old, new):
    revision(repo, head, commit)
    parent = out(repo, "rev-parse", commit + "^1")
    expected = []
    for sha, symbol in ((parent, old), (commit, new)):
        tree = ast.parse(git(repo, "cat-file", "blob", f"{sha}:{path}").stdout)
        expected.append((sha, path, symbol, resolve_function(tree, symbol).lineno))

    changes = list(islice(_function_history(repo, commit, path, new), 2))
    if not changes or changes[0].commit != commit:
        raise ValueError(f"Could not locate the pinned change at {commit}")
    change = changes[0]
    observed = [
        (node["commit"], node["path"], node["symbol"], node["line"])
        for pair in change.renames
        for node in pair
    ]
    if not observed and len(changes) == 1 and change.before is None:
        outcome = "abstained"
    elif observed == expected and len(changes) == 2 and changes[1].symbol == old:
        outcome = "matched"
    else:
        outcome = "incorrect"
    return {
        "expected": expected,
        "observed": observed,
        "earlier_change": changes[1].commit if len(changes) == 2 else None,
        "outcome": outcome,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("click_id", help="ID of an existing Click import")
    args = parser.parse_args()
    repo, head = Store(os.getenv("CODEDNA_STATE", ".codedna")).resolve(args.click_id)
    rows = [audit(repo, head, *sample) for sample in SAMPLES]
    print(json.dumps(rows, indent=2))
    if any(row["outcome"] == "incorrect" for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
