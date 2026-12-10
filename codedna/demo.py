"""Create and register a controlled history without executing its code."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .store import Store, git


def create():
    store = Store(os.getenv("CODEDNA_STATE", ".codedna"))
    with TemporaryDirectory() as tmp:
        repo = Path(tmp) / "invoice-ledger"
        repo.mkdir()
        git(repo, "init", "--template=")
        for path, text, message in [
            (
                "price.py",
                "def total(n):\n    return n + 1\n",
                "Introduce line-item pricing",
            ),
            (
                "price.py",
                "def total(n):\n    return n\n",
                "Correct the single-item pricing offset",
            ),
            (
                "invoice.py",
                "from price import total\n\ndef invoice(items):\n    return total(sum(items))\n",
                "Compute invoice totals from line items",
            ),
            (
                "tests/test_price.py",
                "import unittest\nfrom price import total\n\nclass Pricing(unittest.TestCase):\n    def test_single_item(self):\n        self.assertEqual(total(1), 1)\n",
                "Pin single-item price in a regression test",
            ),
        ]:
            dest = repo / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)
            git(repo, "add", path)
            git(repo, "commit", "-m", message)
        return store.ingest(str(repo))


if __name__ == "__main__":
    print(create()["id"])
