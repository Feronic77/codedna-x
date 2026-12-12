"""Score independently labeled fixes against a frozen prospective risk study."""

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from codedna.github_evidence import _get
from codedna.store import Store, git, out

SHA = r"^[0-9a-f]{40}$"


class FixLabel(BaseModel):
    pr: int = Field(ge=1, le=999999999)
    paths: list[str] = Field(min_length=1)


class Exclusion(BaseModel):
    pr: int = Field(ge=1, le=999999999)
    reason: str = Field(min_length=1)


class RepositoryLabels(BaseModel):
    head: str = Field(pattern=SHA)
    observed_at: datetime
    fixes: list[FixLabel]
    excluded: list[Exclusion] = Field(default_factory=list)


def load_snapshot(path, expected_hash, now):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_hash.lower():
        raise ValueError("Frozen snapshot checksum does not match")
    snapshot = json.loads(raw)
    if snapshot["schema"] != 1:
        raise ValueError("Unsupported snapshot schema")
    start = datetime.fromisoformat(snapshot["window_start"])
    end = datetime.fromisoformat(snapshot["window_end"])
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("Snapshot window must use ordered timezone-aware timestamps")
    if now < end:
        raise ValueError(f"Observation window is still open until {end.isoformat()}")
    return snapshot, start, end


def verified_fix(repo, slug, label, mainline, start, end):
    record = _get(f"/repos/{slug}/pulls/{label.pr}")
    url = f"https://github.com/{slug}/pull/{label.pr}"
    sha = record.get("merge_commit_sha", "")
    merged_at = record.get("merged_at")
    if (
        record.get("merged") is not True
        or (record.get("html_url") or "").lower() != url.lower()
        or not re.fullmatch(SHA, sha or "")
        or sha not in mainline
        or not merged_at
    ):
        raise ValueError(
            f"{url} is not a verified first-parent merge in the reviewed history"
        )
    timestamp = datetime.fromisoformat(merged_at)
    if timestamp.utcoffset() is None or not start <= timestamp < end:
        raise ValueError(f"{url} merged outside the observation window")
    changes = (
        git(repo, "diff", "--no-renames", "--name-only", "-z", sha + "^1", sha)
        .stdout.decode("utf-8")
        .split("\0")
    )
    paths = set(label.paths)
    if len(paths) != len(label.paths) or any(
        not path.endswith(".py") or path not in changes for path in paths
    ):
        raise ValueError(f"{url} has invalid or duplicate Python file labels")
    return {
        "pr": label.pr,
        "url": url,
        "commit": sha,
        "merged_at": merged_at,
        "paths": sorted(paths),
    }


def score_repository(repo, slug, current_head, frozen, labels, start, end, now):
    if labels.observed_at.utcoffset() is None or not end <= labels.observed_at <= now:
        raise ValueError(
            f"{slug} must have a timezone-aware head observation after the window closed"
        )
    if (
        labels.head
        not in out(repo, "rev-list", "--first-parent", current_head).splitlines()
    ):
        raise ValueError(
            f"{slug} reviewed head is outside the current first-parent history"
        )
    history = out(repo, "rev-list", "--first-parent", labels.head).splitlines()
    if frozen["revision"] not in history:
        raise ValueError(
            f"{slug} reviewed head does not descend from the frozen first-parent head"
        )
    mainline = set(history[: history.index(frozen["revision"])])
    prs = [label.pr for label in [*labels.fixes, *labels.excluded]]
    if len(prs) != len(set(prs)):
        raise ValueError(f"{slug} repeats a PR in the review")
    fixes = [
        verified_fix(repo, slug, label, mainline, start, end) for label in labels.fixes
    ]
    if len({fix["commit"] for fix in fixes}) != len(fixes):
        raise ValueError(f"{slug} repeats a fix commit")

    counts = {"wins": 0, "ties": 0, "losses": 0}
    targets = []
    unscored = {}
    paths = sorted({path for fix in fixes for path in fix["paths"]})
    for path in paths:
        related = [fix["pr"] for fix in fixes if path in fix["paths"]]
        row = frozen["files"].get(path)
        if row is None:
            unscored[path] = related
            continue
        # Compare sums to keep half-rank ties exact.
        difference = sum(row["churn_rank"]) - sum(row["risk_rank"])
        outcome = "wins" if difference > 0 else "losses" if difference < 0 else "ties"
        counts[outcome] += 1
        targets.append(
            {
                "path": path,
                "prs": related,
                "risk_rank": row["risk_rank"],
                "churn_rank": row["churn_rank"],
                "outcome": outcome,
            }
        )
    return {
        "frozen_head": frozen["revision"],
        "reviewed_head": labels.head,
        "head_observed_at": labels.observed_at.isoformat(),
        "candidate_files": len(frozen["files"]),
        "eligible_fixes": fixes,
        "excluded": [item.model_dump() for item in labels.excluded],
        "unscored_paths": unscored,
        "targets": targets,
        "comparison": counts if targets else None,
    }


def score_study(snapshot, labels, state, start, end, now):
    expected = snapshot["repositories"]
    if labels.keys() != expected.keys():
        raise ValueError("Provide review labels for every frozen repository")
    if any(
        not re.fullmatch(r"[\w-]+/[\w.-]+", slug, flags=re.ASCII) for slug in expected
    ):
        raise ValueError("Invalid repository in the frozen snapshot")
    store = Store(state)
    repositories = {}
    for slug, frozen in expected.items():
        item = store.ingest(f"https://github.com/{slug}")
        repo, current_head = store.resolve(item["id"])
        repositories[slug] = score_repository(
            repo, slug, current_head, frozen, labels[slug], start, end, now
        )
    comparisons = [
        row["comparison"] for row in repositories.values() if row["comparison"]
    ]
    return {
        "model_commit": snapshot["model_commit"],
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "repositories": repositories,
        "comparison": {
            field: sum(row[field] for row in comparisons)
            for field in ("wins", "ties", "losses")
        }
        if comparisons
        else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument(
        "--state", type=Path, default=Path(".codedna/risk-followup-state")
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report path")
    now = datetime.now(UTC)
    try:
        snapshot, start, end = load_snapshot(args.snapshot, args.sha256, now)
        raw_labels = args.labels.read_bytes()
        labels = {
            slug: RepositoryLabels.model_validate(label)
            for slug, label in json.loads(raw_labels).items()
        }
        result = score_study(snapshot, labels, args.state, start, end, now)
        result["snapshot_sha256"] = args.sha256.lower()
        result["labels_sha256"] = hashlib.sha256(raw_labels).hexdigest()
        with args.output.open("x", encoding="utf-8") as report:
            json.dump(result, report, indent=2)
            report.write("\n")
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
