from datetime import UTC, datetime
from urllib.error import HTTPError, URLError

import pytest
from fastapi.testclient import TestClient
from test_store import history  # noqa: F401

from codedna import github_evidence
from codedna.app import app
from codedna.store import Store, git, out


@pytest.mark.parametrize(
    ("status", "headers", "visibility", "expected"),
    [
        (403, {"X-RateLimit-Remaining": "0"}, "public", True),
        (403, {"Retry-After": "60"}, "public", True),
        (429, {}, "public", True),
        (403, {}, "public", False),
        (404, {}, "public", False),
        (429, {}, "private", False),
        (429, {}, None, False),
    ],
)
def test_rest_uses_gh_only_for_rate_limited_public_records(
    monkeypatch, status, headers, visibility, expected
):
    path = "/repos/demo/example/pulls/1"
    error = HTTPError("https://api.github.com" + path, status, "", headers, None)

    def limited(*args, **kwargs):
        raise error

    calls = []

    def gh_rest(cli, endpoint):
        calls.append(endpoint)
        if endpoint == "/repos/demo/example":
            return {"visibility": visibility, "full_name": "demo/example"}
        return {"number": 1}

    monkeypatch.setattr(github_evidence, "urlopen", limited)
    monkeypatch.setattr(github_evidence.shutil, "which", lambda _: "gh")
    monkeypatch.setattr(github_evidence, "_gh_rest", gh_rest)
    if expected:
        assert github_evidence._get(path) == {"number": 1}
        assert calls == ["/repos/demo/example", path]
    else:
        with pytest.raises(HTTPError) as raised:
            github_evidence._get(path)
        assert raised.value is error
        assert path not in calls
        if status in (403, 404):
            assert calls == []


def test_closure_uses_last_visible_event(history, monkeypatch):  # noqa: F811
    repo, commits = history
    slug = "demo/example"
    pr_url = f"https://github.com/{slug}/pull/13"
    sha = commits[-1]
    closer = {
        "__typename": "PullRequest",
        "number": 13,
        "url": pr_url,
        "mergedAt": "2020-01-02T00:00:00Z",
        "mergeCommit": {"oid": sha, "url": f"https://github.com/{slug}/commit/{sha}"},
    }
    close = {
        "__typename": "ClosedEvent",
        "id": "CE_example",
        "createdAt": "2020-01-03T00:00:00Z",
        "closer": closer,
    }
    reopen = {"__typename": "ReopenedEvent", "createdAt": "2020-01-05T00:00:00Z"}
    issue = {
        "url": f"https://github.com/{slug}/issues/12",
        "timelineItems": {"nodes": [close, reopen]},
    }
    monkeypatch.setattr(github_evidence, "_closure_timeline", lambda *_: issue)

    def at(day, selected=sha):
        return github_evidence._closing_pr(
            repo, selected, slug, 12, datetime(2020, 1, day, tzinfo=UTC)
        )

    assert at(2) is None
    assert at(3)["event_id"] == "CE_example"
    assert at(4)["merge_commit"]["sha"] == sha
    assert at(4, commits[-2]) is None
    assert at(5) is None
    reopen["__typename"] = "ClosedEvent"
    reopen["closer"] = None
    assert at(5) is None


def test_related_merge_never_upgrades_unverified_closure(
    history, tmp_path, monkeypatch  # noqa: F811
):
    source, (parent, merge, _) = history
    state = tmp_path / "registry"
    monkeypatch.setenv("CODEDNA_STATE", str(state))
    store = Store(state)
    item = store.ingest(str(source))
    repo, _ = store.resolve(item["id"])
    origin = "https://github.com/demo/example"
    git(repo, "config", "remote.origin.url", origin)
    public = {"nameWithOwner": "demo/example", "visibility": "PUBLIC"}
    pr = {
        "number": 8,
        "url": f"{origin}/pull/8",
        "mergedAt": "2020-01-02T00:00:00Z",
        "mergeCommit": {"oid": merge, "url": f"{origin}/commit/{merge}"},
        "repository": public,
    }
    issue = {
        "url": f"{origin}/issues/7",
        "closedByPullRequestsReferences": {"nodes": [pr]},
        "timelineItems": {"nodes": []},
    }
    monkeypatch.setattr(github_evidence, "_closure_timeline", lambda *_: issue)
    monkeypatch.setattr(
        github_evidence, "_graphql_repository", lambda *_: {**public, "issue": issue}
    )
    client = TestClient(app)
    route = f"/api/repositories/{item['id']}/ask"
    for query in (
        "Trace issue #7 through price.py to paired test results",
        "Which PR closed issue #7?",
    ):
        result = client.post(route, json={"query": query, "commit": merge}).json()
        assert result["classification"] == "Insufficient evidence"
        assert result["evidence"] == result["claims"] == []
        assert result.get("chains", []) == []
        assert (
            result["closure_gap"]["related_pull_requests"][0]["merge_commit"]["sha"]
            == merge
        )
        result = client.post(route, json={"query": query, "commit": parent}).json()
        assert "closure_gap" not in result

    pr["repository"] = {**public, "visibility": "PRIVATE"}
    result = client.post(
        route, json={"query": "Which PR closed issue #7?", "commit": merge}
    ).json()
    assert "closure_gap" not in result


