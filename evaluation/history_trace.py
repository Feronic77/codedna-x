"""Run the live GitHub trace benchmark with an empty experiment registry."""

import argparse
import ast
import gc
import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from fastapi.testclient import TestClient

from codedna.app import app
from codedna.store import Store, git, out
from codedna.verifier import INFERRED, SUPPORTED, UNKNOWN

REPOSITORIES = (
    {
        "name": "click",
        "revision": "f36d58bbd7f188178de2d4fe1d0292c510375ca7",
        "merge": "150d1071d69c5cdad7de78590013ffe56cf9e3bb",
        "issue": 3571,
        "pr": 3769,
        "path": "src/click/_termui_impl.py",
        "symbol": "ProgressBar.render_finish",
        "line": 156,
        "unrelated": "src/click/parser.py",
    },
    {
        "name": "itsdangerous",
        "revision": "672971d66a2ef9f85151e53283113f33d642dabd",
        "merge": "1a9b8d1f9968eb248bda69f39d373a6330b692ba",
        "issue": 150,
        "pr": 151,
        "path": "src/itsdangerous/timed.py",
        "symbol": "TimestampSigner.timestamp_to_datetime",
        "line": 30,
        "unrelated": "src/itsdangerous/encoding.py",
    },
)


def cases(label, repo):
    revision, issue, path, symbol, unrelated = (
        label[key] for key in ("revision", "issue", "path", "symbol", "unrelated")
    )
    parent = out(repo, "rev-parse", label["merge"] + "^1")
    return (
        (
            "issue",
            revision,
            f"Trace issue #{issue} through {path} to paired test results",
            "code",
        ),
        ("file", revision, f"Trace {path} to paired test results", "code"),
        ("function", revision, f"Trace {symbol} to paired test results", "code"),
        (
            "pre-closure",
            parent,
            f"Trace issue #{issue} through {path} to paired test results",
            "none",
        ),
        (
            "unrelated",
            revision,
            f"Trace issue #{issue} through {unrelated} to paired test results",
            "closure",
        ),
        (
            "missing",
            revision,
            "Trace MissingExample.nonexistent_method to paired test results",
            "none",
        ),
    )


def fixture_method(content, symbol):
    scope, name = symbol.rsplit(".", 1)
    matches = [
        method
        for cls in ast.parse(content).body
        if isinstance(cls, ast.ClassDef) and cls.name == scope
        for method in cls.body
        if isinstance(method, ast.FunctionDef) and method.name == name
    ]
    return matches[0] if len(matches) == 1 else None


