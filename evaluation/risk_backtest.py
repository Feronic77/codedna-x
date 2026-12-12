"""Rank two known fix targets using only evidence from before the fixes."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from codedna.risk import assess_risk
from codedna.store import Store, out
from evaluation.history_trace import REPOSITORIES


def rank_interval(values, target):
    score = values[target]
    first = 1 + sum(value > score for value in values.values())
    last = sum(value >= score for value in values.values())
    return [first, last]


def evaluate(root):
    store = Store(root)
    rows = []
    for label in REPOSITORIES:
        item = store.ingest(f"https://github.com/pallets/{label['name']}")
        repo, _ = store.resolve(item["id"])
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
                "repository": label["name"],
                "issue": label["issue"],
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
