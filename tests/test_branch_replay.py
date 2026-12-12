from fastapi.testclient import TestClient
from test_store import fingerprint

from codedna.app import app
from codedna.replay import experiment
from codedna.store import Store, git, out


def test_rebuild_both_branches(tmp_path, monkeypatch):
    source = tmp_path / "fixture"
    source.mkdir()
    git(source, "init", "--template=")

    def commit(path, *parents):
        (source / path).write_text(path)
        git(source, "add", path)
        tree = out(source, "write-tree")
        args = [arg for parent in parents for arg in ("-p", parent)]
        return out(source, "commit-tree", tree, *args, "-m", path)

    root = commit("base")
    omit = commit("remove", root)
    left = commit("left", omit)
    git(source, "read-tree", omit)
    right = commit("right", omit)
    tree = out(source, "merge-tree", "--write-tree", left, right)
    merge = out(source, "commit-tree", tree, "-p", left, "-p", right, "-m", "join")
    git(source, "read-tree", merge)
    tip = commit("last", merge)
    manual = commit("manual", left, right)
    git(source, "update-ref", "HEAD", tip)
    git(source, "update-ref", "refs/heads/manual", manual)
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    monkeypatch.setenv("CODEDNA_STATE", str(store.root))
    key = store.ingest(str(source))["id"]
    repo, head = store.resolve(key)
    pinned = fingerprint(repo)

    def inspect(lab, baseline, alternative):
        assert baseline == tip
        joined = out(lab, "rev-parse", alternative + "^")
        parents = out(lab, "show", "-s", "--format=%P", joined).split()
        assert len(parents) == 2
        for parent, path in zip(parents, ("left", "right"), strict=True):
            assert out(lab, "rev-parse", parent + "^") == root
            assert out(lab, "ls-tree", "--name-only", parent).split() == ["base", path]
        assert out(lab, "ls-tree", "--name-only", alternative).split() == [
            "base",
            "last",
            "left",
            "right",
        ]
        return {"status": "Inspected"}

    result = experiment(repo, head, omit, inspect, preserve_merges=True)
    assert result["tests"]["status"] == "Inspected"
    assert result["changed"] == ["remove"]
    client = TestClient(app)
    url = f"/api/repositories/{key}/experiments"
    body = {"omit": omit, "preserve_merges": True}
    assert client.post(url, json={**body, "omit_merge": True}).status_code == 400
    saved = client.post(url, json=body).json()
    report = client.get(url + "/" + saved["report_id"]).json()
    entries = {step["original"]: step for step in report["replay"]}
    assert entries[merge]["alternative_parents"] == [
        entries[left]["alternative"],
        entries[right]["alternative"],
    ]
    assert entries[tip]["alternative"] == report["alternative"]
    graph = client.get(url + "/" + saved["report_id"] + "/history").json()
    assert (
        graph["nodes"][1]["alternative_parents"]
        == entries[merge]["alternative_parents"]
    )
    side = experiment(repo, head, right, preserve_merges=True)
    assert side["changed"] == ["right"]
    assert side["replay"][0]["alternative_parents"] == [left, omit]
    stopped = experiment(repo, manual, omit, inspect, preserve_merges=True)
    assert stopped["status"] == "Merge review required"
    assert stopped["merge_review"]["can_apply"]
    assert stopped["tests"]["status"] == "Not run"
    assert stopped["failed"] == manual
    assert fingerprint(repo) == pinned
    assert fingerprint(source) == before


