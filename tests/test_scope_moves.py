"""Trace unchanged definitions across scopes using real Git and a mocked closure."""

from textwrap import indent

import pytest
from fastapi.testclient import TestClient
from test_store import fingerprint

from codedna import code_trace
from codedna.app import app
from codedna.store import Store, git, out
from codedna.verifier import INFERRED, SUPPORTED, UNKNOWN

ROOT = "https://github.com/demo/example"
FUNCTION = """def sign(value):
    cleaned = value.strip()
    encoded = cleaned.encode("utf-8")
    checksum = sum(encoded)
    bounded = checksum % 256
    return format(bounded, "02x")
"""
METHOD = indent(FUNCTION.replace("sign(value)", "sign(self, value)"), "    ")
LEGACY = "class Legacy:\n" + METHOD
SIGNER = "class Signer:\n" + METHOD


def commit(source, subject, **modules):
    for name, content in modules.items():
        path = source / f"{name}.py"
        path.write_bytes(content.encode())
        git(source, "add", path.name)
    git(source, "commit", "-m", subject)
    return out(source, "rev-parse", "HEAD")


@pytest.fixture
def source(tmp_path_factory):
    repo = tmp_path_factory.mktemp("scope") / "source"
    repo.mkdir()
    git(repo, "init", "--template=")
    return repo


