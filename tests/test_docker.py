"""Run against a real local Linux Docker daemon in the Linux CI job."""

import os

import pytest

from codedna.analysis import timeline
from codedna.demo import create
from codedna.replay import experiment
from codedna.sandbox import paired
from codedna.store import Store


@pytest.mark.skipif(
    os.getenv("CODEDNA_ENABLE_TESTS") != "1", reason="Linux Docker runner disabled"
)
def test_real_pair(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path))
    repo, head = Store(tmp_path).resolve(create()["id"])
    fix = timeline(repo, head)[2]["commit"]
    result = experiment(repo, head, fix, paired)
    assert result["tests"]["baseline"]["status"] == "Passed"
    assert result["tests"]["alternative"]["status"] == "Failed"
