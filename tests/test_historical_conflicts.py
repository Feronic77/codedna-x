"""Check recorded merge resolutions against the original and rebuilt Git stages."""

import pytest
from fastapi.testclient import TestClient
from test_store import fingerprint

from codedna.app import app
from codedna.store import Store, git, out


@pytest.mark.parametrize("case", ["matching", "changed_stage", "unresolved"])
def test_recorded_conflict_review(tmp_path, monkeypatch, case):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--template=")

    def commit(subject, *parents, **files):
        if parents:
            git(source, "read-tree", parents[0])
        for name, body in files.items():
            (source / name).write_bytes(body.encode())
            git(source, "add", name)
        args = [arg for parent in parents for arg in ("-p", parent)]
        tree = out(source, "write-tree")
        return out(source, "commit-tree", tree, *args, "-m", subject)

    root = commit("base", value="zero\n")
    previous = commit("earlier left change", root, value="previous\n")
    unrelated = commit("add unrelated file", previous, omit="unrelated\n")
    left = commit("left edit", unrelated, value="left\n")
    right = commit("right edit", root, value="right\n")
    recorded = "resolved\n"
    if case == "unresolved":
        recorded = "<<<<<<< left\nleft\n=======\nright\n>>>>>>> right\n"
    merge = commit("record merge", left, right, value=recorded, note="extra edit\n")
    tip = commit("later change", merge, tail="downstream\n")
    git(source, "update-ref", "HEAD", tip)
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    monkeypatch.setenv("CODEDNA_STATE", str(store.root))
    key = store.ingest(str(source))["id"]
    repo, _ = store.resolve(key)
    pinned = fingerprint(repo)
    runs = []

    def inspect(lab, baseline, alternative):
        runs.append(baseline)
        assert out(lab, "show", alternative + "^:value") == "resolved"
        assert out(lab, "show", alternative + "^:note") == "extra edit"
        assert out(lab, "show", alternative + ":tail") == "downstream"
        assert out(lab, "rev-parse", alternative + "^^2") == right
        assert out(lab, "ls-tree", "--name-only", alternative + "^") == "note\nvalue"
        assert out(lab, "rev-parse", alternative + "^^1:value") == out(
            repo, "rev-parse", left + ":value"
        )
        return {"status": "Inspected"}

    monkeypatch.setattr("codedna.app.paired", inspect)
    client = TestClient(app)
    url = f"/api/repositories/{key}/experiments"
    # Removing the left edit still conflicts on the same path, with a different blob.
    omit = left if case == "changed_stage" else unrelated
    response = client.post(
        url, json={"omit": omit, "preserve_merges": True, "runner": "unittest"}
    )
    assert response.status_code == 200, response.text
    first = response.json()
    path = f"{url}/{first['report_id']}"
    saved = client.get(path).json()
    assert saved["failed"] == merge and saved["tests"]["status"] == "Not run"
    assert "_retry" not in saved
    assert not runs

    if case == "matching":
        assert saved["status"] == "Merge review required"
        review = saved["merge_review"]
        assert review["can_apply"]
        assert review["matched_conflicts"] == [
            {
                "path": "value",
                "base_blob": out(repo, "rev-parse", root + ":value"),
                "rebuilt_blob": out(repo, "rev-parse", left + ":value"),
                "incoming_blob": out(repo, "rev-parse", right + ":value"),
                "mode": "100644",
            }
        ]
        applied = client.post(path + "/apply-merge-edits", json={})
        assert applied.status_code == 200, applied.text
        result = applied.json()
        assert result["status"] == "Reconstructed"
        assert result["changed"] == ["omit"]
        assert result["approved_merges"] == [
            {"report_id": first["report_id"], "review": review}
        ]
        assert runs == [tip]
    else:
        assert saved["status"] == "Unsupported history"
        assert "conflict" in saved["reason"].lower()
        assert not saved.get("merge_review", {}).get("can_apply")
        assert client.post(path + "/apply-merge-edits", json={}).status_code == 400
        assert not runs
    assert client.get(path).json() == saved
    assert fingerprint(source) == before
    assert fingerprint(repo) == pinned
