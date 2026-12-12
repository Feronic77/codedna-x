from fastapi.testclient import TestClient
from test_store import history  # noqa: F401

from codedna import multihop
from codedna.app import app
from codedna.store import Store


def test_multihop_temporal_join(history, tmp_path, monkeypatch):  # noqa: F811
    source, (parent, merge, head) = history
    state = tmp_path / "registry"
    monkeypatch.setenv("CODEDNA_STATE", str(state))
    store = Store(state)
    item = store.ingest(str(source))
    key = item["id"]
    root = "https://github.com/demo/example"
    decision = {"commit": merge, "parent": parent, "url": f"{root}/commit/{merge}"}
    monkeypatch.setattr(
        multihop,
        "trace",
        lambda *args, **kwargs: {
            "chain": {
                "url": f"{root}/issues/7",
                "closing_pull_request": {"number": 8, "url": f"{root}/pull/8"},
            },
            "decision": decision,
            "files": [
                {"path": "price.py", "merge_url": f"{root}/blob/{merge}/price.py"}
            ],
        },
    )
    result = {
        "status": "Reconstructed",
        "baseline": merge,
        "omitted": merge,
        "alternative_tree": "a" * 40,
        "tests": {
            "status": "Completed",
            "image": "sha256:" + "b" * 64,
            "suite_commit": merge,
            "baseline": {"status": "Passed", "exit_code": 0},
            "alternative": {"status": "Failed", "exit_code": 1},
        },
    }
    matched = store.save_report(key, "unittest", result)
    store.save_report(key, "unittest", {**result, "omitted": parent})
    later_suite = store.save_report(
        key, "unittest", {**result, "tests": {**result["tests"], "suite_commit": head}}
    )
    client = TestClient(app)
    route = f"/api/repositories/{key}/ask"
    question = {"query": "Trace issue #7 through price.py to paired test results."}
    response = client.post(route, json={**question, "commit": merge}).json()
    assert response["classification"] == "Supported by repository evidence"
    code, experiment = response["chains"]
    assert [n["kind"] for n in code["nodes"]] == [
        "issue",
        "pull_request",
        "commit",
        "code",
    ]
    assert code["nodes"][-1]["url"].endswith("#L2")
    assert "+    return n" in code["nodes"][-1]["changes"]
    assert experiment["classification"] == "Experimentally verified"
    assert experiment["nodes"][-1]["report_id"] == matched["id"]
    at_head = client.post(route, json=question).json()["chains"]
    assert {chain["nodes"][-1]["report_id"] for chain in at_head[1:]} == {
        matched["id"],
        later_suite["id"],
    }
    absent = client.post(
        route,
        json={"query": "Trace issue #7 through missing.py to paired test results."},
    ).json()
    assert absent["classification"] == "Insufficient evidence"
    assert all(chain["nodes"][-1]["kind"] != "code" for chain in absent["chains"])

    first = multihop.trace(None, None, 7, historical=False)
    second = {
        "chain": {
            "url": f"{root}/issues/9",
            "closing_pull_request": {"number": 10, "url": f"{root}/pull/10"},
        },
        "decision": {"commit": head, "parent": merge, "url": f"{root}/commit/{head}"},
        "files": [
            {"path": "invoice.py", "merge_url": f"{root}/blob/{head}/invoice.py"}
        ],
    }
    monkeypatch.setattr(
        multihop,
        "discover",
        lambda *args, **kwargs: (
            [
                ({**first, "issue": 7, "trace_path": "price.py"}, None),
                ({**second, "issue": 9, "trace_path": "invoice.py"}, None),
            ],
            None,
            12,
        ),
    )
    ambiguous = client.post(
        route, json={"query": "Trace price.py to paired test results."}
    ).json()
    assert ambiguous["classification"] == "Insufficient evidence"
    assert ambiguous["next_trace_offset"] == 12
    assert [choice["issue"] for choice in ambiguous["trace_choices"]] == [7, 9]
    assert {chain["nodes"][0]["text"] for chain in ambiguous["chains"]} == {
        "Issue #7",
        "Issue #9",
    }
    assert any(
        chain["classification"] == "Experimentally verified"
        for chain in ambiguous["chains"]
    )
