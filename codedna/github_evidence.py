"""Cite public GitHub descriptions and locally verified merge commits."""

import json
import re
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .analysis import redact
from .evidence import tokens
from .store import git, out

REMOTE = re.compile(r"https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?/?", re.ASCII)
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


def _get(path, query=None):
    url = "https://api.github.com" + path
    if query:
        url += "?" + urlencode(query)
    req = Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "CodeDNA-X"},
    )
    with urlopen(req, timeout=8) as response:
        return json.loads(response.read(1024 * 1024))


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


def lookup(repo, commit, query, historical):
    """Return a GitHub answer for supported lookup forms, or delegate to local Q&A."""
    exact = LOOKUP.fullmatch(query.strip())
    search = TOPIC.fullmatch(query.strip())
    merge_query = MERGE_LOOKUP.fullmatch(query.strip())
    if not (exact or search or merge_query):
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
    label = "pr" if merge_query else (exact or search)["kind"]
    kind = _kind(label.lower()) if label else None
    cutoff = (
        _stamp(out(repo, "show", "-s", "--format=%cI", commit)) if historical else None
    )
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
            criteria = f"repo:{slug} is:{qualifier} in:title,body " + " ".join(terms)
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