def questions(source, fix, monkeypatch):
    original = fingerprint(source)
    store = Store(source.parent / "state")
    monkeypatch.setenv("CODEDNA_STATE", str(store.root))
    key = store.ingest(str(source))["id"]
    repo, head = store.resolve(key)
    git(repo, "config", "remote.origin.url", ROOT + ".git")
    pinned = fingerprint(repo)

    def pulls(slug, numbers):
        assert slug == "demo/example"
        assert set(numbers) <= {8}
        return {
            8: {
                "merged": True,
                "merge_commit_sha": fix,
                "html_url": ROOT + "/pull/8",
                "body": "Closes #7",
            }
        }

    def trace(repo, revision, number, *, historical, **kwargs):
        assert number == 7 and historical == (revision != head)
        assert git(repo, "merge-base", "--is-ancestor", fix, revision).returncode == 0
        return {
            "issue": 7,
            "chain": {
                "url": ROOT + "/issues/7",
                "closing_pull_request": {"number": 8, "url": ROOT + "/pull/8"},
            },
            "decision": {
                "commit": fix,
                "parent": out(repo, "rev-parse", fix + "^"),
                "url": f"{ROOT}/commit/{fix}",
            },
            "files": [{"path": "legacy.py"}],
        }

    monkeypatch.setattr(code_trace, "public_pull_records", pulls)
    monkeypatch.setattr(code_trace, "trace", trace)
    client = TestClient(app)

    def ask(symbol, revision=head):
        response = client.post(
            f"/api/repositories/{key}/ask",
            json={
                "query": f"Trace {symbol} to paired test results.",
                "commit": revision,
            },
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["classification"] == UNKNOWN  # No paired run in the fixture.
        assert fingerprint(source) == original
        assert fingerprint(repo) == pinned
        return result["chains"]

    return ask


def check_trace(chains, fix, symbol, line, moves):
    assert len(chains) == len(moves) + 1
    (evidence,) = [
        chain["nodes"] for chain in chains if chain["classification"] == SUPPORTED
    ]
    assert [item["url"] for item in evidence] == [
        ROOT + "/issues/7",
        ROOT + "/pull/8",
        f"{ROOT}/commit/{fix}",
        f"{ROOT}/blob/{fix}/legacy.py#L{line}",
    ]
    assert evidence[-1]["text"] == f"{symbol} · legacy.py"
    inferred = [
        chain["nodes"] for chain in chains if chain["classification"] == INFERRED
    ]
    assert all(node["kind"] == "lineage" for pair in inferred for node in pair)
    for previous, moved in inferred:
        assert previous["relation"] == "Previous definition"
        assert moved["relation"] == "Moved definition"
    assert [
        tuple((n["commit"], n["path"], n["symbol"], n["line"]) for n in pair)
        for pair in inferred
    ] == moves


def test_method_moves_between_classes_then_modules(source, monkeypatch):
    before = LEGACY + "\nclass Signer:\n    pass\n"
    after = "class Legacy:\n    pass\n\n" + SIGNER
    commit(
        source,
        "Initial",
        legacy=before.replace("% 256", "% 255"),
        signing="VERSION = 1\n",
    )
    fix = commit(source, "Correct checksum (#8)", legacy=before)
    moved = commit(source, "Move method into Signer", legacy=after)
    head = commit(
        source,
        "Extract signing service",
        legacy="class Legacy:\n    pass\n\nclass Signer:\n    pass\n",
        signing="VERSION = 1\n\n" + SIGNER,
    )
    ask = questions(source, fix, monkeypatch)
    old = (fix, "legacy.py", "Legacy.sign", 2)
    intermediate = (moved, "legacy.py", "Signer.sign", 5)
    current = (head, "signing.py", "Signer.sign", 4)
    assert not ask("Signer.sign", fix)
    check_trace(ask("Legacy.sign", fix), fix, "Legacy.sign", 2, [])
    check_trace(ask("Signer.sign", moved), fix, "Legacy.sign", 2, [(old, intermediate)])
    check_trace(
        ask("Signer.sign"),
        fix,
        "Legacy.sign",
        2,
        [(old, intermediate), (intermediate, current)],
    )


def test_function_moves_into_new_module(source, monkeypatch):
    prefix = "VERSION = 1\n\n"
    commit(source, "Initial", legacy=prefix + FUNCTION.replace("% 256", "% 255"))
    fix = commit(source, "Correct checksum (#8)", legacy=prefix + FUNCTION)
    head = commit(source, "Extract signing", legacy=prefix, signing=FUNCTION)
    ask = questions(source, fix, monkeypatch)
    move = ((fix, "legacy.py", "sign", 3), (head, "signing.py", "sign", 1))
    check_trace(ask("sign"), fix, "sign", 3, [move])
    check_trace(ask("sign in signing.py"), fix, "sign", 3, [move])
    assert not ask("missing in legacy.py", fix)


def test_incomplete_scans_and_history_limits_stop_the_trace(source, monkeypatch):
    from codedna import scope_moves

    commit(source, "Initial", legacy=LEGACY.replace("% 256", "% 255"))
    fix = commit(source, "Correct checksum (#8)", legacy=LEGACY)
    commit(source, "Move", legacy="VERSION = 1\n", signing=SIGNER)
    ask = questions(source, fix, monkeypatch)
    for module, name, limit in (
        (scope_moves, "MAX_FILES", 1),
        (scope_moves, "MAX_BYTES", 12),
        (code_trace, "HISTORY_LIMIT", 1),
        (code_trace, "MAX_SCOPE_MOVES", 0),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(module, name, limit)
            assert not ask("Signer.sign")
    assert ask("Signer.sign")


def test_selecting_a_copy_by_path_does_not_inherit_the_original_issue(
    source, monkeypatch
):
    commit(source, "Initial", legacy=SIGNER.replace("% 256", "% 255"))
    fix = commit(source, "Correct checksum (#8)", legacy=SIGNER)
    commit(
        source, "Copy signing class", legacy=SIGNER + "\nVERSION = 2\n", signing=SIGNER
    )
    ask = questions(source, fix, monkeypatch)
    check_trace(ask("Signer.sign in legacy.py"), fix, "Signer.sign", 2, [])
    assert not ask("Signer.sign in signing.py")


@pytest.mark.parametrize(
    "before, after",
    [
        pytest.param(LEGACY, LEGACY + SIGNER, id="copy"),
        pytest.param(
            LEGACY,
            LEGACY.replace("% 256", "% 128") + SIGNER,
            id="changed-original-remains",
        ),
        pytest.param(LEGACY + "class Peer:\n" + METHOD, SIGNER, id="two-sources"),
        pytest.param(LEGACY, SIGNER + "class Peer:\n" + METHOD, id="two-destinations"),
        pytest.param(LEGACY, SIGNER + "if flag:\n" + METHOD, id="conditional-copy"),
        pytest.param(
            LEGACY, SIGNER + METHOD.replace("sign(", "alias("), id="renamed-copy"
        ),
        pytest.param(LEGACY, SIGNER.replace("% 256", "% 128"), id="body-edit"),
        pytest.param(
            LEGACY,
            SIGNER.replace("self, value", "self, value, strict=False"),
            id="signature",
        ),
        pytest.param(LEGACY.replace("sign(", "checksum("), SIGNER, id="rename"),
        pytest.param(
            "class Legacy:\n    def sign(self, value): return value\n",
            "class Signer:\n    def sign(self, value): return value\n",
            id="trivial",
        ),
    ],
)
def test_uncertain_scope_moves_stop_before_the_older_issue(
    source, monkeypatch, before, after
):
    commit(source, "Initial", legacy=LEGACY.replace("% 256", "% 255"))
    fix = commit(source, "Correct checksum (#8)", legacy=before)
    commit(source, "New signer", legacy=after)
    ask = questions(source, fix, monkeypatch)
    assert not ask("Signer.sign")
