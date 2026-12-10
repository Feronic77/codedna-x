from test_store import history  # noqa: F401

from codedna.retrieve import ask


def test_citations(history):  # noqa: F811
    repo, commits = history
    assert ask(repo, commits[-1], "invoice imports")["evidence"][0]["line"] == 1
    assert not ask(repo, commits[0], "invoice")["evidence"]