def rename_fixture(
    store,
    repo,
    label,
    slug,
    *,
    edited_move=False,
    edited_symbol=False,
    scope_move=False,
):
    """Build a controlled file move on a pinned upstream tree without a checkout."""
    local = store.root / f"{label['name']}-rename-fixture"
    shutil.copytree(repo, local / ".git")
    old, revision = label["path"], label["revision"]
    new = old.removesuffix(".py") + "_renamed.py"
    git(local, "config", "core.bare", "false")
    git(local, "read-tree", revision)
    entry = out(local, "ls-tree", revision, "--", old)
    mode, _, blob = entry.split("\t")[0].split()
    body = git(local, "cat-file", "blob", blob).stdout
    if edited_move:
        body += b"\n# Controlled file move with an accompanying edit.\n"
        blob = (
            git(local, "hash-object", "-w", "--stdin", input_bytes=body)
            .stdout.decode()
            .strip()
        )
    git(local, "update-index", "--force-remove", "--", old)
    git(local, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{new}")
    stamp = int(out(local, "show", "-s", "--format=%ct", revision)) + 1

    def commit_index(parent, timestamp, message):
        tree = out(local, "write-tree")
        identity = f"CodeDNA benchmark <benchmark@localhost> {timestamp} +0000"
        return (
            git(
                local,
                "hash-object",
                "-w",
                "-t",
                "commit",
                "--stdin",
                input_bytes=(
                    f"tree {tree}\nparent {parent}\nauthor {identity}\n"
                    f"committer {identity}\n\n{message}\n"
                ).encode(),
            )
            .stdout.decode()
            .strip()
        )

    commit = commit_index(revision, stamp, "Move the benchmark Python file")
    scope, name = label["symbol"].rsplit(".", 1)
    renamed = name + "_renamed"
    edited, count = re.subn(
        rb"(?m)^(\s*def )" + name.encode() + rb"(?=\()",
        rb"\g<1>" + renamed.encode(),
        body,
    )
    assert count == 1

    def update_source(content, path=new):
        oid = (
            git(local, "hash-object", "-w", "--stdin", input_bytes=content)
            .stdout.decode()
            .strip()
        )
        git(local, "update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}")

    update_source(edited)
    rename_commit = commit_index(commit, stamp + 1, "Rename the benchmark function")
    questions = (
        ("renamed-file", commit, f"Trace {new} to paired test results", "code"),
        (
            "moved-function",
            commit,
            f"Trace {label['symbol']} to paired test results",
            "code",
        ),
        (
            "renamed-function",
            rename_commit,
            f"Trace {scope}.{renamed} to paired test results",
            "code",
        ),
    )
    head = rename_commit
    expected = "code"
    if edited_symbol:
        changed = renamed + "_edited"
        definition = f"def {renamed}(".encode()
        assert edited.count(definition) == 1
        before, after = edited.split(definition)
        if label["name"] == "click":
            old_value, new_value = (
                b"self._completed_intervals = 0",
                b"self._completed_intervals = 1",
            )
        else:
            old_value, new_value = b"tz=timezone.utc", b"tz=timezone.max"
            expected = "none"
        assert old_value in after.split(b"\n    def ", 1)[0]
        edited = (
            before + f"def {changed}(".encode() + after.replace(old_value, new_value, 1)
        )
        update_source(edited)
        head = commit_index(
            rename_commit, stamp + 2, "Rename and edit the benchmark function"
        )
        questions += (
            (
                "edited-function",
                head,
                f"Trace {scope}.{changed} to paired test results",
                expected,
            ),
        )
        renamed = changed
    if scope_move:
        method = fixture_method(edited, f"{scope}.{renamed}")
        assert method and not method.decorator_list
        lines = edited.splitlines(keepends=True)
        start, end = method.lineno - 1, method.end_lineno
        definition = b"".join(lines[start:end])
        update_source(b"".join(lines[:start] + lines[end:]))
        package = new.rsplit("/", 1)[0]
        update_source(b"class Relocated:\n" + definition, f"{package}/relocated.py")
        head = commit_index(
            head, stamp + 3, "Move the method to a different class and module"
        )
        questions += (
            (
                "scope-move",
                head,
                f"Trace Relocated.{renamed} to paired test results",
                expected,
            ),
        )
        # The copy is a later child so it cannot make the earlier move ambiguous.
        update_source(b"class Duplicated:\n" + definition, f"{package}/duplicated.py")
        head = commit_index(head, stamp + 4, "Copy the method and keep its source")
        questions += (
            (
                "scope-copy",
                head,
                f"Trace Duplicated.{renamed} to paired test results",
                "none",
            ),
        )
    git(local, "update-ref", "HEAD", head)
    item = store.ingest(str(local))
    managed, _ = store.resolve(item["id"])
    git(managed, "config", "remote.origin.url", slug)
    return item, managed, questions


def expected_lineage(repo, label, case):
    """List expected transitions oldest first, independently of the returned chains."""
    name, revision, question, expected = case
    if expected != "code" or name not in {"edited-function", "scope-move"}:
        return []
    path = label["path"].removesuffix(".py") + "_renamed.py"
    renamed = label["symbol"] + "_renamed"
    steps = []
    if name == "scope-move":
        moved = question.split()[1]
        parent = out(repo, "rev-parse", revision + "^1")
        source = label["symbol"].split(".")[0] + "." + moved.split(".")[1]
        destination = path.rsplit("/", 1)[0] + "/relocated.py"
        steps.append(
            ((parent, path, source), (revision, destination, moved), "Moved definition")
        )
        if source == renamed:
            return steps
        revision = parent
    parent = out(repo, "rev-parse", revision + "^1")
    steps.insert(
        0,
        (
            (parent, path, renamed),
            (revision, path, renamed + "_edited"),
            "Renamed definition",
        ),
    )
    return steps


def audit_symbol_chain(repo, step, nodes):
    """Verify both inferred endpoints against the fixture's local Git objects."""
    if len(nodes) != 2:
        return False
    previous, current, relation = step
    methods = []
    for node, (sha, path, symbol), role in zip(
        nodes, (previous, current), ("Previous definition", relation), strict=True
    ):
        if (
            node["kind"] != "lineage"
            or node.get("relation") != role
            or node.get("commit") != sha
            or node.get("path") != path
            or node.get("symbol") != symbol
            or node.get("url")
        ):
            return False
        method = fixture_method(git(repo, "show", f"{sha}:{path}").stdout, symbol)
        if method is None or method.lineno != node.get("line"):
            return False
        methods.append(ast.dump(method))
    return relation != "Moved definition" or methods[0] == methods[1]


def score(repo, label, slug, case, answer):
    name, revision, question, expected = case
    code_url = f"{slug}/blob/{label['merge']}/{quote(label['path'])}"
    prefix = [
        ("issue", f"{slug}/issues/{label['issue']}"),
        ("pull_request", f"{slug}/pull/{label['pr']}"),
        ("commit", f"{slug}/commit/{label['merge']}"),
    ]
    closure = [*prefix]
    valid = []
    lineage = expected_lineage(repo, label, case)
    inferred_count = 0
    file_only = name in {"file", "renamed-file"}
    required_issues = {label["issue"]}
    if file_only and label["name"] == "itsdangerous":
        required_issues.add(347)
    seen_issues = set()
    for chain in answer.get("chains", []):
        nodes = chain["nodes"]
        if chain.get("classification") == INFERRED:
            valid.append(
                inferred_count < len(lineage)
                and audit_symbol_chain(repo, lineage[inferred_count], nodes)
            )
            inferred_count += 1
            continue
        links = [(node["kind"], node.get("url")) for node in nodes]
        if file_only:
            valid.append(audit_file_chain(repo, label, slug, nodes))
            if valid[-1]:
                seen_issues.add(int(nodes[0]["url"].rsplit("/", 1)[-1]))
            continue
        if links == closure:
            valid.append(expected == "closure")
            continue
        if len(nodes) != 4 or links[:3] != prefix or expected != "code":
            valid.append(False)
            continue
        code = nodes[-1]
        suffix = (code.get("url") or "").removeprefix(code_url)
        source = out(repo, "show", f"{label['merge']}:{label['path']}").splitlines()
        line = (
            int(suffix[2:]) if suffix.startswith("#L") and suffix[2:].isdigit() else 0
        )
        valid.append(
            code["kind"] == "code"
            and code["path"] == label["path"]
            and code["commit"] == label["merge"]
            and code["diff_url"] == prefix[-1][1]
            and (
                not lineage
                or (
                    chain["classification"] == SUPPORTED
                    and code["text"] == f"{label['symbol']} · {label['path']}"
                    and code["url"] == f"{code_url}#L{label['line']}"
                )
            )
            and (not suffix or 1 <= line <= len(source))
            and (
                not (name.endswith("function") or lineage)
                or (
                    line == label["line"]
                    and f"def {label['symbol'].split('.')[-1]}(" in source[line - 1]
                )
            )
        )
    abstained = answer["classification"] == UNKNOWN
    chains_correct = not valid if expected == "none" else bool(valid) and all(valid)
    if lineage:
        chains_correct = (
            chains_correct
            and inferred_count == len(lineage)
            and len(valid) == len(lineage) + 1
        )
    if file_only:
        choices = answer.get("trace_choices", [])
        chains_correct = chains_correct and required_issues <= seen_issues
        if len(seen_issues) > 1:
            chains_correct = (
                chains_correct
                and {choice["issue"] for choice in choices} == seen_issues
            )
    row = {
        "case": name,
        "revision": revision,
        "question": question,
        "expected": expected,
        "passed": abstained and chains_correct,
        "abstained": abstained,
        "correct_chains": sum(valid),
        "returned_chains": len(valid),
        "answer": answer["answer"],
        "trace_choices": answer.get("trace_choices", []),
        "citations": [
            [{"kind": node["kind"], "url": node.get("url")} for node in chain["nodes"]]
            for chain in answer.get("chains", [])
        ],
    }
    if name in {"edited-function", "scope-move", "scope-copy"}:
        row["chain_classifications"] = [
            chain["classification"] for chain in answer.get("chains", [])
        ]
        row["lineage"] = [
            node
            for chain in answer.get("chains", [])
            if chain["classification"] == INFERRED
            for node in chain["nodes"]
        ]
    return row


def audit_file_chain(repo, label, slug, nodes):
    if [node["kind"] for node in nodes] != ["issue", "pull_request", "commit", "code"]:
        return False
    issue, pull, commit, code = nodes
    number = issue["url"].removeprefix(f"{slug}/issues/")
    pr = pull["url"].removeprefix(f"{slug}/pull/")
    if not number.isdecimal() or not pr.isdecimal():
        return False
    if issue["text"] != f"Issue #{number}" or pull["text"] != f"PR #{pr}":
        return False
    sha = code["commit"]
    if (
        commit["text"] != sha
        or commit["url"] != f"{slug}/commit/{sha}"
        or code["path"] != label["path"]
    ):
        return False
    if int(number) == label["issue"] and (int(pr), sha) != (
        label["pr"],
        label["merge"],
    ):
        return False
    if (
        label["name"] == "itsdangerous"
        and number == "347"
        and (pr, sha) != ("374", "385c0eb7501b121b1fddafe19c547073f5a458a0")
    ):
        return False
    if git(
        repo, "merge-base", "--is-ancestor", sha, label["revision"], check=False
    ).returncode:
        return False
    path = label["path"]
    if out(repo, "diff", "--name-only", sha + "^1", sha, "--", path) != path:
        return False
    source = out(repo, "show", f"{sha}:{path}").splitlines()
    root = f"{slug}/blob/{sha}/{quote(path)}"
    suffix = code["url"].removeprefix(root)
    return bool(source) and (
        not suffix
        or (
            suffix.startswith("#L")
            and suffix[2:].isdigit()
            and 1 <= int(suffix[2:]) <= len(source)
        )
    )


def evaluate(*, edited_move=False, edited_symbol=False, scope_move=False):
    from pytest import MonkeyPatch

    with (
        TemporaryDirectory(prefix="codedna-trace-benchmark-") as root,
        MonkeyPatch.context() as env,
    ):
        env.setenv("CODEDNA_STATE", root)
        store = Store(root)
        results = {}
        with TestClient(app) as client:
            for label in REPOSITORIES:
                name = label["name"]
                slug = f"https://github.com/pallets/{name}"
                item = store.ingest(slug)
                repo, head = store.resolve(item["id"])
                assert not git(
                    repo, "merge-base", "--is-ancestor", label["revision"], head
                ).returncode
                fixture, fixture_repo, rename_cases = rename_fixture(
                    store,
                    repo,
                    label,
                    slug,
                    edited_move=edited_move,
                    edited_symbol=edited_symbol,
                    scope_move=scope_move,
                )
                rows = []
                for imported, source, questions in (
                    (item, repo, cases(label, repo)),
                    (fixture, fixture_repo, rename_cases),
                ):
                    for case in questions:
                        _, revision, question, _ = case
                        response = client.post(
                            f"/api/repositories/{imported['id']}/ask",
                            json={"commit": revision, "query": question},
                        )
                        response.raise_for_status()
                        answer = response.json()
                        row = score(source, label, slug, case, answer)
                        if (
                            edited_move
                            and imported is fixture
                            and row["expected"] == "code"
                        ):
                            notes = [
                                chain["text"]
                                for chain in answer.get("chains", [])
                                if chain["nodes"][-1]["kind"] == "code"
                            ]
                            row["edited_move_noted"] = any(
                                "inferred from Git similarity" in note for note in notes
                            )
                            row["passed"] &= row["edited_move_noted"]
                        rows.append(row)
                        print(
                            name,
                            row["case"],
                            "pass" if row["passed"] else row["answer"],
                            flush=True,
                        )
                results[name] = {"imported_head": head, "labels": label, "cases": rows}
        # sqlite connection context managers commit but close on collection.
        # Collect the request-local connections before Windows removes the registry.
        gc.collect()
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--edited-move", action="store_true")
    parser.add_argument(
        "--edited-symbol",
        action="store_true",
        help="Add a long-method rename with a small edit and a one-statement abstention control.",
    )
    parser.add_argument(
        "--scope-move",
        action="store_true",
        help="Move a method to a new class in another module, then test a copy that keeps its source.",
    )
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(
            evaluate(
                edited_move=args.edited_move,
                edited_symbol=args.edited_symbol,
                scope_move=args.scope_move,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
