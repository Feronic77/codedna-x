import io
import tarfile

from test_store import history  # noqa: F401

from codedna.sandbox import package, paired


def test_closed(history, monkeypatch):  # noqa: F811
    repo, ids = history
    monkeypatch.delenv("CODEDNA_ENABLE_TESTS", raising=False)
    assert paired(repo, ids[-1], ids[0])["status"] == "Unavailable"
    with tarfile.open(fileobj=io.BytesIO(package(repo, ids[-1], ids[0]))) as t:
        assert t.getnames() == ["price.py"]
        assert b"n + 1" in t.extractfile("price.py").read()
    data = package(repo, ids[-1], ids[0], probe=b"# fixed probe")
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        assert t.getnames() == ["price.py", "tests/test_codedna_probe.py"]
        assert t.extractfile("tests/test_codedna_probe.py").read() == b"# fixed probe"
