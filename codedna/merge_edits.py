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


def transfer_conflict(lab, review, fields):
    # NUL-delimited index records end before Git's informational messages.
    stages = {}
    for field in fields[1:]:
        if not field:
            break
        metadata, path = field.split("\t", 1)
        mode, _, stage = metadata.split()
        stages.setdefault(path, {})[stage] = mode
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

    files = conflict_files(lab, fields[0], paths)
    for item in files:
        versions = stages[item["path"]]
        modes = set(versions.values())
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


def review_edits(lab, original, automatic, recorded, rebuilt, resolution=None):
    review = {
        "commit": original,
        "automatic_tree": automatic,
        "recorded_tree": recorded,
        "rebuilt_tree": rebuilt,
        "historical_diff": tree_preview(lab, automatic, recorded),
        "can_apply": False,
    }
    if not complete_preview(review["historical_diff"]):
        return dict(review, reason="Historical changes cannot be fully previewed")
    # Keep the patch base independent of either alternative parent.
    base = out(lab, "commit-tree", automatic, "-m", "Automatic merge")
    target = out(lab, "commit-tree", rebuilt, "-m", "Rebuilt merge")
    result = git(
        lab,
        "-c",
        "merge.conflictStyle=diff3",
        "merge-tree",
        "--write-tree",
        "-z",
        "--merge-base=" + base,
        target,
        original,
        check=False,
    )
    fields = result.stdout.decode("utf-8", "replace").split("\0")
    proposed = fields[0]
    if result.returncode == 1:
        conflict = transfer_conflict(lab, review, fields)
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
    elif result.returncode:
        return dict(review, reason="Git could not transfer the historical edits")
    preview = tree_preview(lab, rebuilt, proposed)
    review.update(proposed_tree=proposed, proposed_diff=preview)
    if not complete_preview(preview):
        return dict(review, reason="Proposed changes cannot be fully previewed")
    return dict(review, can_apply=True)
