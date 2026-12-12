"""Review changes between an automatic merge and its recorded tree."""

from .analysis import redact
from .conflict_diff import text_diff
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


def review_edits(lab, original, automatic, recorded, rebuilt):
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
        "merge-tree",
        "--write-tree",
        "--name-only",
        "-z",
        "--merge-base=" + base,
        target,
        original,
        check=False,
    )
    fields = result.stdout.decode("utf-8", "replace").split("\0")
    if result.returncode == 1:
        paths = fields[1:]
        return dict(
            review,
            reason="Historical edits conflict with the rebuilt merge",
            paths=[redact(path) for path in paths[: paths.index("")]],
        )
    if result.returncode:
        return dict(review, reason="Git could not transfer the historical edits")
    proposed = fields[0]
    preview = tree_preview(lab, rebuilt, proposed)
    review.update(proposed_tree=proposed, proposed_diff=preview)
    if not complete_preview(preview):
        return dict(review, reason="Proposed changes cannot be fully previewed")
    return dict(review, can_apply=True)
