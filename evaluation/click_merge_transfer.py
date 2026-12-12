"""Import a controlled merge-edit conflict built from a pinned Click revision."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from codedna.analysis import revision
from codedna.store import Store, git, out

CLICK_MERGE = "466d0add86f48502db9c02c32e30287d39ab866b"


def import_fixture(store, click_id):
    repo, head = store.resolve(click_id)
    revision(repo, head, CLICK_MERGE)
    first, second = out(repo, "show", "-s", "--format=%P", CLICK_MERGE).split()
    recorded_tree = out(repo, "rev-parse", CLICK_MERGE + "^{tree}")
    with TemporaryDirectory() as directory:
        lab = Path(directory) / "click-transfer-fixture"
        lab.mkdir()
        git(lab, "init", "--template=")
        pack = git(
            repo,
            "pack-objects",
            "--stdout",
            "--revs",
            input_bytes=(CLICK_MERGE + "\n").encode(),
        )
        git(lab, "index-pack", "--stdin", input_bytes=pack.stdout)
        git(lab, "read-tree", first)
        note = git(lab, "show", first + ":CHANGES.rst").stdout
        original = b"Fix autoloading for ZSH completion and add error handling."
        replacement = (
            b"Update ZSH completion handling for the next development release."
        )
        if original not in note:
            raise ValueError("Missing pinned Click changelog entry")
        blob = git(
            lab,
            "hash-object",
            "-w",
            "--stdin",
            input_bytes=note.replace(original, replacement, 1),
        )
        git(
            lab,
            "update-index",
            "--cacheinfo",
            "100644",
            blob.stdout.decode().strip(),
            "CHANGES.rst",
        )
        omit = out(
            lab,
            "commit-tree",
            out(lab, "write-tree"),
            "-p",
            first,
            "-m",
            "Fixture: reword ZSH note",
        )
        baseline = out(
            lab,
            "commit-tree",
            recorded_tree,
            "-p",
            omit,
            "-p",
            second,
            "-m",
            "Fixture: preserve Click merge contents",
        )
        git(lab, "update-ref", "HEAD", baseline)
        item = store.ingest(str(lab))
    return {
        "repository_id": item["id"],
        "upstream": CLICK_MERGE,
        "expected_tree": recorded_tree,
        "experiment": {"baseline": baseline, "omit": omit, "preserve_merges": True},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "click_id", help="Local repository ID of an existing Click import"
    )
    args = parser.parse_args()
    store = Store(os.environ.get("CODEDNA_STATE", ".codedna"))
    print(json.dumps(import_fixture(store, args.click_id), indent=2))
