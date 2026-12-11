from urllib.error import URLError

from fastapi.testclient import TestClient
from test_store import history  # noqa: F401

from codedna import github_evidence
from codedna.app import app
from codedna.store import Store, git, out


def test_github_citations(history, tmp_path, monkeypatch):  # noqa: F811
    source, commits = history
    state = tmp_path / "registry"
    monkeypatch.setenv("CODEDNA_STATE", str(state))
    store = Store(state)
    record = store.ingest(str(source))
    repo, head = store.resolve(record["id"])
    git(repo, "config", "remote.origin.url", "https://github.com/demo/example.git")
    created = out(repo, "show", "-s", "--format=%cI", head)
    issue = {
        "number": 12,
        "title": "Billing totals",
        "created_at": created,
        "updated_at": "2099-01-01T00:00:00Z",
        "html_url": "https://github.com/demo/example/issues/12",
    }
    pr = {
        **issue,
        "number": 13,
        "title": "Improve billing totals",
        "html_url": "https://github.com/demo/example/pull/13",
        "pull_request": {},
    }

    def upstream(path, query=None):
        if path == "/search/issues":
            assert query["q"] == "repo:demo/example is:pr in:title billing totals"
            return {"items": [pr, {**pr, "html_url": "https://example.org/pull/14"}]}
        assert path == "/repos/demo/example/issues/12"
        return issue

    monkeypatch.setattr(github_evidence, "_get", upstream)
    client = TestClient(app)
    route = f"/api/repositories/{record['id']}/ask"
    result = client.post(route, json={"query": "What is issue #12 about?"}).json()
    assert result["evidence"][0]["url"] == issue["html_url"]
    assert result["evidence"][0]["kind"] == "issue"
    result = client.post(
        route, json={"query": "Find pull requests about billing totals"}
    ).json()
    assert [hit["url"] for hit in result["evidence"]] == [pr["html_url"]]
    assert client.post(route, json={"query": "PR #12"}).json()["evidence"] == []
    older = {"query": "Issue #12", "commit": commits[0]}
    assert client.post(route, json=older).json()["evidence"] == []

    def offline(*args):
        raise URLError("offline")

    monkeypatch.setattr(github_evidence, "_get", offline)
    result = client.post(route, json={"query": "Issue #12"}).json()
    assert result["classification"] == "Insufficient evidence"
    assert result["notice"] == "GitHub records temporarily unavailable."
    assert client.post(route, json={"query": "invoice imports price"}).json()[
        "evidence"
    ]
