"""Run with uv run python -m evaluation.compare from the project root."""

import json
import os
import re
import sys
from functools import cache
from pathlib import Path

from codedna.retrieve import ask
from codedna.store import Store, out

# Revision numbers count forward from the demo root. Labels are exact evidence
# keys: commit ordinal, or path and line at the requested snapshot.
CASES = [
    (
        1,
        "Which function calculates the charge at the initial revision?",
        ["price.py:1"],
    ),
    (2, "Which change corrected the amount billed for one product?", ["commit:2"]),
    (2, "Which revision originally introduced item pricing?", ["commit:1"]),
    (3, "Which local module does invoice depend on?", ["invoice.py:1"]),
    (3, "Where is the invoice calculation function declared?", ["invoice.py:3"]),
    (3, "Which change first computed invoice totals from line items?", ["commit:3"]),
    (
        4,
        "Which files directly import price?",
        ["invoice.py:1", "tests/test_price.py:2"],
    ),
    (
        4,
        "Where is the single item regression test method defined?",
        ["tests/test_price.py:5"],
    ),
    (4, "Which class groups the pricing tests?", ["tests/test_price.py:4"]),
    (4, "Which revision added a regression check for the item charge?", ["commit:4"]),
    (4, "Where is the function named total defined?", ["price.py:1"]),
    (4, "Which price dependency does the invoice module import?", ["invoice.py:1"]),
    (2, "Which invoice function exists at this revision?", []),
    (4, "Which module encrypts customer payment details?", []),
]


def main():
    store = Store(os.getenv("CODEDNA_STATE", ".codedna"))
    item = next(r for r in store.list() if r["name"] == "invoice-ledger")
    repo, head = store.resolve(item["id"])
    history = out(repo, "rev-list", "--reverse", head).splitlines()
    assert len(history) == 4
    os.environ.update(CODEDNA_OLLAMA="1", CODEDNA_EMBED_MODEL="all-minilm")

    @cache
    def read(spec):
        return out(repo, "show", spec)

    def audit(hit, index):
        sha = hit["commit"]
        if sha not in history[:index]:
            return "outside snapshot", False
        if "path" not in hit:
            subject = out(repo, "show", "-s", "--format=%s", sha)
            return f"commit:{history.index(sha) + 1}", hit[
                "text"
            ] == "Commit message: " + subject
        path, line = hit["path"], hit["line"]
        lines = read(f"{sha}:{path}").splitlines()
        key = f"{path}:{line}"
        if sha != history[index - 1] or not 1 <= line <= len(lines):
            return key, False
        source = lines[line - 1].strip()
        if "target" in hit:
            target = hit["target"]
            module = target.removesuffix(".py").replace("/", ".")
            return key, source.startswith(f"from {module} import ") and hit[
                "text"
            ] == f"{path} imports {target}" and bool(read(f"{sha}:{target}"))
        match = re.match(r"(?:def|class) (\w+)", source)
        return key, bool(match and hit["text"] == f"{path} defines {match[1]}")

    results = []
    for index, query, gold in CASES:
        row = {"commit": history[index - 1], "question": query, "gold": gold}
        for mode in ("vector", "hybrid"):
            response = ask(repo, row["commit"], query, hybrid=mode == "hybrid")
            assert response["retriever"] == "Ollama embeddings"
            hits = []
            for fact in response["evidence"]:
                key, valid = audit(fact, index)
                hits.append(dict(**fact, key=key, valid=valid))
            row[mode] = {"classification": response["classification"], "hits": hits}
        results.append(row)
    output = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else store.root / "invoice-evaluation.json"
    )
    output.write_text(
        json.dumps({"history": history, "results": results}, indent=2) + "\n",
        encoding="utf-8",
    )
    for mode in ("vector", "hybrid"):
        recalls, rr, top = [], [], []
        valid = total = abstain = 0
        for row in results:
            hits = row[mode]["hits"]
            valid += sum(h["valid"] for h in hits)
            total += len(hits)
            if not row["gold"]:
                abstain += row[mode]["classification"] == "Insufficient evidence"
                continue
            ranks = [
                i
                for i, h in enumerate(hits, 1)
                if h["valid"] and h["key"] in row["gold"]
            ]
            recalls.append(len(ranks) / len(row["gold"]))
            rr.append(1 / min(ranks) if ranks else 0)
            top.append(1 in ranks)
        print(
            mode,
            "first",
            sum(top),
            "recall@5",
            sum(recalls) / len(recalls),
            "MRR@5",
            sum(rr) / len(rr),
            "citations",
            valid,
            total,
            "abstained",
            abstain,
        )


if __name__ == "__main__":
    main()
