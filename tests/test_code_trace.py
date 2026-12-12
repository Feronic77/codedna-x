import ast
from urllib.error import URLError

import pytest

from codedna import code_trace
from codedna.store import Store, git, out


def test_batched_candidate_still_requires_its_exact_merge(monkeypatch):
    def no_rest(*_args):
        raise AssertionError("A successful batch does not need a REST lookup")

    monkeypatch.setattr(code_trace, "_get", no_rest)
    records = {
        8: {
            "merged": True,
            "merge_commit_sha": "a" * 40,
            "html_url": "https://github.com/demo/example/pull/8",
            "body": "Closes #7",
        }
    }
    assert code_trace._pull_issues("demo/example", 8, "b" * 40, records) == []
    assert code_trace._pull_issues("demo/example", 8, "a" * 40, records) == [7]


def test_function_trace_ignores_other_changes_in_same_file(tmp_path, monkeypatch):
    monkeypatch.setattr(code_trace, "public_pull_records", lambda *_: None)
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--template=")
    file = source / "module.py"

    def commit(value, other, subject):
        file.write_text(
            f"class Signer:\n    def convert(self):\n        return {value}\n\n"
            f"def other():\n    return {other}\n",
            encoding="utf-8",
        )
        git(source, "add", "module.py")
        git(source, "commit", "-m", subject)
        return out(source, "rev-parse", "HEAD")

    parent = commit(0, 0, "Initial")
    change = commit(1, 0, "Change conversion (#8)")
    head = commit(1, 1, "Change neighboring function (#9)")
    store = Store(tmp_path / "state")
    key = store.ingest(str(source))["id"]
    repo, _ = store.resolve(key)
    git(repo, "config", "remote.origin.url", "https://github.com/demo/example.git")

    def pull(path):
        assert path == "/repos/demo/example/pulls/8"
        return {
            "merged": True,
            "merge_commit_sha": change,
            "html_url": "https://github.com/demo/example/pull/8",
            "body": "Closes #7",
        }

    def trace(repo, selected, number, *, historical, descriptions, explain_closure):
        assert number == 7
        assert descriptions is False
        assert explain_closure is False
        return {
            "issue": number,
            "chain": {"closing_pull_request": {"number": 8}},
            "decision": {
                "commit": change,
                "parent": parent,
                "url": f"https://github.com/demo/example/commit/{change}",
            },
            "files": [{"path": "module.py"}],
        }

    monkeypatch.setattr(code_trace, "_get", pull)
    monkeypatch.setattr(code_trace, "trace", trace)
    hits, reason, continuation = code_trace.discover(
        repo, head, set(), "Signer.convert", store, key, historical=False
    )
    ((evidence, symbol),) = hits
    assert reason is continuation is None and evidence["decision"]["commit"] == change
    assert symbol["url"].endswith(f"{change}/module.py#L2")
    assert symbol["changes"] == ["-        return 0", "+        return 1"]

    def offline(path):
        raise URLError("offline")

    monkeypatch.setattr(code_trace, "_get", offline)
    file.write_text(
        file.read_text(encoding="utf-8").replace("def convert(", "def renamed("),
        encoding="utf-8",
    )
    git(source, "add", "module.py")
    git(source, "commit", "-m", "Rename conversion")
    renamed = store.ingest(str(source))
    renamed_repo, renamed_head = store.resolve(renamed["id"])
    git(
        renamed_repo,
        "config",
        "remote.origin.url",
        "https://github.com/demo/example.git",
    )
    monkeypatch.setattr(code_trace, "_get", pull)
    hits, reason, continuation = code_trace.discover(
        renamed_repo,
        renamed_head,
        set(),
        "Signer.renamed",
        store,
        renamed["id"],
        historical=False,
    )
    ((evidence, symbol),) = hits
    assert reason is continuation is None and evidence["decision"]["commit"] == change
    assert symbol["text"] == "Signer.convert · module.py"

    monkeypatch.setattr(code_trace, "_get", offline)
    result, reason, continuation = code_trace.discover(
        repo, head, set(), "Signer.convert", store, key, historical=False
    )
    assert result == [] and continuation is None and "No closing issue" in reason

    monkeypatch.setattr(code_trace, "PR_LIMIT", 1)
    monkeypatch.setattr(
        code_trace,
        "_path_history",
        lambda *args: iter(
            [
                (
                    head,
                    "Change neighboring function (#9)",
                    "module.py",
                    "module.py",
                    False,
                ),
                (change, "Change conversion (#8)", "module.py", "module.py", False),
            ]
        ),
    )
    monkeypatch.setattr(
        code_trace,
        "_get",
        lambda path: {} if path.endswith("/9") else pull(path),
    )
    hits, _, continuation = code_trace.discover(
        repo, head, {"module.py"}, None, store, key, historical=False
    )
    assert not hits and continuation == 1
    hits, reason, continuation = code_trace.discover(
        repo,
        head,
        {"module.py"},
        None,
        store,
        key,
        historical=False,
        offset=continuation,
    )
    assert reason is continuation is None
    assert hits[0][0]["decision"]["commit"] == change


