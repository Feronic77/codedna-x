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
    assert c.post(route + "/experiments", json={"omit": ids[1]}).json()["changed"] == [
        "price.py"
    ]
