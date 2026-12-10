import hashlib

import pytest

from codedna.store import Store, git, out


def fingerprint(root):
    return {
        p.relative_to(root): hashlib.sha256(p.read_bytes()).digest()
        for p in root.rglob("*")
        if p.is_file()
    }


@pytest.fixture
def history(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--template=")
    commits = []
    for name, body, msg in [
        ("price.py", "def total(n):\n    return n + 1\n", "Introduce pricing"),
        ("price.py", "def total(n):\n    return n\n", "Fix pricing offset"),
        ("invoice.py", "from price import total\n", "Link invoice to pricing"),
    ]:
        (source / name).write_text(body)
        git(source, "add", name)
        git(source, "commit", "-m", msg)
        commits.append(out(source, "rev-parse", "HEAD"))
    (source / "draft").write_text("staged")
    git(source, "add", "draft")
    (source / "price.py").write_text("dirty")
    (source / "notes").write_text("untracked")
    return source, commits


def test_read_only(history, tmp_path):
    source, commits = history
    before = fingerprint(source)
    store = Store(tmp_path / "state")
    item = store.ingest(str(source))
    repo, head = store.resolve(item["id"])
    assert head == commits[-1]
    assert out(repo, "show", "HEAD:price.py").endswith("return n")
    assert fingerprint(source) == before
    assert not (repo / "index").exists()
    assert store.list() == [item]


@pytest.mark.parametrize(
    "url", ["file:///tmp/r", "https://github.com.evil/a/b", "ssh://github.com/a/b"]
)
def test_reject(tmp_path, url):
    with pytest.raises(ValueError):
        Store(tmp_path).ingest(url)
