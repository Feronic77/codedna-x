import pytest

from codedna.retain import retain_function
from codedna.store import Store, git, out


def test_retains_only_the_qualified_method_body(tmp_path):
    git(tmp_path, "init", "--template=")
    path = tmp_path / "module.py"
    path.write_text(
        "class Other:\n    def scale(self, n):\n        return n\n\n"
        "class Price:\n    def scale(self, n):\n        return n * 2\n",
        newline="\n",
    )
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Earlier definition")
    old = out(tmp_path, "rev-parse", "HEAD")
    current = (
        b"class Other:\n    def scale(self, n):\n        return n + 1\n\n"
        b"class Price:\n    @property\n    def scale(self, n):\n        return n * 3\n\n"
        b"FLAG = True\n"
    )
    path.write_bytes(current)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Update methods")
    head = out(tmp_path, "rev-parse", "HEAD")
    store = Store(tmp_path.parent / f"{tmp_path.name}-state")
    repo, _ = store.resolve(store.ingest(str(tmp_path))["id"])

    def inspect(lab, baseline, alternative):
        assert baseline == head
        assert git(lab, "cat-file", "blob", f"{alternative}:module.py").stdout == (
            current.replace(b"return n * 3", b"return n * 2")
        )
        return {"status": "Verified"}

    report = retain_function(repo, head, old, "module.py", "Price.scale", inspect)
    assert report["changed"] == ["module.py"]
    assert report["tests"]["status"] == "Verified"
    assert path.read_bytes() == current
    assert out(tmp_path, "rev-parse", "HEAD") == head
    with pytest.raises(ValueError, match="missing or ambiguous"):
        retain_function(repo, head, old, "module.py", "scale")