def test_merge_review_retry(tmp_path, monkeypatch):
    source = tmp_path / "review"
    source.mkdir()
    git(source, "init", "--template=")

    def commit(name, content, *parents):
        (source / name).write_bytes(content)
        git(source, "add", name)
        args = [arg for parent in parents for arg in ("-p", parent)]
        return out(source, "commit-tree", out(source, "write-tree"), *args, "-m", name)

    base = commit("base", b"base\n")
    omit = commit("feature", b"feature\n", base)
    left = commit("left", b"left\n", omit)
    git(source, "read-tree", omit)
    right = commit("right", b"right\n", omit)
    tree = out(source, "merge-tree", "--write-tree", left, right)
    git(source, "read-tree", tree)
    conflict = commit("feature", b"edited\n", left, right)
    git(source, "read-tree", tree)
    binary = commit("asset", b"\0data", left, right)
    git(source, "read-tree", tree)
    masked = commit("config", b"token=fixture_value\n", left, right)
    git(source, "read-tree", tree)
    manual = commit("base", b"corrected\n", left, right)
    tip = commit("later", b"later\n", manual)
    git(source, "update-ref", "HEAD", tip)
    git(source, "update-ref", "refs/heads/conflict", conflict)
    git(source, "update-ref", "refs/heads/binary", binary)
    git(source, "update-ref", "refs/heads/masked", masked)
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    monkeypatch.setenv("CODEDNA_STATE", str(store.root))
    key = store.ingest(str(source))["id"]
    repo, head = store.resolve(key)
    pinned = fingerprint(repo)
    client = TestClient(app)
    url = f"/api/repositories/{key}/experiments"
    paused = client.post(url, json={"omit": omit, "preserve_merges": True}).json()
    path = url + "/" + paused["report_id"]
    saved = client.get(path).json()
    assert "_retry" not in saved and saved["tests"]["status"] == "Not run"
    review = saved["merge_review"]
    assert review["automatic_tree"] == tree
    for diff in ("historical_diff", "proposed_diff"):
        assert "+corrected" in review[diff]["files"][0]["diff"]
    stale = dict(review, rebuilt_tree=tree)
    stopped = experiment(
        repo, head, omit, preserve_merges=True, approvals={manual: {"review": stale}}
    )
    assert stopped["status"] == "Merge review required"
    result = client.post(path + "/apply-merge-edits", json={}).json()
    assert result["status"] == "Reconstructed"
    assert result["retry_of"] == paused["report_id"]
    assert result["approved_merges"][0]["review"] == review
    assert result["changed"] == ["feature"]
    assert len(result["replay"][-2]["alternative_parents"]) == 2
    assert client.get(path).json() == saved
    assert (
        client.post(
            url + "/" + result["report_id"] + "/apply-merge-edits", json={}
        ).status_code
        == 400
    )
    for sha in (conflict, binary, masked):
        blocked = experiment(repo, sha, omit, preserve_merges=True)
        assert not blocked["merge_review"]["can_apply"]
        assert "fixture_value" not in str(blocked)
        assert blocked["tests"]["status"] == "Not run"
    assert fingerprint(source) == before
    assert fingerprint(repo) == pinned


def test_new_merge_conflict_requires_separate_resolution(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--template=")

    def commit(value, *parents):
        (source / "value").write_bytes(value)
        git(source, "add", "value")
        args = [arg for parent in parents for arg in ("-p", parent)]
        return out(
            source, "commit-tree", out(source, "write-tree"), *args, "-m", "step"
        )

    root = commit(b"zero\n")
    omit = commit(b"one\n", root)
    left = commit(b"two\n", omit)
    right = commit(b"two\n", root)
    merge = commit(b"two\n", left, right)
    git(source, "update-ref", "HEAD", merge)
    store = Store(tmp_path / "state")
    repo, head = store.resolve(store.ingest(str(source))["id"])
    resolutions = {left: {"value": b"three\n"}}
    conflict = experiment(
        repo, head, omit, preserve_merges=True, resolutions=resolutions
    )
    assert conflict["status"] == "Conflict"
    assert conflict["failed"] == merge
    assert conflict["paths"] == ["value"]
    assert conflict["tests"]["status"] == "Not run"
    resolutions[merge] = {"value": b"four\n"}
    result = experiment(repo, head, omit, preserve_merges=True, resolutions=resolutions)
    assert result["status"] == "Reconstructed"
    first, joined = result["replay"]
    assert joined["alternative_parents"] == [first["alternative"], right]
    assert joined["resolution_context"]["base_tree"] == out(
        repo, "rev-parse", root + "^{tree}"
    )
    resolutions[left] = {"value": b"five\n"}
    retry = experiment(
        repo,
        head,
        omit,
        preserve_merges=True,
        resolutions=resolutions,
        reuse_contexts={merge: joined["resolution_context"]},
    )
    assert retry["status"] == "Conflict" and retry["reuse_mismatch"]
