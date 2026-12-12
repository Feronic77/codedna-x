"""Cite public GitHub descriptions and locally verified merge commits."""

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .analysis import redact
from .evidence import tokens
from .store import git, out

REMOTE = re.compile(r"https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?/?", re.ASCII)
REST_RECORD = re.compile(r"/repos/([\w-]+/[\w.-]+)/(?:issues|pulls)/[0-9]+", re.ASCII)
REST_LIMIT = 1024 * 1024
KIND = r"pull requests?|prs?|issues?"
LOOKUP = re.compile(
    rf"(?:(?:what (?:is|was)|show(?: me)?|look up|summarize)\s+)?"
    rf"(?:(?P<kind>{KIND})\s*)?#(?P<number>[1-9][0-9]{{0,8}})"
    r"(?:\s+about)?[?.]?",
    re.IGNORECASE,
)
TOPIC = re.compile(
    rf"(?:find|show(?: me)?|which|search for)\s+(?P<kind>{KIND})\s+"
    r"(?:about|on|mentioning|for)\s+(?P<topic>.+?)[?]?",
    re.IGNORECASE,
)
MERGE_LOOKUP = re.compile(
    r"which commit merged (?:pr|pull request)\s+#(?P<number>[1-9][0-9]{0,8})\??",
    re.IGNORECASE,
)
CLOSURE_LOOKUP = re.compile(
    r"which (?:pr|pull request|commit) closed issue\s+#(?P<number>[1-9][0-9]{0,8})\??",
    re.IGNORECASE,
)
CLOSURE_QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    issue(number: $number) {
      url
      timelineItems(last: 100, itemTypes: [CLOSED_EVENT, REOPENED_EVENT]) {
        nodes {
          __typename
          ... on ReopenedEvent { createdAt }
          ... on ClosedEvent {
            id
            createdAt
            closer {
              __typename
              ... on PullRequest { number url mergedAt mergeCommit { oid url } }
            }
          }
        }
      }
    }
  }
}
"""
ASSOCIATION_QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    nameWithOwner
    visibility
    issue(number: $number) {
      url
      closedByPullRequestsReferences(first: 5, includeClosedPrs: true) {
        nodes {
          number url mergedAt mergeCommit { oid url }
          repository { nameWithOwner visibility }
        }
      }
    }
  }
}
"""


