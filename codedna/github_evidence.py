"""Read public GitHub titles as cited records, without treating them as instructions."""

import json
import re
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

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


def lookup(repo, commit, query, historical):
    """Return a GitHub answer for supported lookup forms, or delegate to local Q&A."""
    exact = LOOKUP.fullmatch(query.strip())
    search = TOPIC.fullmatch(query.strip())
    if not exact and not search:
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
    label = (exact or search)["kind"]
    kind = _kind(label.lower()) if label else None
    cutoff = (
        _stamp(out(repo, "show", "-s", "--format=%cI", commit)) if historical else None
    )
    try:
        if exact:
            candidates = [_get(f"/repos/{slug}/issues/{exact['number']}")]
        else:
            topic = search["topic"]
            terms = re.findall(r"[A-Za-z0-9_]+", topic)[:8]
            if not terms:
                return result
            qualifier = "issue" if kind == "issue" else "pr"
            criteria = f"repo:{slug} is:{qualifier} in:title " + " ".join(terms)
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
        if search and not tokens(topic) <= tokens(title):
            continue
        number = item["number"]
        route = "pull" if record_kind == "pull_request" else "issues"
        url = f"https://github.com/{slug}/{route}/{number}"
        if item.get("html_url", "").lower() != url.lower():
            continue
        description = "Pull request" if route == "pull" else "Issue"
        result["evidence"].append(
            {
                "kind": record_kind,
                "number": number,
                "title": title,
                "url": url,
                "created_at": item["created_at"],
                "updated_at": item["updated_at"],
                "observed_at": observed,
                "text": f"{description} #{number} — {title}",
            }
        )
        if len(result["evidence"]) == 5:
            break
    if result["evidence"]:
        result["classification"] = "Supported by repository evidence"
        result["answer"] = "\n".join(item["text"] for item in result["evidence"])
    return result
