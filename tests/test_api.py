from fastapi.testclient import TestClient
from test_store import history  # noqa: F401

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
