from fastapi.testclient import TestClient
from test_store import history  # noqa: F401

from codedna import decisions
from codedna.app import app


def test_workflow(history, tmp_path, monkeypatch):  # noqa: F811
    source, ids = history
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path / "registry"))
    c = TestClient(app)
    assert c.get("/").status_code == 200
    data = {"source": str(source)}
    assert (
        c.post(
            "/api/repositories", json=data, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    key = c.post("/api/repositories", json=data).json()["id"]
    route = "/api/repositories/" + key
    assert c.get(route + "/history").json()[0]["commit"] == ids[-1]
    assert c.get(route + "/graph", params={"commit": ids[0]}).json()["edges"] == []
    assert c.post(route + "/ask", json={"query": "invoice"}).json()["evidence"]
    experiment = c.post(route + "/experiments", json={"omit": ids[1]}).json()
    assert experiment["changed"] == ["price.py"]
    report_id = experiment["report_id"]
    restored = TestClient(app)
    assert restored.get(route + "/experiments").json()[0]["id"] == report_id
    report = restored.get(f"{route}/experiments/{report_id}").json()
    assert report["schema_version"] == 1
    assert report["baseline"] == ids[-1]
    assert report["alternative_tree"] == experiment["alternative_tree"]
    assert "original_graph" not in report
    other = c.post("/api/repositories", json=data).json()["id"]
    assert (
        restored.get(f"/api/repositories/{other}/experiments/{report_id}").status_code
        == 400
    )

    monkeypatch.delenv("CODEDNA_ENABLE_TESTS", raising=False)
    attempt = c.post(
        route + "/experiments",
        json={"omit": ids[1], "baseline": ids[1], "runner": "pytest"},
    ).json()
    saved = restored.get(f"{route}/experiments/{attempt['report_id']}").json()
    assert saved["mode"] == "pytest"
    assert saved["baseline"] == ids[1]
    assert saved["tests"]["status"] == "Unavailable"

    retained = c.post(
        route + "/experiments",
        json={"retain": {"revision": ids[0], "path": "price.py", "symbol": "total"}},
    ).json()
    saved = restored.get(f"{route}/experiments/{retained['report_id']}").json()
    assert saved["intervention"] == "retain_function"
    assert saved["changed"] == ["price.py"]
    assert saved["function"]["previous"]["commit"] == ids[0]

    reverted = c.post(
        route + "/experiments", json={"revert_decision": ids[1], "baseline": ids[-1]}
    ).json()
    saved = restored.get(f"{route}/experiments/{reverted['report_id']}").json()
    assert saved["intervention"] == "revert_decision"
    assert saved["decision"]["commit"] == ids[1]
    assert saved["changed"] == ["price.py"]


def test_decision_trace(history, tmp_path, monkeypatch):  # noqa: F811
    source, (parent, merge, head) = history
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path / "registry"))
    client = TestClient(app)
    item = client.post("/api/repositories", json={"source": str(source)}).json()
    route = f"/api/repositories/{item['id']}"
    root = "https://github.com/demo/pricing"
    issue, pr, commit = root + "/issues/7", root + "/pull/8", root + "/commit/" + merge
    chain = {
        "url": issue,
        "closing_pull_request": {
            "number": 8,
            "url": pr,
            "merge_commit": {"sha": merge, "url": commit},
        },
    }
    monkeypatch.setattr(
        decisions,
        "lookup",
        lambda repo, selected, query, historical: {
            "evidence": [] if selected == parent else [chain]
        },
    )
    monkeypatch.setattr(
        decisions,
        "_get",
        lambda path: {
            "html_url": issue if "/issues/" in path else pr,
            "title": "Pricing decision",
            "updated_at": "2099-01-01T00:00:00Z",
            "body": "Documented proposal.\n\n```python\nexample()\n```\n\nDocumented reason.",
        },
    )
    report = client.post(route + "/experiments", json={"revert_decision": merge}).json()
    result = client.get(route + "/decisions/7").json()
    assert result["decision"]["parent"] == parent
    assert result["decision"]["commit"] == merge
    assert result["issue_description"]["excerpts"] == [
        "Documented proposal.",
        "Documented reason.",
    ]
    assert result["files"][0]["path"] == "price.py"
    assert result["files"][0]["selected_state"] == "matches_merge"
    assert result["files"][0]["selected_url"] == f"{root}/blob/{head}/price.py"
    assert result["experiments"][0]["id"] == report["report_id"]
    historical = client.get(route + "/decisions/7", params={"commit": merge}).json()
    assert (
        historical["issue_description"] is None and historical["pr_description"] is None
    )
    assert historical["experiments"] == []
    assert (
        client.get(route + "/decisions/7", params={"commit": parent}).json()["status"]
        == "Insufficient evidence"
    )
