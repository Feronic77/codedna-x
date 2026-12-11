"""Reproduce the issue #150 investigation with authenticated gh and local Docker."""

import json
import os
from functools import partial

from codedna.github_evidence import lookup
from codedna.replay import experiment
from codedna.sandbox import paired
from codedna.store import Store, git, out

BASELINE = "c30678d19e37011890e2374cca04f7789e101793"
OMITTED = "1a9b8d1f9968eb248bda69f39d373a6330b692ba"
OMITTED_CHANGELOG = (
    b"-   ``datetime`` values are timezone-aware with ``timezone.utc``. Code\n"
    b"    using ``TimestampSigner.unsign(return_timestamp=True)`` or\n"
    b"    ``BadTimeSignature.date_signed`` may need to change. :issue:`150`\n"
)
PROBE = b"""import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, '/tmp/src')
from itsdangerous import TimestampSigner

class TimestampProbe(unittest.TestCase):
    def test_epoch_decodes_to_an_aware_utc_datetime(self):
        self.assertEqual(
            TimestampSigner('local-test-key').timestamp_to_datetime(0),
            datetime(1970, 1, 1, tzinfo=timezone.utc),
        )
"""


def main(*, downstream_runner=None):
    store = Store(os.getenv("CODEDNA_STATE", ".codedna"))
    item = next((item for item in store.list() if item["name"] == "itsdangerous"), None)
    if item is None:
        item = store.ingest("https://github.com/pallets/itsdangerous")
    repo, head = store.resolve(item["id"])
    citation = lookup(
        repo, BASELINE, "Which PR closed issue #150?", historical=BASELINE != head
    )
    hit = citation["evidence"][0]
    assert hit["closing_pull_request"]["merge_commit"]["sha"] == OMITTED
    before = out(repo, "show-ref")
    report = experiment(repo, BASELINE, OMITTED, omit_merge=True)
    assert report["status"] == "Conflict" and report["paths"] == ["CHANGES.rst"]
    changelog = git(repo, "cat-file", "blob", f"{BASELINE}:CHANGES.rst").stdout
    assert changelog.count(OMITTED_CHANGELOG) == 1
    resolved_changelog = changelog.replace(OMITTED_CHANGELOG, b"")

    def verify_and_run(lab, head, alternative):
        assert (
            git(lab, "cat-file", "blob", f"{alternative}:CHANGES.rst").stdout
            == resolved_changelog
        )
        timed = out(lab, "show", f"{alternative}:src/itsdangerous/timed.py")
        assert (
            "if age < 0:" in timed and "return datetime.utcfromtimestamp(ts)" in timed
        )
        if downstream_runner:
            return downstream_runner(lab, head, alternative)
        return paired(lab, head, alternative, probe=PROBE)

    resolved = experiment(
        repo,
        BASELINE,
        OMITTED,
        verify_and_run,
        omit_merge=True,
        resolutions={BASELINE: {"CHANGES.rst": resolved_changelog}},
    )
    assert out(repo, "show-ref") == before
    resolved.pop("original_graph", None)
    resolved.pop("alternative_graph", None)
    if downstream_runner:
        print(
            json.dumps(
                {"citation": hit, "resolved_descendant_replay": resolved}, indent=2
            )
        )
        assert resolved["status"] == "Reconstructed"
        return
    at_merge = experiment(
        repo, OMITTED, OMITTED, partial(paired, probe=PROBE), omit_merge=True
    )
    assert out(repo, "show-ref") == before
    report.pop("original_graph", None)
    report.pop("alternative_graph", None)
    at_merge.pop("original_graph", None)
    at_merge.pop("alternative_graph", None)
    print(
        json.dumps(
            {
                "citation": hit,
                "descendant_conflict": report,
                "resolved_descendant_replay": resolved,
                "at_merge": at_merge,
            },
            indent=2,
        )
    )
    assert resolved["status"] == "Reconstructed"
    assert resolved["tests"]["baseline"]["exit_code"] == 0
    assert resolved["tests"]["alternative"]["exit_code"] == 1
    assert at_merge["tests"]["baseline"]["exit_code"] == 0
    assert at_merge["tests"]["alternative"]["exit_code"] == 1


if __name__ == "__main__":
    main()