def test_symbol_rename_rejects_copies_and_ambiguous_predecessors():
    old = "def old(): return 1\n"
    new = "def new(): return 1\n"
    duplicate = "def duplicate(): return 1\n"

    def previous(before, after):
        return code_trace._previous_symbol(
            (ast.parse(before), []), (ast.parse(after), []), "new"
        )

    assert previous(old, new) == "old"
    assert previous(old, old + new) is None
    assert previous(old + duplicate, new) is None
    assert previous(old, new + duplicate) is None


def test_path_history_crosses_exact_move_but_stops_at_copy(tmp_path):
    git(tmp_path, "init", "--template=")
    original = tmp_path / "module.py"
    original.write_text("def convert():\n    return 1\n", encoding="utf-8")
    git(tmp_path, "add", "module.py")
    git(tmp_path, "commit", "-m", "Add module")
    origin = out(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "mv", "module.py", "moved.py")
    git(tmp_path, "commit", "-m", "Move module")
    move = out(tmp_path, "rev-parse", "HEAD")

    assert list(code_trace._path_history(tmp_path, move, "moved.py")) == [
        (move, "Move module", "moved.py", "module.py", False),
        (origin, "Add module", "module.py", "module.py", False),
    ]

    (tmp_path / "copy.py").write_bytes((tmp_path / "moved.py").read_bytes())
    git(tmp_path, "add", "copy.py")
    git(tmp_path, "commit", "-m", "Copy module")
    copy = out(tmp_path, "rev-parse", "HEAD")
    assert list(code_trace._path_history(tmp_path, copy, "copy.py")) == [
        (copy, "Copy module", "copy.py", "copy.py", False),
    ]

    git(tmp_path, "mv", "moved.py", "ambiguous.py")
    git(tmp_path, "commit", "-m", "Move a duplicated module")
    assert list(code_trace._path_history(tmp_path, "HEAD", "ambiguous.py")) == []


@pytest.mark.parametrize(
    "scenario",
    ["move", "copy", "duplicate", "competing-delete", "replacement", "rewrite"],
)
def test_edited_file_history_requires_a_clear_move(tmp_path, scenario):
    git(tmp_path, "init", "--template=")
    original = tmp_path / "module.py"
    moved = tmp_path / "moved.py"
    source = "def convert():\n    return 1\n\n" + "".join(
        f"VALUE_{index} = {index}\n" for index in range(50)
    )
    original.write_text(source, encoding="utf-8")
    if scenario == "competing-delete":
        (tmp_path / "other.py").write_text("UNRELATED = 5\n", encoding="utf-8")
    if scenario == "duplicate":
        (tmp_path / "duplicate.py").write_text(source, encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Initial source")
    origin = out(tmp_path, "rev-parse", "HEAD")
    if scenario in {"move", "competing-delete", "duplicate", "rewrite"}:
        git(tmp_path, "mv", "module.py", "moved.py")
    if scenario == "competing-delete":
        git(tmp_path, "rm", "other.py")
    if scenario == "replacement":
        git(tmp_path, "rm", "module.py")
        git(tmp_path, "commit", "-m", "Remove module before new implementation")
        moved = original
    edited = (
        "def unrelated():\n    return 'different'\n"
        if scenario == "rewrite"
        else source.replace("return 1", "return 2")
    )
    moved.write_text(edited, encoding="utf-8")
    git(tmp_path, "add", moved.name)
    git(tmp_path, "commit", "-m", "Add edited source")
    head = out(tmp_path, "rev-parse", "HEAD")
    history = list(code_trace._path_history(tmp_path, head, moved.name))
    if scenario == "move":
        assert history == [
            (head, "Add edited source", "moved.py", "module.py", True),
            (origin, "Initial source", "module.py", "module.py", True),
        ]
    else:
        assert all(commit != origin for commit, *_ in history)
