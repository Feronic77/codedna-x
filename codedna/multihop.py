"""Retrieve typed, revision-scoped chains across GitHub, Git, and test reports."""

import re
from pathlib import PurePosixPath

from .analysis import redact
from .code_trace import MOVED, discover
from .decisions import trace
from .store import git
from .verifier import INFERRED, SUPPORTED, UNKNOWN, VERIFIED, paired_observation

ISSUE = re.compile(r"\bissue\s*#([1-9][0-9]{0,8})\b", re.IGNORECASE)
PATH = re.compile(r"(?:[\w.-]+/)*[\w.-]+\.py\b")
TRACE_TARGET = re.compile(
    r"\btrace\s+(?:the\s+)?(?:function\s+|file\s+)?[`\"]?([\w.]+)", re.IGNORECASE
)
QUALIFIED = re.compile(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\b")


def _answer(text, chains=(), *, complete=False):
    classification = UNKNOWN
    if complete:
        classification = (
            INFERRED
            if any(chain["classification"] == INFERRED for chain in chains)
            else SUPPORTED
        )
    return {
        "retriever": "Temporal evidence chain",
        "classification": classification,
        "answer": text,
        "chains": list(chains),
        "evidence": [],
        "claims": [
            {
                "text": chain["text"],
                "classification": chain["classification"],
                "evidence": chain["nodes"],
            }
            for chain in chains
        ],
    }


def _code_node(repo, decision, file):
    path = file["path"]
    diff = git(
        repo,
        "--literal-pathspecs",
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "-U0",
        decision["parent"],
        decision["commit"],
        "--",
        path,
    ).stdout
    line = re.search(rb"(?m)^@@ -[\d,]+ \+(\d+)(?:,(?!0\b)\d+|(?= )) @@", diff)
    url = file["merge_url"] or decision["url"]
    if line and file["merge_url"]:
        url += "#L" + line[1].decode("ascii")
    changes = [
        redact(raw.decode("utf-8", "replace"))[:200]
        for raw in diff.splitlines()
        if raw.startswith((b"+", b"-")) and not raw.startswith((b"+++", b"---"))
    ]
    return {
        "kind": "code",
        "relation": "changed path",
        "text": path,
        "url": url,
        "commit": decision["commit"],
        "path": path,
        "changes": changes[:12],
        "diff_url": decision["url"],
    }


def ask_chain(repo, selected, store, key, query, *, historical, trace_offset=0):
    issue = ISSUE.search(query)
    paths = set(PATH.findall(query))
    names = list(
        dict.fromkeys(
            name for name in QUALIFIED.findall(query) if not name.endswith(".py")
        )
    )
    if not (
        re.search(
            r"\b(?:trace|citation chain|multi-hop|paired tests?|experiments?|test results?)\b",
            query,
            re.IGNORECASE,
        )
        or (paths and re.search(r"\b(?:link|changed|change)\b", query, re.IGNORECASE))
        or (
            (paths or names)
            and re.search(r"\b(?:issue|pull request)\b", query, re.IGNORECASE)
            and re.search(r"\b(?:commit|tests?|changed)\b", query, re.IGNORECASE)
        )
    ):
        return None
    if len(set(ISSUE.findall(query))) > 1:
        return _answer("Select one GitHub issue to trace at a time.")
    code = None
    continuation = {}
    if issue:
        number = int(issue[1])
        finding = trace(
            repo, selected, number, historical=historical, descriptions=False
        )
    else:
        if len(names) > 1 or len(paths) > 1:
            return _answer("Select one Python file or function to trace at a time.")
        target = TRACE_TARGET.search(query)
        # Preserve an explicit top-level function in "Trace sign in signing.py".
        scoped = target and re.match(
            r'[`"]?\s+(?:in|from)\s+[`"]?(?:[\w.-]+/)*[\w.-]+\.py\b',
            query[target.end() :],
            re.IGNORECASE,
        )
        symbol = (
            names[0]
            if names
            else target[1].rstrip(".")
            if target and (not paths or scoped)
            else None
        )
        if not paths and not symbol:
            return None
        findings, reason, next_offset = discover(
            repo,
            selected,
            paths,
            symbol,
            store,
            key,
            historical=historical,
            offset=trace_offset,
        )
        if next_offset is not None:
            continuation = {"next_trace_offset": next_offset}
        if not findings:
            return {**_answer(reason), **continuation}
        if len(findings) > 1:
            chains = []
            choices = []
            for match, match_code in findings:
                path = match["trace_path"]
                issue_number = match["issue"]
                result = _render_trace(
                    repo, selected, store, key, match, issue_number, {path}, match_code
                )
                chains.extend(result["chains"])
                choices.append(
                    {
                        "issue": issue_number,
                        "path": path,
                        "subject": match["decision"].get("subject", ""),
                        "pull_request": match["chain"]["closing_pull_request"][
                            "number"
                        ],
                    }
                )
            return {
                **_answer(
                    "Several verified changes matched this file. Choose an issue or ask "
                    "about a specific function to narrow the trace.",
                    chains,
                ),
                "trace_choices": choices,
                **continuation,
            }
        ((finding, code),) = findings
        number = finding["issue"]
        paths = {finding["trace_path"]}
    return {
        **_render_trace(repo, selected, store, key, finding, number, paths, code),
        **continuation,
    }


def _render_trace(repo, selected, store, key, finding, number, paths, code):
    if "chain" not in finding:
        answer = _answer(finding["reason"])
        if "closure_gap" in finding:
            answer["closure_gap"] = finding["closure_gap"]
        return answer
    chain = finding["chain"]
    closing = chain["closing_pull_request"]
    decision = finding["decision"]
    sha = decision["commit"]
    prefix = [
        {"kind": "issue", "text": f"Issue #{number}", "url": chain["url"]},
        {
            "kind": "pull_request",
            "relation": "closed by",
            "text": f"PR #{closing['number']}",
            "url": closing["url"],
        },
        {
            "kind": "commit",
            "relation": "merged as",
            "text": sha,
            "url": decision["url"],
        },
    ]
    files = [item for item in finding["files"] if item["path"].endswith(".py")]
    if paths:
        matched = []
        for path in sorted(paths):
            candidates = [
                item
                for item in files
                if item["path"] == path
                or ("/" not in path and PurePosixPath(item["path"]).name == path)
            ]
            if len(candidates) == 1:
                matched.append(candidates[0])
        code_complete = len(matched) == len(paths) <= 5
        files = matched
    else:
        code_complete = bool(files)
    move_note = (
        " File continuity across an edited move is inferred from Git similarity."
        if finding.get("trace_inferred_file_move")
        else ""
    )
    chains = [
        {
            "classification": SUPPORTED,
            "text": f"The closing merge changed {code['text'] if code else item['path']}."
            + move_note,
            "nodes": [*prefix, code or _code_node(repo, decision, item)],
        }
        for item in files[:5]
    ]
    lineage = finding.get("trace_lineage", ())
    for previous, current in lineage:
        if current["relation"] == MOVED:
            text = (
                f"{previous['symbol']} likely moved in {current['commit'][:12]}. "
                "The same definition appears once in each snapshot. "
                "It disappeared from the old location as it appeared at the new one."
            )
        else:
            text = (
                f"{previous['symbol']} likely became {current['symbol']} in "
                f"{current['commit'][:12]}. The signatures match and one statement "
                "changed. Each definition has only one matching counterpart in its scope."
            )
        chains.append(
            {"classification": INFERRED, "text": text, "nodes": [previous, current]}
        )
    observations = 0
    for report_id, intervention in store.reports_for_intervention(key, sha):
        proof, _ = paired_observation(repo, selected, store, key, report_id)
        if not proof or (
            proof["suite_commit"]
            and git(
                repo,
                "merge-base",
                "--is-ancestor",
                proof["suite_commit"],
                selected,
                check=False,
            ).returncode
        ):
            continue
        original, alternative = proof["outcomes"]
        text = f"Saved {intervention.replace('_', ' ')} experiment: original {original}, alternative {alternative}."
        chains.append(
            {
                "classification": VERIFIED,
                "text": text,
                "nodes": [
                    *prefix,
                    {**proof, "text": text, "relation": "tested in saved intervention"},
                ],
            }
        )
        observations += 1
        if observations == 3:
            break
    if not chains:
        chains.append(
            {
                "classification": SUPPORTED,
                "text": "Verified closure chain.",
                "nodes": prefix,
            }
        )
    message = (
        f"Issue #{number} was closed by PR #{closing['number']}, merged as {sha[:12]}."
    )
    if lineage:
        has_move = any(current["relation"] == MOVED for _, current in lineage)
        has_rename = any(current["relation"] != MOVED for _, current in lineage)
        kind = (
            "move and rename"
            if has_move and has_rename
            else "move"
            if has_move
            else "rename"
        )
        message += f" The link to the requested function depends on an inferred {kind}."
    selected_path = finding.get("trace_selected_path")
    if selected_path and selected_path != finding["trace_path"]:
        message += f" The cited path at the merge was {redact(finding['trace_path'])}."
    if not code_complete:
        message += (
            " The requested code could not be matched uniquely to the closing diff."
        )
    if not observations:
        message += " No completed paired report for that change was verified in this revision's history."
    else:
        message += " Paired outcomes apply to their recorded snapshots and suites."
    return _answer(message, chains, complete=code_complete and observations > 0)
