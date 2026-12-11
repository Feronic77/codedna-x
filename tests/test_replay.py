from test_store import fingerprint, history  # noqa: F401

from codedna.replay import experiment
from codedna.store import Store, git, out


def test_opt_in_merge_omission(history, tmp_path):  # noqa: F811
    source, commits = history
    store = Store(tmp_path / "state")
    repo, head = store.resolve(store.ingest(str(source))["id"])
    tree = out(repo, "rev-parse", f"{commits[0]}^{{tree}}")
    merge = out(repo, "commit-tree", tree, "-p", head, "-p", commits[0], "-m", "Merge")
    assert experiment(repo, merge, merge)["status"] == "Unsupported history"
    result = experiment(repo, merge, merge, omit_merge=True)
    assert result["status"] == "Reconstructed"
    assert result["alternative"] == result["omission_base"] == head
    assert result["changed"] == ["invoice.py", "price.py"]


def test_omit(history, tmp_path):  # noqa: F811
    source, ids = history
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    repo, head = store.resolve(store.ingest(str(source))["id"])
    report = experiment(repo, head, ids[1])
    assert report["status"] == "Reconstructed"
    assert report["changed"] == ["price.py"]
    assert report["replay"][0]["original"] == head
    assert experiment(repo, head, ids[0])["status"] == "Unsupported history"
    assert fingerprint(source) == before


def test_first_parent_omission_replays_downstream_merge_once(history, tmp_path):  # noqa: F811
    source, (initial, fix, successor) = history
    store = Store(tmp_path / "state")
    repo, _ = store.resolve(store.ingest(str(source))["id"])

    def merge(tree_commit, first, second):
        tree = out(repo, "rev-parse", f"{tree_commit}^{{tree}}")
        return out(repo, "commit-tree", tree, "-p", first, "-p", second, "-m", "Merge")

    omitted = merge(fix, initial, fix)
    downstream = merge(successor, omitted, successor)
    before = fingerprint(repo)

    def inspect(lab, original, alternative):
        assert original == downstream
        assert out(lab, "rev-parse", f"{alternative}^") == initial
        assert out(lab, "show", f"{alternative}:price.py") == out(
            repo, "show", f"{initial}:price.py"
        )
        assert out(lab, "show", f"{alternative}:invoice.py") == out(
            repo, "show", f"{successor}:invoice.py"
        )
        return {"status": "Verified"}

    assert experiment(repo, downstream, omitted)["status"] == "Unsupported history"
    assert (
        experiment(repo, downstream, fix, omit_merge=True)["status"]
        == "Unsupported history"
    )
    report = experiment(repo, downstream, omitted, inspect, omit_merge=True)
    assert report["status"] == "Reconstructed"
    assert report["replay_mode"] == "first_parent"
    assert report["omission_base"] == initial
    assert [(step["original"], step["first_parent"]) for step in report["replay"]] == [
        (downstream, omitted)
    ]
    assert report["tests"]["status"] == "Verified"
    assert fingerprint(repo) == before


def test_apply_fix_earlier(history, tmp_path):  # noqa: F811
    source, (anchor, fix, successor) = history
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    repo, head = store.resolve(store.ingest(str(source))["id"])

    early = experiment(repo, anchor, fix, apply_after=anchor)
    assert early["intervention"] == "apply_earlier"
    assert early["changed"] == ["price.py"]
    assert early["alternative_tree"] == out(repo, "rev-parse", f"{fix}^{{tree}}")

    later = experiment(repo, head, fix, apply_after=anchor)
    assert later["changed"] == []
    assert [(step["action"], step["original"]) for step in later["replay"]] == [
        ("applied_earlier", fix),
        ("replayed", successor),
    ]
    assert (
        experiment(repo, head, fix, apply_after=fix)["status"] == "Unsupported history"
    )
    assert fingerprint(source) == before


def test_revert_decision_preserves_later_changes(history, tmp_path):  # noqa: F811
    source, (initial, decision, baseline) = history
    store = Store(tmp_path / "state")
    repo, head = store.resolve(store.ingest(str(source))["id"])
    before = fingerprint(source)

    def inspect(lab, original, alternative):
        assert original == baseline
        assert out(lab, "show", f"{alternative}:price.py") == out(
            repo, "show", f"{initial}:price.py"
        )
        assert out(lab, "show", f"{alternative}:invoice.py") == out(
            repo, "show", f"{baseline}:invoice.py"
        )
        assert out(lab, "rev-parse", alternative + "^") == baseline
        return {"status": "Verified"}

    report = experiment(repo, head, decision, inspect, revert_decision=True)
    assert report["intervention"] == "revert_decision"
    assert report["decision"]["parent"] == initial
    assert report["changed"] == ["price.py"]
    assert report["tests"]["status"] == "Verified"
    assert fingerprint(source) == before


def test_conflict(history, tmp_path):  # noqa: F811
    source, ids = history
    (source / "price.py").write_text("def total(n):\n    return n * 2\n")
    git(source, "commit", "-am", "Scale corrected price")
    store = Store(tmp_path / "state")
    repo, head = store.resolve(store.ingest(str(source))["id"])
    report = experiment(repo, head, ids[1])
    assert report["status"] == "Conflict"
    assert report["paths"] == ["price.py"]
    assert report["failed"] == out(source, "rev-parse", "HEAD")
    replacement = b"def total(n):\n    return n * 3\n"

    def inspect_replay(lab, baseline, alternative):
        assert baseline == head
        assert (
            git(lab, "cat-file", "blob", f"{alternative}:price.py").stdout
            == replacement
        )
        return {"status": "Verified"}

    resolved = experiment(
        repo,
        head,
        ids[1],
        inspect_replay,
        resolutions={head: {"price.py": replacement}},
    )
    assert resolved["status"] == "Reconstructed"
    assert resolved["replay"][-1]["resolutions"][0]["path"] == "price.py"
    assert resolved["tests"]["status"] == "Verified"
    context = resolved["replay"][-1]["resolution_context"]
    mismatched = experiment(
        repo,
        head,
        ids[1],
        inspect_replay,
        resolutions={head: {"price.py": replacement}},
        reuse_contexts={head: {**context, "current_tree": "0" * 40}},
    )
    assert mismatched["status"] == "Conflict"
    assert mismatched["reuse_mismatch"] is True
    assert mismatched["tests"]["status"] == "Not run"