def _gh_rest(cli, endpoint):
    try:
        response = subprocess.run(
            [cli, "api", "--hostname", "github.com", "--method", "GET", "--", endpoint],
            capture_output=True,
            check=True,
            timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if len(response.stdout) > REST_LIMIT:
        return None
    try:
        data = json.loads(response.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _get(path, query=None):
    endpoint = path + ("?" + urlencode(query) if query else "")
    req = Request(
        "https://api.github.com" + endpoint,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "CodeDNA-X"},
    )
    try:
        with urlopen(req, timeout=8) as response:
            return json.loads(response.read(REST_LIMIT))
    except HTTPError as error:
        if error.code != 429 and not (
            error.code == 403
            and (
                error.headers.get("X-RateLimit-Remaining") == "0"
                or error.headers.get("Retry-After")
            )
        ):
            raise
        cli = shutil.which("gh")
        if not cli:
            raise
        record = REST_RECORD.fullmatch(path)
        if record:
            repository = _gh_rest(cli, "/repos/" + record[1])
            if (
                not repository
                or repository.get("visibility") != "public"
                or repository.get("full_name", "").lower() != record[1].lower()
            ):
                raise
        elif (
            path != "/search/issues"
            or "is:public" not in (query or {}).get("q", "").split()
        ):
            raise
        result = _gh_rest(cli, endpoint)
        if result is None:
            raise
        return result


def _kind(label):
    return "issue" if label.startswith("issue") else "pull_request"


def _stamp(value):
    return datetime.fromisoformat(value)


def _excerpt(body, terms):
    paragraphs = re.split(r"\r?\n[ \t]*\r?\n", (body or "").strip())
    for paragraph in paragraphs:
        excerpt = redact(paragraph.strip())[:400].rstrip()
        if excerpt and terms <= tokens(excerpt):
            return excerpt
    return None


def _merge_link(repo, commit, slug, record, cutoff):
    sha = record.get("merge_commit_sha") or ""
    merged_at = record.get("merged_at")
    if (
        record.get("merged") is not True
        or not merged_at
        or not re.fullmatch(r"[0-9a-f]{40}", sha)
        or (cutoff and _stamp(merged_at) > cutoff)
        or git(repo, "merge-base", "--is-ancestor", sha, commit, check=False).returncode
    ):
        return None
    return {
        "sha": sha,
        "url": f"https://github.com/{slug}/commit/{sha}",
        "merged_at": merged_at,
    }


def _graphql_repository(slug, query, *fields):
    owner, name = slug.split("/")
    cli = shutil.which("gh")
    if not cli:
        return None
    response = subprocess.run(
        [
            cli,
            "api",
            "graphql",
            "--hostname",
            "github.com",
            "-f",
            f"query={query}",
            "-f",
            f"owner={owner}",
            "-f",
            f"repo={name}",
            *fields,
        ],
        capture_output=True,
        check=False,
        timeout=8,
    )
    if response.returncode or len(response.stdout) > REST_LIMIT:
        return None
    return (json.loads(response.stdout).get("data") or {}).get("repository")


def _closure_timeline(slug, number):
    repository = _graphql_repository(slug, CLOSURE_QUERY, "-F", f"number={number}")
    return repository.get("issue") if repository else None


def public_pull_records(slug, numbers):
    """Read one bounded page of candidate PRs, preserving REST fallback on failure."""
    if not numbers:
        return {}
    aliases = " ".join(
        f"pr{number}: pullRequest(number: {number}) {{ url merged mergeCommit {{ oid }} body }}"
        for number in dict.fromkeys(numbers)
    )
    query = (
        "query($owner: String!, $repo: String!) {"
        " repository(owner: $owner, name: $repo) { nameWithOwner visibility "
        + aliases
        + " } }"
    )
    try:
        data = _graphql_repository(slug, query)
        if not data:
            return None
        name = data["nameWithOwner"]
        if not isinstance(name, str):
            return None
        if data["visibility"] != "PUBLIC" or name.lower() != slug.lower():
            return {}
        return {
            number: {
                "html_url": record["url"],
                "merged": record["merged"],
                "merge_commit_sha": (record["mergeCommit"] or {}).get("oid"),
                "body": record["body"],
            }
            for number in dict.fromkeys(numbers)
            if (record := data[f"pr{number}"])
        }
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return None


def _closing_pr(repo, commit, slug, number, cutoff):
    """Use GitHub's explicit closer and the last visible close/reopen event."""
    try:
        issue = _closure_timeline(slug, number)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    issue_url = f"https://github.com/{slug}/issues/{number}"
    if not issue or issue.get("url", "").lower() != issue_url.lower():
        return None
    nodes = issue["timelineItems"]["nodes"]
    event = next(
        (
            node
            for node in reversed(nodes)
            if node and (cutoff is None or _stamp(node["createdAt"]) <= cutoff)
        ),
        None,
    )
    if not event or event["__typename"] != "ClosedEvent":
        return None
    pr = event.get("closer") or {}
    if pr.get("__typename") != "PullRequest":
        return None
    pr_url = f"https://github.com/{slug}/pull/{pr['number']}"
    if pr["url"].lower() != pr_url.lower():
        return None
    remote_merge = pr.get("mergeCommit") or {}
    merge = _merge_link(
        repo,
        commit,
        slug,
        {
            "merged": bool(pr["mergedAt"]),
            "merged_at": pr["mergedAt"],
            "merge_commit_sha": remote_merge.get("oid"),
        },
        cutoff,
    )
    if not merge or merge["url"].lower() != (remote_merge.get("url") or "").lower():
        return None
    if _stamp(merge["merged_at"]) > _stamp(event["createdAt"]):
        return None
    return {
        "number": pr["number"],
        "url": pr_url,
        "closed_at": event["createdAt"],
        "event_id": event["id"],
        "merge_commit": merge,
    }


def _closure_gap(repo, commit, slug, number, cutoff):
    issue_url = f"https://github.com/{slug}/issues/{number}"
    try:
        remote = _graphql_repository(slug, ASSOCIATION_QUERY, "-F", f"number={number}")
        if not isinstance(remote, dict) or not _is_public_repo(remote, slug):
            return None
        issue = remote.get("issue") or {}
        if issue.get("url", "").lower() != issue_url.lower():
            return None
        nodes = (issue.get("closedByPullRequestsReferences") or {}).get("nodes") or []
        links = []
        for pr in nodes[:5]:
            if not pr or not _is_public_repo(pr.get("repository") or {}, slug):
                continue
            pr_url = f"https://github.com/{slug}/pull/{pr['number']}"
            if pr["url"].lower() != pr_url.lower():
                continue
            remote_merge = pr.get("mergeCommit") or {}
            merge = _merge_link(
                repo,
                commit,
                slug,
                {
                    "merged": bool(pr["mergedAt"]),
                    "merge_commit_sha": remote_merge.get("oid"),
                    "merged_at": pr["mergedAt"],
                },
                cutoff,
            )
            if (
                merge
                and merge["url"].lower() == (remote_merge.get("url") or "").lower()
            ):
                links.append(
                    {"number": pr["number"], "url": pr_url, "merge_commit": merge}
                )
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return None
    if not links:
        return None
    return {
        "issue": number,
        "issue_url": issue_url,
        "observed_at": datetime.now(UTC).isoformat(),
        "reason": "The issue timeline did not verify a closing PR at this revision.",
        "related_pull_requests": links,
    }


def _is_public_repo(record, slug):
    name = record.get("nameWithOwner")
    return (
        isinstance(name, str)
        and name.lower() == slug.lower()
        and record.get("visibility") == "PUBLIC"
    )


def lookup(repo, commit, query, historical, *, explain_closure=True):
    """Return a GitHub answer for supported lookup forms, or delegate to local Q&A."""
    exact = LOOKUP.fullmatch(query.strip())
    search = TOPIC.fullmatch(query.strip())
    merge_query = MERGE_LOOKUP.fullmatch(query.strip())
    closure_query = CLOSURE_LOOKUP.fullmatch(query.strip())
    if not (exact or search or merge_query or closure_query):
        return None
    result = {
        "retriever": "GitHub public records",
        "classification": "Insufficient evidence",
        "answer": "Insufficient evidence",
        "evidence": [],
    }
    origin = git(repo, "config", "--local", "--get", "remote.origin.url", check=False)
    remote = REMOTE.fullmatch(origin.stdout.decode("utf-8", "replace").strip())
    if not remote:
        return result
    slug = "/".join(remote.groups())
    cutoff = (
        _stamp(out(repo, "show", "-s", "--format=%cI", commit)) if historical else None
    )
    if closure_query:
        number = int(closure_query["number"])
        closing = _closing_pr(repo, commit, slug, number, cutoff)
        if closing:
            text = f"PR #{closing['number']} closed issue #{number}. Verified merge result {closing['merge_commit']['sha']}."
            result.update(
                classification="Supported by repository evidence",
                answer=text,
                evidence=[
                    {
                        "kind": "issue",
                        "number": number,
                        "url": f"https://github.com/{slug}/issues/{number}",
                        "text": f"Issue #{number}",
                        "closing_pull_request": closing,
                    }
                ],
            )
        elif explain_closure:
            gap = _closure_gap(repo, commit, slug, number, cutoff)
            if gap:
                result["closure_gap"] = gap
        return result
    label = "pr" if merge_query else (exact or search)["kind"]
    kind = _kind(label.lower()) if label else None
    try:
        if exact or merge_query:
            number = (exact or merge_query)["number"]
            candidates = [_get(f"/repos/{slug}/issues/{number}")]
        else:
            topic = search["topic"]
            terms = re.findall(r"[A-Za-z0-9_]+", topic)[:8]
            if not terms:
                return result
            qualifier = "issue" if kind == "issue" else "pr"
            criteria = (
                f"repo:{slug} is:public is:{qualifier} in:title,body " + " ".join(terms)
            )
            if cutoff:
                criteria += " created:<=" + cutoff.date().isoformat()
            candidates = _get("/search/issues", {"q": criteria, "per_page": 10})[
                "items"
            ]
    except HTTPError as exc:
        if exc.code != 404:
            result["notice"] = "GitHub records temporarily unavailable."
        return result
    except (URLError, TimeoutError, ValueError, KeyError):
        result["notice"] = "GitHub records temporarily unavailable."
        return result

    observed = datetime.now(UTC).isoformat()
    for item in candidates:
        record_kind = "pull_request" if "pull_request" in item else "issue"
        if kind and record_kind != kind:
            continue
        if cutoff and any(
            _stamp(item[key]) > cutoff for key in ("created_at", "updated_at")
        ):
            continue
        title = item["title"]
        topic_terms = tokens(topic) if search else set()
        excerpt = _excerpt(item.get("body"), topic_terms)
        if search and (
            not topic_terms or (not excerpt and not topic_terms <= tokens(title))
        ):
            continue
        if not excerpt:
            excerpt = _excerpt(item.get("body"), set())
        number = item["number"]
        route = "pull" if record_kind == "pull_request" else "issues"
        url = f"https://github.com/{slug}/{route}/{number}"
        if item.get("html_url", "").lower() != url.lower():
            continue
        description = "Pull request" if route == "pull" else "Issue"
        citation = {
            "kind": record_kind,
            "number": number,
            "title": title,
            "url": url,
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
            "observed_at": observed,
            "text": f"{description} #{number} — {title}",
        }
        if excerpt:
            citation["body_excerpt"] = {"text": excerpt, "url": url}
        if exact and record_kind == "issue" and item.get("state") == "closed":
            closing = _closing_pr(repo, commit, slug, number, cutoff)
            if closing:
                citation["closing_pull_request"] = closing
        if record_kind == "pull_request":
            try:
                detail = _get(f"/repos/{slug}/pulls/{number}")
            except (URLError, TimeoutError, ValueError):
                result["notice"] = (
                    "GitHub pull request details temporarily unavailable."
                )
            else:
                if (
                    detail.get("number") == number
                    and detail.get("html_url", "").lower() == url.lower()
                ):
                    link = _merge_link(repo, commit, slug, detail, cutoff)
                    if link:
                        citation["merge_commit"] = link
        if merge_query and "merge_commit" not in citation:
            continue
        result["evidence"].append(citation)
        if len(result["evidence"]) == 5:
            break
    if result["evidence"]:
        result["classification"] = "Supported by repository evidence"
        if merge_query:
            item = result["evidence"][0]
            result["answer"] = (
                f"GitHub records {item['merge_commit']['sha']} as the merge result for PR #{item['number']}."
            )
        else:
            result["answer"] = "\n".join(
                item["text"]
                + (
                    "\n" + item["body_excerpt"]["text"]
                    if "body_excerpt" in item
                    else ""
                )
                for item in result["evidence"]
            )
    return result
