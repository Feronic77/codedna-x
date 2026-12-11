from test_store import history  # noqa: F401

from codedna.retrieve import ask


def test_citations(history):  # noqa: F811
    repo, commits = history
    assert ask(repo, commits[-1], "invoice imports")["evidence"][0]["line"] == 1
    assert not ask(repo, commits[0], "invoice")["evidence"]
    answer = ask(
        repo,
        commits[0],
        "Which function calculates the charge at the initial revision?",
    )
    assert answer["evidence"][0]["text"] == "price.py defines total"


def test_unanswered_questions_do_not_cite_related_files(history):  # noqa: F811
    repo, commits = history
    for query in (
        "Why did the authors choose invoice?",
        "Which module encrypts payment details?",
        "Which function encrypts the price?",
        "Where is KafkaPublisher defined?",
        "Which commit deployed invoice to Kubernetes?",
    ):
        result = ask(repo, commits[-1], query)
        assert result["classification"] == result["answer"] == "Insufficient evidence"
        assert not result["evidence"]
