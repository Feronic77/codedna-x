"""Rank labeled fix targets using only evidence from before the fixes."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from codedna.risk import assess_risk
from codedna.store import Store, out
from evaluation.history_trace import REPOSITORIES

FIXES = (
    *({**label, "slug": "pallets/" + label["name"]} for label in REPOSITORIES),
    {
        "slug": "pytest-dev/pytest",
        "pr": 13976,
        "issue": 13974,
        "merge": "6b6502e94b78b41951b70265a84187a419e8ce8c",
        "path": "src/_pytest/fixtures.py",
    },
    {
        "slug": "pytest-dev/pytest",
        "pr": 14098,
        "issue": 14004,
        "merge": "bd001370538cf19cced79376a74a9e46ea0fdf68",
        "path": "src/_pytest/python.py",
    },
    {
        "slug": "psf/requests",
        "pr": 7309,
        "merge": "f0198e6dfc431a2293dc16e1b1e8fcddc910a7f3",
        "path": "src/requests/utils.py",
    },
    {
        "slug": "psf/requests",
        "pr": 2754,
        "merge": "9fc765638f20ac0b26bc00ac87a90ea914693bc0",
        "path": "requests/sessions.py",
    },
)


def rank_interval(values, target):
    score = values[target]
    first = 1 + sum(value > score for value in values.values())
    last = sum(value >= score for value in values.values())
    return [first, last]


def evaluate(root):
    store = Store(root)
    rows = []
    repositories = {}
    for label in FIXES:
        slug = label["slug"]
        if slug not in repositories:
            item = store.ingest(f"https://github.com/{slug}")
            repositories[slug] = store.resolve(item["id"])[0]
        repo = repositories[slug]
        merge, path = label["merge"], label["path"]
        parent = out(repo, "rev-parse", merge + "^1")
        changed = out(repo, "diff", "--name-only", parent, merge, "--", path)
        if changed != path:
            raise ValueError(f"Expected the future fix to change {path}")
        modules = assess_risk(repo, parent)["modules"]
        scores = {module["path"]: module["score"] for module in modules}
        churn = {
            module["path"]: next(
                driver["value"]
                for driver in module["drivers"]
                if driver["label"] == "Churn lines"
            )
            for module in modules
        }
        rows.append(
            {
                "repository": slug,
                "issue": label.get("issue"),
                "pull_request": f"https://github.com/{slug}/pull/{label['pr']}",
                "path": path,
                "measured_at": parent,
                "future_fix": merge,
                "candidate_modules": len(modules),
                "risk_score": scores[path],
                "risk_rank": rank_interval(scores, path),
                "churn_lines": churn[path],
                "churn_rank": rank_interval(churn, path),
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="codedna-risk-backtest-") as root:
        results = evaluate(root)
    result = json.dumps(results, indent=2) + "\n"
    args.output.write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    main()
