"""Trace a renamed, edited method through real Git snapshots and mocked closures."""

import ast

import pytest
from fastapi.testclient import TestClient
from test_store import fingerprint

from codedna import code_trace
from codedna.app import app
from codedna.store import Store, git, out
from codedna.verifier import INFERRED, SUPPORTED, UNKNOWN, VERIFIED

ORIGIN = "https://github.com/demo/example"
OLD = """    def convert(self, value):
        cleaned = value.strip()
        encoded = cleaned.encode("utf-8")
        checksum = sum(encoded)
        adjusted = checksum + 4
        bounded = adjusted % 256
        return format(bounded, "02x")
"""
NEW = OLD.replace("convert(", "renamed(").replace("+ 4", "+ 5")


def test_insertion_deletion_and_dominant_rewrite():
    def matches(before, after):
        old = ast.parse("class Signer:\n" + before)
        new = ast.parse("class Signer:\n" + after.replace("convert(", "renamed("))
        return code_trace._previous_symbol((old, []), (new, []), "Signer.renamed")

    extended = OLD.replace("        return", "        audit(bounded)\n        return")
    assert matches(OLD, extended) == "Signer.convert"
    assert matches(extended, OLD) == "Signer.convert"
    assert matches(OLD, OLD + "        audit(value)\n" * 2) is None
    large = OLD.replace("sum(encoded)", "sum([" + "value," * 80 + "])")
    assert matches(OLD, large) is None
    assert matches(large, OLD) is None


def history(tmp_path_factory, monkeypatch, before, after):
    # Keep loose object paths within Git for Windows' path limit.
    tmp_path = tmp_path_factory.mktemp("symbol")
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--template=")

    def commit(content, subject):
        (source / "legacy.py").write_text(content, encoding="utf-8")
        git(source, "add", "legacy.py")
        git(source, "commit", "-m", subject)
        return out(source, "rev-parse", "HEAD")

    parent = commit("class Signer:\n" + OLD.replace("% 256", "% 255"), "Initial")
    fix = commit(before, "Correct conversion (#8)")
    rename = commit(after, "Revise conversion (#10)")
    git(source, "mv", "legacy.py", "signing.py")
    git(source, "commit", "-m", "Move module")
    original = fingerprint(source)
    store = Store(tmp_path / "state")
    monkeypatch.setenv("CODEDNA_STATE", str(store.root))
    key = store.ingest(str(source))["id"]
    repo, head = store.resolve(key)
    git(repo, "config", "remote.origin.url", ORIGIN + ".git")
    pinned = fingerprint(repo)
    commits = {8: fix, 10: rename}
    closures = {8: "Closes #7"}

    def records(slug, numbers):
        assert slug == "demo/example"
        return {
            number: {
                "merged": True,
                "merge_commit_sha": commits[number],
                "html_url": f"{ORIGIN}/pull/{number}",
                "body": closures.get(number, ""),
            }
            for number in numbers
        }

    def trace(repo, selected, number, *, historical, **kwargs):
        assert historical == (selected != head)
        pr = number + 1
        sha = commits[pr]
        assert git(repo, "merge-base", "--is-ancestor", sha, selected).returncode == 0
        return {
            "issue": number,
            "chain": {
                "url": f"{ORIGIN}/issues/{number}",
                "closing_pull_request": {"number": pr, "url": f"{ORIGIN}/pull/{pr}"},
            },
            "decision": {
                "commit": sha,
                "parent": parent if sha == fix else fix,
                "url": f"{ORIGIN}/commit/{sha}",
            },
            "files": [{"path": "legacy.py"}],
        }

    monkeypatch.setattr(code_trace, "public_pull_records", records)
    monkeypatch.setattr(code_trace, "trace", trace)
    client = TestClient(app)

    def ask(symbol, revision=head, *, expected=UNKNOWN):
        response = client.post(
            f"/api/repositories/{key}/ask",
            json={
                "query": f"Trace {symbol} to paired test results.",
                "commit": revision,
            },
        )
        assert response.status_code == 200, response.text
        answer = response.json()
        assert answer["classification"] == expected
        assert fingerprint(source) == original
        assert fingerprint(repo) == pinned
        return {chain["classification"]: chain["nodes"] for chain in answer["chains"]}

    return ask, fix, rename, closures, store, key


