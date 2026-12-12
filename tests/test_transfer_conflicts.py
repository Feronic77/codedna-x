"""Exercise historical edits separately from ordinary replay resolutions."""

import pytest
from fastapi.testclient import TestClient
from test_store import fingerprint

from codedna.app import app
from codedna.store import Store, git, out


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path / "state"))
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init", "--template=")
    return repo


def commit(repo, label, value, *parents):
    if value is None:
        git(repo, "read-tree", "--empty")
    else:
        (repo / "value").write_bytes(value.encode())
        git(repo, "add", "value")
    args = [arg for parent in parents for arg in ("-p", parent)]
    return out(repo, "commit-tree", out(repo, "write-tree"), *args, "-m", label)


def post(client, path, **payload):
    response = client.post(path, json=payload)
    assert response.status_code == 200, response.text
    report = response.json()
    assert not any(key.startswith("_") for key in report)
    return report


def test_same_merge_needs_independent_resolutions(source, tmp_path, monkeypatch):
    root = commit(source, "root", "zero\n")
    omit = commit(source, "omit", "one\n", root)
    left = commit(source, "left", "two\n", omit)
    right = commit(source, "right", "two\n", root)
    merge = commit(source, "recorded merge edit", "recorded\n", left, right)
    tip = commit(source, "downstream edit", "later\n", merge)
    git(source, "update-ref", "HEAD", tip)
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    key = store.ingest(str(source))["id"]
    repo, _ = store.resolve(key)
    pinned = fingerprint(repo)
    client = TestClient(app)
    url = f"/api/repositories/{key}/experiments"
    runs = []

    def inspect(lab, baseline, alternative):
        runs.append(baseline)
        assert out(lab, "show", alternative + ":value") == "final"
        assert out(lab, "show", alternative + "^:value") == "reviewed"
        assert out(lab, "show", alternative + "^^1:value") == "left replacement"
        assert out(lab, "rev-parse", alternative + "^^2") == right
        return {"status": "Inspected"}

    monkeypatch.setattr("codedna.app.paired", inspect)
    # Both historical parents agreed. Changing the left branch during replay
    # creates a parent conflict and then a second conflict with the recorded edit.
    first = post(
        client,
        url,
        omit=omit,
        preserve_merges=True,
        runner="unittest",
        resolutions={left: {"value": "left replacement\n"}},
    )
    assert first["status"] == "Conflict" and first["failed"] == merge
    transfer = post(
        client,
        f"{url}/{first['report_id']}/resolve",
        files={"value": "rebuilt\n"},
        choices={"value": ["custom"]},
    )
    assert transfer["status"] == "Merge review required"
    review = transfer["merge_review"]
    assert review["commit"] == merge
    assert review["can_resolve"] and not review["can_apply"]
    (file,) = review["conflict_files"]
    assert file["path"] == "value" and not file["allow_delete"]
    draft = file["draft"].replace("\r\n", "\n")
    assert "rebuilt\n|||||||" in draft
    assert "two\n=======" in draft
    assert "recorded\n>>>>>>>" in draft
    path = f"{url}/{transfer['report_id']}"
    resolve = path + "/resolve-merge-edits"
    assert client.post(path + "/apply-merge-edits", json={}).status_code == 400
    for invalid in [
        {"files": {}},
        {"files": {"../other": "x"}},
        {"files": {"value": draft}},
        {"files": {"value": "token=fixture_value"}},
        {"files": {"value": "binary\0content"}},
        {"files": {"value": "x" * (128 * 1024 + 1)}},
        {"files": {"value": None}, "choices": {"value": "delete"}},
        {"files": {"value": "x"}, "choices": {"value": ["custom", "custom"]}},
    ]:
        assert client.post(resolve, json=invalid).status_code == 400
    assert len(store.report_list(key)) == 2
    proposal = post(
        client, resolve, files={"value": "reviewed\n"}, choices={"value": ["custom"]}
    )
    assert proposal["status"] == "Merge review required"
    proposed = proposal["merge_review"]
    assert proposed["can_apply"]
    assert "-rebuilt\n+reviewed" in proposed["proposed_diff"]["files"][0]["diff"]
    audit = proposed["resolution"]
    assert audit["conflict_report"] == transfer["report_id"]
    assert audit["files"][0]["blocks"] == [{"block": 1, "choice": "custom"}]
    assert client.get(path).json()["merge_review"] == review
    proposal_url = f"{url}/{proposal['report_id']}"
    assert not any(key.startswith("_") for key in client.get(proposal_url).json())

    stale = store.report(key, proposal["report_id"], include_retry=True)
    stale.pop("id")
    stale["merge_review"]["proposed_tree"] = "0" * 40
    stale_id = store.save_report(key, "unittest", stale)["id"]
    paused = post(client, f"{url}/{stale_id}/apply-merge-edits")
    assert paused["status"] == "Merge review required"
    assert not paused.get("approved_merges")
    downstream = post(client, proposal_url + "/apply-merge-edits")
    assert downstream["status"] == "Conflict" and downstream["failed"] == tip
    assert not runs
    final = post(
        client, f"{url}/{downstream['report_id']}/resolve", files={"value": "final\n"}
    )
    assert final["status"] == "Reconstructed"
    assert runs == [tip]
    assert final["approved_merges"] == [
        {"report_id": proposal["report_id"], "review": proposed}
    ]
    assert [item["commit"] for item in final["conflict_resolutions"]] == [merge, tip]
    assert fingerprint(source) == before
    assert fingerprint(repo) == pinned


@pytest.mark.parametrize("deleted_side", ["rebuilt", "recorded"])
def test_deleted_path_can_be_kept_empty_or_removed(source, deleted_side):
    root = commit(source, "root", None if deleted_side == "rebuilt" else "kept\n")
    omit = commit(source, "change value", "base\n", root)
    left = commit(source, "left", "base\n", omit)
    right = commit(source, "right", "base\n", omit)
    merge = commit(
        source,
        "edit value",
        None if deleted_side == "recorded" else "kept\n",
        left,
        right,
    )
    git(source, "update-ref", "HEAD", merge)
    client = TestClient(app)
    key = post(client, "/api/repositories", source=str(source))["id"]
    url = f"/api/repositories/{key}/experiments"
    paused = post(client, url, omit=omit, preserve_merges=True)
    (file,) = paused["merge_review"]["conflict_files"]
    assert file["allow_delete"] and file["deleted_side"] == deleted_side
    assert file["draft"].strip() == "kept"
    path = f"{url}/{paused['report_id']}/resolve-merge-edits"
    empty_tree = out(
        source, "rev-parse", (root if deleted_side == "rebuilt" else merge) + "^{tree}"
    )
    for value, choice in [(None, "delete"), ("", "full_file")]:
        proposal = post(client, path, files={"value": value}, choices={"value": choice})
        review = proposal["merge_review"]
        assert review["resolution"]["files"] == [{"path": "value", "mode": choice}]
        final = post(client, f"{url}/{proposal['report_id']}/apply-merge-edits")
        assert final["status"] == "Reconstructed"
        assert final["alternative_tree"] == review["proposed_tree"]
        if value is None:
            assert final["alternative_tree"] == empty_tree
        else:
            assert review["proposed_diff"]["files"][0]["new_mode"] == "100644"
            assert final["alternative_tree"] != empty_tree
