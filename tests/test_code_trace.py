from urllib.error import URLError

from codedna import code_trace
from codedna.store import Store, git, out


def test_function_trace_ignores_other_changes_in_same_file(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--template=")
    file = source / "module.py"

    def commit(value, other, subject):
        file.write_text(
            f"class Signer:\n    def convert(self):\n        return {value}\n\n"
            f"def other():\n    return {other}\n",
            encoding="utf-8",
        )
        git(source, "add", "module.py")
        git(source, "commit", "-m", subject)
        return out(source, "rev-parse", "HEAD")

    parent = commit(0, 0, "Initial")
    change = commit(1, 0, "Change conversion (#8)")
    head = commit(1, 1, "Change neighboring function (#9)")
    store = Store(tmp_path / "state")
    key = store.ingest(str(source))["id"]
    repo, _ = store.resolve(key)
    git(repo, "config", "remote.origin.url", "https://github.com/demo/example.git")

    def pull(path):
        assert path == "/repos/demo/example/pulls/8"
        return {
            "merged": True,
            "merge_commit_sha": change,
            "html_url": "https://github.com/demo/example/pull/8",
            "body": "Closes #7",
        }

    def trace(repo, selected, number, *, historical):
        assert number == 7
        return {
            "issue": number,
            "chain": {"closing_pull_request": {"number": 8}},
            "decision": {
                "commit": change,
                "parent": parent,
                "url": f"https://github.com/demo/example/commit/{change}",
            },
            "files": [{"path": "module.py"}],
        }

    monkeypatch.setattr(code_trace, "_get", pull)
    monkeypatch.setattr(code_trace, "trace", trace)
    evidence, symbol, reason = code_trace.discover(
        repo, head, set(), "Signer.convert", store, key, historical=False
    )
    assert reason is None and evidence["decision"]["commit"] == change
    assert symbol["url"].endswith(f"{change}/module.py#L2")
    assert symbol["changes"] == ["-        return 0", "+        return 1"]

    def offline(path):
        raise URLError("offline")

    monkeypatch.setattr(code_trace, "_get", offline)
    result, _, reason = code_trace.discover(
        repo, head, set(), "Signer.convert", store, key, historical=False
    )
    assert result is None and "No closing issue" in reason
