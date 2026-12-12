from fastapi.testclient import TestClient
from test_store import history  # noqa: F401

from codedna import decisions
from codedna.app import app
from codedna.store import Store, git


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


def test_guided_conflict_retry(history, tmp_path, monkeypatch):  # noqa: F811
    source, ids = history
    (source / "price.py").write_text("def total(n):\n    return n * 2\n")
    git(source, "add", "price.py")
    git(source, "commit", "-m", "Scale price")
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path / "registry"))
    monkeypatch.delenv("CODEDNA_ENABLE_TESTS", raising=False)
    client = TestClient(app)
    key = client.post("/api/repositories", json={"source": str(source)}).json()["id"]
    route = f"/api/repositories/{key}/experiments"
    attempt = client.post(
        route, json={"omit": ids[1], "runner": "pytest", "suite_commit": ids[-1]}
    ).json()
    saved_url = f"{route}/{attempt['report_id']}"
    saved = client.get(saved_url).json()
    assert saved["status"] == "Conflict"
    assert saved["can_retry"] is True
    assert "_retry" not in saved
    (file,) = saved["conflict_files"]
    assert file["path"] == "price.py"
    assert "<<<<<<<" in file["draft"]
    assert "|||||||" in file["draft"]
    assert "    return n\n=======" in file["draft"].replace("\r\n", "\n")
    for files in ({"other.py": ""}, {"price.py": file["draft"]}):
        assert (
            client.post(saved_url + "/resolve", json={"files": files}).status_code
            == 400
        )
    newline = "\r\n" if "\r\n" in file["draft"] else "\n"
    replacement = {
        "files": {"price.py": f"def total(n):{newline}    return n * 3{newline}"}
    }
    preview = client.post(saved_url + "/preview", json=replacement).json()
    assert preview["baseline"] == saved["baseline"]
    (diff,) = preview["files"]
    assert diff["path"] == "price.py"
    assert "-    return n * 2\n+    return n * 3\n" in diff["diff"].replace(
        "\r\n", "\n"
    )
    assert len(client.get(route).json()) == 1
    assert (
        client.post(
            saved_url + "/resolve",
            json={**replacement, "choices": {"price.py": ["replay", "incoming"]}},
        ).status_code
        == 400
    )
    result = client.post(
        saved_url + "/resolve",
        json={**replacement, "choices": {"price.py": ["custom"]}},
    ).json()
    assert result["status"] == "Reconstructed"
    assert result["retry_of"] == attempt["report_id"]
    assert result["tests"]["status"] == "Unavailable"
    restored = client.get(f"{route}/{result['report_id']}").json()
    (resolution,) = restored["conflict_resolutions"]
    assert resolution["conflict_report"] == attempt["report_id"]
    assert resolution["commit"] == saved["failed"]
    assert resolution["files"] == [
        {
            "path": "price.py",
            "mode": "blocks",
            "blocks": [{"block": 1, "choice": "custom"}],
        }
    ]
    assert restored["final_diff"] == preview
    assert "_reusable" not in restored
    assert "resolutions" not in restored["reuse_settings"]
    reuse = {
        "omit": ids[1],
        "reuse_resolutions_from": result["report_id"],
    }
    reused = client.post(route, json=reuse).json()
    assert reused["status"] == "Reconstructed"
    assert reused["report_id"] != result["report_id"]
    assert reused["alternative_tree"] == result["alternative_tree"]
    assert reused["replay"][-1]["reused_resolution"] is True
    assert reused["conflict_resolutions"] == restored["conflict_resolutions"]
    other = client.post("/api/repositories", json={"source": str(source)}).json()["id"]
    assert (
        client.post(f"/api/repositories/{other}/experiments", json=reuse).status_code
        == 400
    )
    assert client.get(saved_url).json()["status"] == "Conflict"
    assert (
        client.post(
            f"{route}/{result['report_id']}/resolve", json={"files": {}}
        ).status_code
        == 400
    )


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
        lambda repo, selected, query, historical, **kwargs: {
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


def test_verify_claims(history, tmp_path, monkeypatch):  # noqa: F811
    source, (root, _, head) = history
    state = tmp_path / "registry"
    monkeypatch.setenv("CODEDNA_STATE", str(state))
    store = Store(state)
    item = store.ingest(str(source))
    result = {
        "status": "Reconstructed",
        "baseline": head,
        "alternative_tree": "a" * 40,
        "tests": {
            "status": "Completed",
            "image": "sha256:" + "b" * 64,
            "suite_commit": head,
            "baseline": {
                "counts": {"tests": 2, "failures": 0, "errors": 0, "skipped": 0},
                "exit_code": 0,
            },
            "alternative": {
                "counts": {"tests": 2, "failures": 1, "errors": 0, "skipped": 0},
                "exit_code": 1,
            },
        },
    }
    report = store.save_report(item["id"], "pytest", result)
    c = TestClient(app)
    route = f"/api/repositories/{item['id']}/ask"

    def verify(claim, commit=None):
        response = c.post(route, json={"claim": claim, "commit": commit})
        assert response.status_code == 200
        answer = response.json()
        assert answer["classification"] == answer["claims"][0]["classification"]
        return answer

    pair = {
        "kind": "paired_outcome",
        "report_id": report["id"],
        "baseline": "passed",
        "alternative": "failed",
    }
    answer = verify(pair)
    assert answer["classification"] == "Experimentally verified"
    assert answer["evidence"][0]["alternative_exit"] == 1
    assert verify({**pair, "alternative": "passed"})["classification"] == "Contradicted"
    assert verify(pair, root)["classification"] == "Insufficient evidence"
    assert (
        verify({**pair, "report_id": "f" * 32})["classification"]
        == "Insufficient evidence"
    )
    result["tests"]["alternative"]["counts"]["errors"] = 1
    errored = store.save_report(item["id"], "pytest", result)
    assert (
        verify({**pair, "report_id": errored["id"]})["classification"]
        == "Insufficient evidence"
    )

    edge = {"kind": "direct_import", "source": "invoice.py", "target": "price.py"}
    check = verify(edge)
    assert check["classification"] == "Supported by repository evidence"
    assert check["evidence"][0]["line"] == 1
    assert verify({**edge, "kind": "potential_impact"})["classification"] == "Inferred"
    assert verify(edge, root)["classification"] == "Insufficient evidence"