def test_edited_rename_keeps_inference_separate_from_closure(
    tmp_path_factory, monkeypatch
):
    ask, fix, rename, closures, store, key = history(
        tmp_path_factory, monkeypatch, "class Signer:\n" + OLD, "class Signer:\n" + NEW
    )
    chains = ask("Signer.renamed")
    assert chains.keys() == {SUPPORTED, INFERRED}
    evidence = chains[SUPPORTED]
    assert [item["kind"] for item in evidence] == [
        "issue",
        "pull_request",
        "commit",
        "code",
    ]
    assert [item["url"] for item in evidence] == [
        f"{ORIGIN}/issues/7",
        f"{ORIGIN}/pull/8",
        f"{ORIGIN}/commit/{fix}",
        f"{ORIGIN}/blob/{fix}/legacy.py#L2",
    ]
    assert evidence[-1]["text"] == "Signer.convert · legacy.py"
    assert evidence[-1]["changes"] == [
        "-        bounded = adjusted % 255",
        "+        bounded = adjusted % 256",
    ]
    assert [
        (node["symbol"], node["commit"], node["path"], node["line"])
        for node in chains[INFERRED]
    ] == [
        ("Signer.convert", fix, "legacy.py", 2),
        ("Signer.renamed", rename, "legacy.py", 2),
    ]

    assert not ask("Signer.renamed", fix)
    assert ask("Signer.convert", fix) == {SUPPORTED: evidence}

    closures[10] = "Closes #9"
    nodes = ask("Signer.renamed")[SUPPORTED]
    assert nodes[0]["url"] == f"{ORIGIN}/issues/9"
    assert nodes[1]["url"] == f"{ORIGIN}/pull/10"
    assert nodes[2]["text"] == rename
    assert nodes[3]["url"] == f"{ORIGIN}/blob/{rename}/legacy.py#L2"
    assert nodes[3]["changes"] == [
        "-    def convert(self, value):",
        "+    def renamed(self, value):",
        "-        adjusted = checksum + 4",
        "+        adjusted = checksum + 5",
    ]

    # A paired observation can verify outcomes, while the rename remains inferred.
    closures.pop(10)
    paired = store.save_report(
        key,
        "unittest",
        {
            "status": "Reconstructed",
            "baseline": fix,
            "omitted": fix,
            "alternative_tree": "a" * 40,
            "tests": {
                "status": "Completed",
                "image": "sha256:" + "b" * 64,
                "suite_commit": fix,
                "baseline": {"status": "Passed", "exit_code": 0},
                "alternative": {"status": "Failed", "exit_code": 1},
            },
        },
    )
    with_tests = ask("Signer.renamed", expected=INFERRED)
    assert with_tests[VERIFIED][-1]["report_id"] == paired["id"]
    assert with_tests[SUPPORTED] == evidence
    assert with_tests[INFERRED] == chains[INFERRED]


@pytest.mark.parametrize(
    "before, after",
    [
        pytest.param(OLD, OLD + NEW, id="old-name-still-present"),
        pytest.param(
            OLD + OLD.replace("convert(", "peer("), NEW, id="two-predecessors"
        ),
        pytest.param(OLD, NEW + NEW.replace("renamed(", "peer("), id="two-successors"),
        pytest.param(
            OLD, NEW.replace("self, value", "self, value, option=False"), id="signature"
        ),
        pytest.param(
            "    def convert(self, value): return value + 1\n",
            "    def renamed(self, value): return value + 2\n",
            id="trivial",
        ),
        pytest.param(OLD, "    pass\nclass Other:\n" + NEW, id="scope-move"),
        pytest.param(
            OLD,
            NEW.replace("value.strip()", "value.lower()")
            .replace("sum(encoded)", "len(encoded)")
            .replace("adjusted % 256", "max(0, adjusted)"),
            id="rewrite",
        ),
    ],
)
def test_uncertain_edited_symbol_stops_before_old_issue(
    tmp_path_factory, monkeypatch, before, after
):
    ask, *_ = history(
        tmp_path_factory,
        monkeypatch,
        "class Signer:\n" + before,
        "class Signer:\n" + after,
    )
    symbol = "Other.renamed" if "class Other:" in after else "Signer.renamed"
    assert not ask(symbol)
