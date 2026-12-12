"""Review changes between an automatic merge and its recorded tree."""

import re

from .analysis import redact
from .conflict_diff import PATH_LIMIT, conflict_files, resolve_tree, text_diff
from .store import git, out


def tree_preview(lab, before, after):
    raw = git(lab, "diff", "--raw", "-z", "--no-renames", before, after).stdout
    fields = raw.split(b"\0")
    paths = []
    modes = []
    for header, path in zip(fields[::2], fields[1::2]):
        old, new = header[1:].decode().split()[:2]
        modes.append((old, new))
        paths.append(path.decode("utf-8", "replace"))
    preview = text_diff(lab, before, paths, alternative=after)
    for item, (old, new) in zip(preview["files"], modes):
        item["path"] = redact(item["path"])
        item.update(old_mode=old, new_mode=new)
    return preview


def complete_preview(preview):
    return not preview["omitted_files"] and all(
        not item.get("reason")
        and not item.get("truncated")
        and "\ufffd" not in item["path"]
        and "[redacted]" not in item["path"]
        and "[redacted]" not in item["diff"]
        and (item["diff"] or item["old_mode"] != item["new_mode"])
        for item in preview["files"]
    )


def transfer_context(review):
    # Synthetic commit IDs (including the labels in Git's drafts) vary by retry.
    return {
        key: review[key]
        for key in (
            "commit",
            "automatic_tree",
            "recorded_tree",
            "rebuilt_tree",
            "paths",
        )
    }


def merge_tree(lab, current, incoming, base=None):
    """Return Git's merge tree and the mode and blob for each unmerged stage."""
    options = ["--merge-base=" + base] if base else []
    result = git(
        lab,
        "-c",
        "merge.conflictStyle=diff3",
        "-c",
        "core.abbrev=40",
        "merge-tree",
        "--write-tree",
        "-z",
        *options,
        current,
        incoming,
        check=False,
    )
    fields = result.stdout.decode("utf-8", "replace").split("\0")
    if result.returncode == 0:
        return fields[0], {}
    if result.returncode != 1:
        return None, {}
    # NUL-delimited index records end before Git's informational messages.
    stages = {}
    for field in fields[1:]:
        if not field:
            break
        metadata, path = field.split("\t", 1)
        mode, blob, stage = metadata.split()
        stages.setdefault(path, {})[stage] = (mode, blob)
    return (fields[0] if stages else None), stages


def match_historical_conflicts(lab, automatic, rebuilt, recorded, stages):
    """Compare diff3 drafts after the caller has verified exact Git stage equality."""
    paths = list(stages)
    if len(paths) > PATH_LIMIT or any(
        "\ufffd" in path or redact(path) != path for path in paths
    ):
        return None, []
    drafts = conflict_files(lab, automatic, paths)
    rebuilt_files = conflict_files(lab, rebuilt, paths)
    recorded_files = conflict_files(lab, recorded, paths)
    replacements = {}
    matches = []
    # Only the SHA labels on marker lines may differ across isolated replays.
    labels = re.compile(r"(?m)^(<{7,}|\|{7,}|>{7,}) [0-9a-f]{40}(?=\r?$)")
    for old, new, final in zip(drafts, rebuilt_files, recorded_files, strict=True):
        path = old["path"]
        versions = stages[path]
        modes = {mode for mode, _ in versions.values()}
        if (
            versions.keys() != {"1", "2", "3"}
            or len(modes) != 1
            or not modes <= {"100644", "100755"}
            or any("draft" not in file for file in (old, new, final))
            or not re.search(r"(?m)^<{7,} ", old["draft"])
            or re.search(r"(?m)^(?:<{7,}|\|{7,}|>{7,})(?:[ \t]|\r?$)", final["draft"])
            or labels.sub(r"\1", old["draft"]) != labels.sub(r"\1", new["draft"])
        ):
            return None, []
        replacements[path] = old["draft"].encode()
        matches.append(
            {
                "path": path,
                "mode": versions["1"][0],
                "base_blob": versions["1"][1],
                "rebuilt_blob": versions["2"][1],
                "incoming_blob": versions["3"][1],
            }
        )
    # Keep every unrelated rebuilt file. Use stable original labels for the
    # proposal diff and the three-way transfer of the recorded resolution.
    normalized, _ = resolve_tree(lab, rebuilt, replacements)
    return normalized, matches


def transfer_conflict(lab, review, tree, stages):
    paths = list(stages)
    conflict = dict(
        review,
        reason="Historical edits conflict with the rebuilt merge",
        paths=[redact(path) for path in paths],
        can_resolve=False,
    )
    if (
        not paths
        or len(paths) > PATH_LIMIT
        or paths != conflict["paths"]
        or any("\ufffd" in path for path in paths)
    ):
        return conflict

    files = conflict_files(lab, tree, paths)
    for item in files:
        versions = stages[item["path"]]
        modes = {mode for mode, _ in versions.values()}
        if "draft" not in item or len(modes) != 1 or not modes <= {"100644", "100755"}:
            return conflict
        if versions.keys() in ({"1", "2"}, {"1", "3"}):
            item.update(
                allow_delete=True,
                deleted_side="rebuilt" if "2" not in versions else "recorded",
            )
        elif versions.keys() in ({"1", "2", "3"}, {"2", "3"}) and re.search(
            r"(?m)^<{7,} ", item["draft"]
        ):
            item["allow_delete"] = False
        else:
            return conflict
    return dict(conflict, can_resolve=True, conflict_files=files)


def review_edits(
    lab, original, automatic, recorded, rebuilt, resolution=None, matches=()
):
    review = {
        "commit": original,
        "automatic_tree": automatic,
        "recorded_tree": recorded,
        "rebuilt_tree": rebuilt,
        "historical_diff": tree_preview(lab, automatic, recorded),
        "can_apply": False,
    }
    if matches:
        review["matched_conflicts"] = matches
    if not complete_preview(review["historical_diff"]):
        return dict(review, reason="Historical changes cannot be fully previewed")
    # Keep the patch base independent of either alternative parent.
    base = out(lab, "commit-tree", automatic, "-m", "Automatic merge")
    target = out(lab, "commit-tree", rebuilt, "-m", "Rebuilt merge")
    proposed, stages = merge_tree(lab, target, original, base)
    if stages:
        conflict = transfer_conflict(lab, review, proposed, stages)
        if (
            not conflict["can_resolve"]
            or not resolution
            or (resolution["context"] != transfer_context(conflict))
        ):
            return conflict
        replacements = resolution["files"]
        if replacements.keys() != set(conflict["paths"]) or any(
            replacements[item["path"]] is None and not item["allow_delete"]
            for item in conflict["conflict_files"]
        ):
            return conflict
        proposed, _ = resolve_tree(
            lab,
            proposed,
            {
                path: text.encode() if text is not None else None
                for path, text in replacements.items()
            },
        )
        review["resolution"] = resolution["audit"]
    elif not proposed:
        return dict(review, reason="Git could not transfer the historical edits")
    if matches:
        # A matched conflict must end with the recorded file and mode, even
        # when other files in this merge also needed a transfer resolution.
        changed = git(
            lab, "diff", "--no-renames", "--name-only", "-z", recorded, proposed
        ).stdout.split(b"\0")
        if any(item["path"].encode() in changed for item in matches):
            return dict(
                review, reason="A matched conflict differs from its recorded resolution"
            )
    preview = tree_preview(lab, rebuilt, proposed)
    review.update(proposed_tree=proposed, proposed_diff=preview)
    if not complete_preview(preview):
        return dict(review, reason="Proposed changes cannot be fully previewed")
    return dict(review, can_apply=True)
