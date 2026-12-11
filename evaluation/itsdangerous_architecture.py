"""Reproduce the architecture reversal and check the selected JSON backend."""

import json
import os

from codedna.pytest_runner import run_upstream
from codedna.replay import experiment
from codedna.sandbox import paired
from codedna.store import Store, git, out

BASELINE = "b11475aa0e1534f1fe7736d56140d81e872b1f5f"
DECISION = "981ade6e73ff9ce420aa29143039de0aaccb9770"
IMAGE = "codedna-itsdangerous-architecture:local"
PROBE = b"""import sys
import unittest

sys.path.insert(0, '/tmp/src')
import simplejson
from itsdangerous._json import json


class BackendProbe(unittest.TestCase):
    def test_selected_backend_is_standard_library(self):
        if json.__name__ not in ('json', 'simplejson'):
            raise RuntimeError('Unexpected JSON backend')
        self.assertEqual(json.__name__, 'json')
"""


def resolved_changelog(repo):
    text = git(repo, "cat-file", "blob", f"{BASELINE}:CHANGES.rst").stdout
    start = text.index(b"-   Importing ``itsdangerous.json``")
    end = text.index(b"-   ``datetime`` values are timezone-aware", start)
    assert b"Simplejson" in text[start:end] and b":issue:`129`" in text[:start]
    return text[:start] + text[end:]


def main():
    store = Store(os.getenv("CODEDNA_STATE", ".codedna"))
    item = next((r for r in store.list() if r["name"] == "itsdangerous"), None)
    if item is None:
        item = store.ingest("https://github.com/pallets/itsdangerous")
    repo, _ = store.resolve(item["id"])
    before = out(repo, "show-ref")
    os.environ["CODEDNA_PYTEST_IMAGE"] = os.environ["CODEDNA_TEST_IMAGE"] = IMAGE

    def verify_and_run(lab, baseline, alternative):
        jws = out(lab, "show", f"{alternative}:src/itsdangerous/jws.py")
        assert "JWS support is deprecated" in jws
        assert "from ._json import json" in jws
        return {
            "pytest": run_upstream(lab, baseline, alternative),
            "backend_probe": paired(lab, baseline, alternative, probe=PROBE),
        }

    result = experiment(
        repo,
        BASELINE,
        DECISION,
        verify_and_run,
        omit_merge=True,
        revert_decision=True,
        resolutions={DECISION: {"CHANGES.rst": resolved_changelog(repo)}},
    )
    assert result["status"] == "Reconstructed"
    assert out(repo, "show-ref") == before
    result.pop("original_graph", None)
    result.pop("alternative_graph", None)
    print(json.dumps(result, indent=2))
    tests = result["tests"]
    assert [
        tests["pytest"][side]["exit_code"] for side in ("baseline", "alternative")
    ] == [0, 0]
    assert [
        tests["backend_probe"][side]["exit_code"]
        for side in ("baseline", "alternative")
    ] == [0, 1]


if __name__ == "__main__":
    main()
