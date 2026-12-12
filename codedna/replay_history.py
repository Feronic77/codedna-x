"""Inspect original Git ancestry for a saved first-parent replay."""

from .analysis import redact, revision
from .store import git, out

DISPLAY_LIMIT = 80


def replay_history(repo, head, report):
    preserve = report.get("replay_mode") == "preserve_merges"
    if not preserve and report.get("replay_mode") != "first_parent":
        raise ValueError("Merge history requires a merge-aware omission report")
    baseline = revision(repo, head, report["baseline"])
    base = revision(repo, baseline, report["omission_base"])
    result = git(
        repo,
        "log",
        "-z",
        "--topo-order",
        f"--max-count={DISPLAY_LIMIT + 1}",
        "--format=%H%x09%P%x09%s",
        f"{base}..{baseline}",
    )
    rows = result.stdout.decode("utf-8", "replace").split("\0")[:-1]
    steps = {step["original"]: step for step in report["replay"]}
    nodes = {}
    for row in rows[:DISPLAY_LIMIT]:
        commit, parents, subject = row.split("\t", 2)
        step = steps.get(commit)
        status = "original_only"
        if step:
            status = "replayed"
        elif commit == report["omitted"]:
            status = "omitted"
        elif commit == report.get("failed"):
            status = "stopped"
        nodes[commit] = {
            "commit": commit,
            "parents": parents.split(),
            "subject": redact(subject),
            "replay_status": status,
            "alternative": step["alternative"] if step else None,
            "introduced_by_replayed_merges": [],
        }
        if preserve and step:
            nodes[commit]["alternative_parents"] = step["alternative_parents"]
    ancestry_truncated = False
    for node in nodes.values():
        if preserve or len(node["parents"]) < 2 or node["replay_status"] != "replayed":
            continue
        first, *other = node["parents"]
        introduced = out(
            repo, "rev-list", f"--max-count={DISPLAY_LIMIT + 1}", *other, "--not", first
        ).splitlines()
        ancestry_truncated |= len(introduced) > DISPLAY_LIMIT
        for commit in introduced[:DISPLAY_LIMIT]:
            if commit in nodes:
                nodes[commit]["introduced_by_replayed_merges"].append(node["commit"])
    return {
        "report_id": report["id"],
        "baseline": baseline,
        "base": base,
        "truncated": len(rows) > DISPLAY_LIMIT,
        "ancestry_truncated": ancestry_truncated,
        "nodes": list(nodes.values()),
    }
