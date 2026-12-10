from test_store import history  # noqa: F401

from codedna.analysis import revision, snapshot, timeline


def test_snapshots(history):  # noqa: F811
    repo, commits = history
    assert [c["commit"] for c in timeline(repo, commits[-1])] == commits[::-1]
    assert snapshot(repo, commits[1])["edges"] == []
    graph = snapshot(repo, revision(repo, commits[-1], commits[-1]))
    assert graph["edges"] == [{"source": "invoice.py", "target": "price.py", "line": 1}]
    assert graph["nodes"][1]["symbols"][0]["name"] == "total"
