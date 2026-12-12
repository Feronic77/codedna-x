"""Trace an issue-led architecture decision to GitHub records and Git trees."""

import re
from datetime import datetime
from urllib.error import URLError
from urllib.parse import quote

from .analysis import redact
from .github_evidence import _get, lookup
from .store import git, out


def _description(api_path, url, cutoff):
    try:
        item = _get(api_path)
        if item["html_url"].lower() != url.lower():
            return None
        if cutoff and datetime.fromisoformat(item["updated_at"]) > cutoff:
            return None
    except (URLError, TimeoutError, ValueError, KeyError):
        return None
    prose = re.sub(r"(?ms)^\s*```[^\n]*\n.*?^\s*```[^\n]*$", "", item.get("body") or "")
    paragraphs = re.split(r"\r?\n[ \t]*\r?\n", prose.strip())
    return {
        "title": redact(item["title"]),
        "url": url,
        "updated_at": item["updated_at"],
        "excerpts": [redact(p.strip())[:400] for p in paragraphs if p.strip()][:4],
    }


def trace(
    repo, selected, issue_number, *, historical, descriptions=True, explain_closure=True
):
    result = {
        "status": "Insufficient evidence",
        "revision": selected,
        "issue": issue_number,
    }
    answer = lookup(
        repo,
        selected,
        f"Which PR closed issue #{issue_number}?",
        historical,
        explain_closure=explain_closure,
    )
    if not answer or not answer["evidence"]:
        result["reason"] = (
            "No verified closing pull request and merge were found at this revision."
        )
        if answer and "closure_gap" in answer:
            result["closure_gap"] = answer["closure_gap"]
        return result
    issue = answer["evidence"][0]
    closure = issue["closing_pull_request"]
    merge = closure["merge_commit"]
    sha = merge["sha"]
    parent = out(repo, "rev-parse", f"{sha}^1")
    slug = issue["url"].removeprefix("https://github.com/").split("/issues/")[0]
    if descriptions:
        cutoff = (
            datetime.fromisoformat(out(repo, "show", "-s", "--format=%cI", selected))
            if historical
            else None
        )
        result["issue_description"] = _description(
            f"/repos/{slug}/issues/{issue_number}", issue["url"], cutoff
        )
        result["pr_description"] = _description(
            f"/repos/{slug}/pulls/{closure['number']}", closure["url"], cutoff
        )
    entries = git(
        repo, "diff", "--no-renames", "--name-status", "-z", parent, sha
    ).stdout.split(b"\0")
    updates = git(
        repo, "diff", "--no-renames", "--name-status", "-z", sha, selected
    ).stdout.split(b"\0")
    later = dict(zip(updates[1::2], updates[::2]))
    files = []
    for mode, raw_path in zip(entries[::2], entries[1::2]):
        path = raw_path.decode("utf-8", "replace")
        files.append(
            {
                "path": path,
                "change": mode.decode("ascii"),
                "selected_state": "differs_from_merge"
                if raw_path in later
                else "matches_merge",
                "merge_url": f"https://github.com/{slug}/blob/{sha}/{quote(path)}"
                if mode != b"D"
                else None,
                "selected_url": f"https://github.com/{slug}/blob/{selected}/{quote(path)}"
                if later.get(raw_path, mode) != b"D"
                else None,
            }
        )
    result.update(
        status="Supported by repository evidence",
        chain=issue,
        decision={
            "commit": sha,
            "parent": parent,
            "url": merge["url"],
            "subject": redact(out(repo, "show", "-s", "--format=%s", sha)),
        },
        files=files[:80],
        file_count=len(files),
    )
    return result
