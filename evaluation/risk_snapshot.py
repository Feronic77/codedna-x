"""Record prospective risk and churn rankings before the fixes are known."""

import argparse
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from codedna.risk import assess_risk
from codedna.store import Store, out
from evaluation.risk_backtest import rank_interval

REPOSITORIES = ("psf/black", "pypa/packaging", "python-attrs/attrs")
SOURCE_ROOT = Path(__file__).resolve().parents[1]


def capture(state):
    store = Store(state)
    samples = []
    for slug in REPOSITORIES:
        item = store.ingest(f"https://github.com/{slug}")
        repo, revision = store.resolve(item["id"])
        samples.append((slug, repo, revision, datetime.now(UTC)))
    # Start the shared observation window after all three heads have been captured.
    start = datetime.now(UTC)
    result = {
        "schema": 1,
        "model_commit": out(SOURCE_ROOT, "rev-parse", "HEAD"),
        "window_start": start.isoformat(),
        "window_end": (start + timedelta(days=30)).isoformat(),
        "repositories": {},
    }
    for slug, repo, revision, observed in samples:
        modules = assess_risk(repo, revision)["modules"]
        risk = {module["path"]: module["score"] for module in modules}
        churn = {
            module["path"]: next(
                entry["value"]
                for entry in module["drivers"]
                if entry["label"] == "Churn lines"
            )
            for module in modules
        }
        result["repositories"][slug] = {
            "revision": revision,
            "head_observed": observed.isoformat(),
            "files": {
                path: {
                    "risk": risk[path],
                    "churn": churn[path],
                    "risk_rank": rank_interval(risk, path),
                    "churn_rank": rank_interval(churn, path),
                }
                for path in sorted(risk)
            },
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--state", type=Path, default=Path(".codedna/risk-prospective-state")
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new path to preserve the original observation.")
    if out(SOURCE_ROOT, "status", "--porcelain", "--", "codedna"):
        parser.error("Commit changes to the model before recording its version.")
    result = capture(args.state)
    payload = (json.dumps(result, indent=2) + "\n").encode()
    with args.output.open("xb") as output:
        output.write(payload)
    print("SHA-256", hashlib.sha256(payload).hexdigest())
    print("Window", result["window_start"], result["window_end"])
    for slug, entry in result["repositories"].items():
        print(slug, entry["revision"], len(entry["files"]))


if __name__ == "__main__":
    main()
