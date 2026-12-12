import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest

from codedna.store import git, out
from evaluation import risk_followup as followup

START = datetime(2026, 11, 1, tzinfo=UTC)
END = START + timedelta(days=30)
NOW = END + timedelta(hours=2)


@pytest.fixture
def reviewed_repo(tmp_path, monkeypatch):
    git(tmp_path, "init", "--template=")

    def commit(changes):
        for path, value in changes.items():
            (tmp_path / path).write_text(f"VALUE = {value}\n", encoding="utf-8")
        git(tmp_path, "add", ".")
        git(tmp_path, "commit", "-m", "Update controlled fixture")
        return out(tmp_path, "rev-parse", "HEAD")

    original = commit({"win.py": 1, "tie.py": 1, "loss.py": 1})
    first = commit({"win.py": 2, "tie.py": 2, "new.py": 2})
    second = commit({"win.py": 3, "loss.py": 3})
    frozen = {
        "revision": original,
        "files": {
            "win.py": {"risk_rank": [1, 1], "churn_rank": [2, 3]},
            "tie.py": {"risk_rank": [2, 2], "churn_rank": [2, 2]},
            "loss.py": {"risk_rank": [3, 3], "churn_rank": [1, 1]},
        },
    }
    records = {}
    for pr, sha in ((1, first), (2, second)):
        records[f"/repos/demo/example/pulls/{pr}"] = {
            "html_url": f"https://github.com/demo/example/pull/{pr}",
            "merged": True,
            "merge_commit_sha": sha,
            "merged_at": START.isoformat(),
        }
    monkeypatch.setattr(followup, "_get", records.__getitem__)
    labels = followup.RepositoryLabels(
        head=second,
        observed_at=NOW,
        fixes=[
            followup.FixLabel(pr=1, paths=["win.py", "tie.py", "new.py"]),
            followup.FixLabel(pr=2, paths=["win.py", "loss.py"]),
        ],
    )
    return tmp_path, second, frozen, labels, records


def test_scores_frozen_ranks_and_counts_each_path_once(reviewed_repo):
    repo, head, frozen, labels, _ = reviewed_repo
    result = followup.score_repository(
        repo, "demo/example", head, frozen, labels, START, END, NOW
    )
    assert result["comparison"] == {"wins": 1, "ties": 1, "losses": 1}
    assert result["unscored_paths"] == {"new.py": [1]}
    assert {target["path"]: target["prs"] for target in result["targets"]}[
        "win.py"
    ] == [1, 2]
    empty = labels.model_copy(update={"fixes": []})
    result = followup.score_repository(
        repo, "demo/example", head, frozen, empty, START, END, NOW
    )
    assert result["comparison"] is None


def test_report_combines_rosters_and_requires_every_repository(
    reviewed_repo, monkeypatch
):
    repo, head, frozen, labels, _ = reviewed_repo
    snapshot = {
        "model_commit": "a" * 40,
        "repositories": {"demo/example": frozen, "demo/empty": frozen},
    }

    class ControlledStore:
        def ingest(self, url):
            assert url in {
                "https://github.com/demo/example",
                "https://github.com/demo/empty",
            }
            return {"id": url}

        def resolve(self, key):
            return repo, head

    monkeypatch.setattr(followup, "Store", lambda _: ControlledStore())
    with pytest.raises(ValueError, match="every frozen repository"):
        followup.score_study(snapshot, {"demo/example": labels}, repo, START, END, NOW)
    empty = labels.model_copy(update={"fixes": []})
    result = followup.score_study(
        snapshot, {"demo/example": labels, "demo/empty": empty}, repo, START, END, NOW
    )
    assert result["comparison"] == {"wins": 1, "ties": 1, "losses": 1}
    assert result["repositories"]["demo/empty"]["comparison"] is None


def test_rejects_late_merges_mismatched_paths_and_old_review_heads(reviewed_repo):
    repo, head, frozen, labels, records = reviewed_repo
    record = records["/repos/demo/example/pulls/2"]
    record["merged_at"] = END.isoformat()
    with pytest.raises(ValueError, match="outside the observation window"):
        followup.score_repository(
            repo, "demo/example", head, frozen, labels, START, END, NOW
        )
    record["merged_at"] = START.isoformat()
    invalid = labels.model_copy(
        update={"fixes": [followup.FixLabel(pr=2, paths=["tie.py"])]}
    )
    with pytest.raises(ValueError, match="invalid or duplicate"):
        followup.score_repository(
            repo, "demo/example", head, frozen, invalid, START, END, NOW
        )
    invalid = labels.model_copy(update={"head": frozen["revision"]})
    with pytest.raises(ValueError, match="first-parent merge"):
        followup.score_repository(
            repo, "demo/example", head, frozen, invalid, START, END, NOW
        )


def test_checks_snapshot_digest_and_refuses_early_scoring(tmp_path):
    snapshot = tmp_path / "snapshot.json"
    raw = json.dumps(
        {"schema": 1, "window_start": START.isoformat(), "window_end": END.isoformat()}
    ).encode()
    snapshot.write_bytes(raw)
    digest = sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="checksum does not match"):
        followup.load_snapshot(snapshot, "0" * 64, NOW)
    with pytest.raises(ValueError, match="window is still open"):
        followup.load_snapshot(snapshot, digest, START)
    assert followup.load_snapshot(snapshot, digest, NOW)[1:] == (START, END)
