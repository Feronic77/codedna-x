from test_store import history  # noqa: F401

from codedna.analysis import revision, snapshot, timeline
from codedna.debt import analyze_debt
from codedna.risk import assess_risk
from codedna.store import git, out


def test_snapshots(history):  # noqa: F811
    repo, commits = history
    assert [c["commit"] for c in timeline(repo, commits[-1])] == commits[::-1]
    assert snapshot(repo, commits[1])["edges"] == []
    graph = snapshot(repo, revision(repo, commits[-1], commits[-1]))
    assert graph["edges"] == [{"source": "invoice.py", "target": "price.py", "line": 1}]
    assert graph["nodes"][1]["symbols"][0]["name"] == "total"


def test_debt_measures_only_selected_history_and_traces_cycles(history):  # noqa: F811
    repo, commits = history
    (repo / "receipt.py").write_text(
        "import invoice\n\ndef result(ok):\n    if ok:\n        return invoice\n"
    )
    (repo / "invoice.py").write_text("from price import total\nimport receipt\n")
    git(repo, "add", "invoice.py", "receipt.py")
    git(repo, "commit", "-m", "Add receipt dependency")
    current = out(repo, "rev-parse", "HEAD")
    late = analyze_debt(repo, current, "price.py")
    assert late["commits_examined"] == 4
    price = next(row for row in late["modules"] if row["path"] == "price.py")
    assert (price["added"], price["removed"], price["touches"]) == (3, 1, 2)
    receipt = next(row for row in late["modules"] if row["path"] == "receipt.py")
    assert receipt["branch_points"] == 1
    assert [(row["path"], row["hops"]) for row in late["inferred_impact"]] == [
        ("invoice.py", 1),
        ("receipt.py", 2),
    ]
    assert [edge["source"] for edge in late["inferred_impact"][1]["chain"]] == [
        "receipt.py",
        "invoice.py",
    ]
    early = analyze_debt(repo, commits[0])
    assert early["commits_examined"] == 1
    assert early["modules"][0]["churn"] == 2
    assert early["inferred_impact"] == []


def test_risk_uses_scoped_history_and_static_test_links(history):  # noqa: F811
    repo, commits = history
    (repo / "tests").mkdir()
    (repo / "tests/test_price.py").write_text("from price import total\n")
    git(repo, "add", "tests/test_price.py")
    git(repo, "commit", "-m", "Add price tests")
    head = out(repo, "rev-parse", "HEAD")
    current = assess_risk(repo, head)
    price = next(m for m in current["modules"] if m["path"] == "price.py")
    branch, churn, dependencies, possible_fixes, tests = price["drivers"]
    assert (branch["value"], churn["value"], dependencies["value"]) == (0, 4, 1)
    assert [item["commit"] for item in possible_fixes["evidence"]] == [commits[1]]
    assert tests["evidence"] == [{"path": "tests/test_price.py", "line": 1}]
    assert price["score"] == round(sum(d["points"] for d in price["drivers"]), 2)

    earlier = assess_risk(repo, commits[0])["modules"][0]
    assert earlier["drivers"][3]["value"] == 0
    assert earlier["drivers"][4]["value"] is None