def test_github_citations(history, tmp_path, monkeypatch):  # noqa: F811
    source, commits = history
    state = tmp_path / "registry"
    monkeypatch.setenv("CODEDNA_STATE", str(state))
    store = Store(state)
    record = store.ingest(str(source))
    repo, head = store.resolve(record["id"])
    git(repo, "config", "remote.origin.url", "https://github.com/demo/example.git")
    created = out(repo, "show", "-s", "--format=%cI", head)
    issue = {
        "number": 12,
        "title": "Billing totals",
        "body": "The invoice should use decimal rounding.",
        "created_at": created,
        "updated_at": "2099-01-01T00:00:00Z",
        "html_url": "https://github.com/demo/example/issues/12",
    }
    pr = {
        **issue,
        "number": 13,
        "title": "Improve billing totals",
        "html_url": "https://github.com/demo/example/pull/13",
        "pull_request": {},
        "body": "Use exact decimal calculations for each invoice.",
    }

    def upstream(path, query=None):
        if path == "/search/issues":
            assert (
                query["q"]
                == "repo:demo/example is:public is:pr in:title,body billing totals"
            )
            return {"items": [pr, {**pr, "html_url": "https://example.org/pull/14"}]}
        if path.endswith("/pulls/13"):
            return {
                **pr,
                "merged": True,
                "merged_at": created,
                "merge_commit_sha": head,
            }
        return {
            "/repos/demo/example/issues/12": issue,
            "/repos/demo/example/issues/13": pr,
        }[path]

    monkeypatch.setattr(github_evidence, "_get", upstream)
    client = TestClient(app)
    route = f"/api/repositories/{record['id']}/ask"
    result = client.post(route, json={"query": "What is issue #12 about?"}).json()
    assert result["evidence"][0]["url"] == issue["html_url"]
    assert result["evidence"][0]["kind"] == "issue"
    assert result["evidence"][0]["body_excerpt"] == {
        "text": issue["body"],
        "url": issue["html_url"],
    }
    result = client.post(
        route, json={"query": "Find pull requests about billing totals"}
    ).json()
    assert [hit["url"] for hit in result["evidence"]] == [pr["html_url"]]
    assert result["evidence"][0]["body_excerpt"]["text"] == pr["body"]
    assert (
        result["evidence"][0]["merge_commit"]["url"]
        == f"https://github.com/demo/example/commit/{head}"
    )
    merge = {"query": "Which commit merged PR #13?"}
    assert head in client.post(route, json=merge).json()["answer"]
    assert not client.post(route, json={**merge, "commit": commits[0]}).json()[
        "evidence"
    ]
    assert client.post(route, json={"query": "PR #12"}).json()["evidence"] == []
    older = {"query": "Issue #12", "commit": commits[0]}
    assert client.post(route, json=older).json()["evidence"] == []

    for flags in ({"merged": False}, {"merge_commit_sha": "f" * 40}):

        def without_verified_merge(path, query=None, *, flags=flags):
            if path.endswith("/pulls/13"):
                return {**upstream(path), **flags}
            return upstream(path, query)

        monkeypatch.setattr(github_evidence, "_get", without_verified_merge)
        answer = client.post(route, json={"query": "PR #13"}).json()
        assert "body_excerpt" in answer["evidence"][0]
        assert "merge_commit" not in answer["evidence"][0]
        assert (
            client.post(route, json=merge).json()["classification"]
            == "Insufficient evidence"
        )

    def offline(*args):
        raise URLError("offline")

    monkeypatch.setattr(github_evidence, "_get", offline)
    result = client.post(route, json={"query": "Issue #12"}).json()
    assert result["classification"] == "Insufficient evidence"
    assert result["notice"] == "GitHub records temporarily unavailable."
    assert client.post(route, json={"query": "invoice imports price"}).json()[
        "evidence"
    ]


def test_batch_candidates_require_public_repo_and_preserve_fallback(monkeypatch):
    data = {
        "nameWithOwner": "demo/example",
        "visibility": "PUBLIC",
        "pr1": {
            "url": "https://github.com/demo/example/pull/1",
            "merged": True,
            "mergeCommit": {"oid": "a" * 40},
            "body": "Closes #2",
        },
        "pr3": None,
    }

    def request(slug, query):
        assert slug == "demo/example"
        assert query.count("pr1:") == 1
        assert "pr3:" in query
        return data

    monkeypatch.setattr(github_evidence, "_graphql_repository", request)
    assert github_evidence.public_pull_records("demo/example", [1, 3, 1]) == {
        1: {
            "html_url": "https://github.com/demo/example/pull/1",
            "merged": True,
            "merge_commit_sha": "a" * 40,
            "body": "Closes #2",
        },
    }
    data["visibility"] = "PRIVATE"
    assert github_evidence.public_pull_records("demo/example", [1, 3]) == {}
    monkeypatch.setattr(github_evidence, "_graphql_repository", lambda *_: None)
    assert github_evidence.public_pull_records("demo/example", [1, 3]) is None
