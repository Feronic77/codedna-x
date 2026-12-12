"""Build bounded, redacted text comparisons for conflict reports."""

from difflib import unified_diff
from io import StringIO

from .analysis import redact
from .store import git, out

FILE_LIMIT = 128 * 1024
TOTAL_LIMIT = 1024**2
PATH_LIMIT = 50


def conflict_files(lab, tree, paths):
    remaining = FILE_LIMIT
    files = []
    for path in paths:
        item = {"path": path}
        files.append(item)
        entry = out(lab, "--literal-pathspecs", "ls-tree", tree, "--", path).split()
        if not entry or entry[0] not in ("100644", "100755"):
            continue
        blob = entry[2]
        size = int(out(lab, "cat-file", "-s", blob))
        if size > remaining:
            continue
        raw = git(lab, "cat-file", "blob", blob).stdout
        try:
            draft = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        logical = draft.replace("\r\n", "\n")
        mixed_endings = "\r" in logical or (
            "\r\n" in draft and draft.count("\n") != draft.count("\r\n")
        )
        if "\0" not in draft and not mixed_endings and redact(draft) == draft:
            item["draft"] = draft
            remaining -= size
    return files


def resolve_tree(lab, tree, replacements):
    resolved = []
    changes = bytearray()
    git(lab, "read-tree", tree)
    for path, content in replacements.items():
        listing = out(lab, "--literal-pathspecs", "ls-tree", tree, "--", path).split()
        if not listing or listing[0] not in ("100644", "100755"):
            raise ValueError("Conflict resolution requires a regular file")
        if content is None:
            mode, blob = "0", None
        else:
            mode = listing[0]
            result = git(lab, "hash-object", "-w", "--stdin", input_bytes=content)
            blob = result.stdout.decode("ascii").strip()
        # Mode zero removes a path from the temporary bare index.
        changes.extend(f"{mode} {blob or '0' * 40}\t{path}\0".encode())
        resolved.append({"path": path, "blob": blob})
    git(lab, "update-index", "-z", "--index-info", input_bytes=bytes(changes))
    tree = out(lab, "write-tree")
    return tree, resolved


def read_text(repo, revision, path, remaining):
    entry = git(
        repo, "--literal-pathspecs", "ls-tree", revision, "--", path
    ).stdout.split()
    if not entry:
        return "", 0
    if entry[0] not in (b"100644", b"100755"):
        raise ValueError("A snapshot path is not a regular file.")
    oid = entry[2].decode()
    size = int(git(repo, "cat-file", "-s", oid).stdout)
    if size > min(remaining, FILE_LIMIT):
        raise ValueError("File exceeds the text diff limits.")
    try:
        text = git(repo, "cat-file", "blob", oid).stdout.decode()
    except UnicodeDecodeError as exc:
        raise ValueError("A snapshot file is not UTF-8 text.") from exc
    return text, size


def text_diff(repo, baseline, paths, *, replacements=None, alternative=None):
    files = []
    remaining = TOTAL_LIMIT
    output_budget = FILE_LIMIT
    for path in paths[:PATH_LIMIT]:
        file = {"path": path}
        files.append(file)
        try:
            original, original_size = read_text(repo, baseline, path, remaining)
            remaining -= original_size
            if replacements is None:
                resolved, resolved_size = read_text(repo, alternative, path, remaining)
            else:
                resolved = replacements[path]
                resolved_size = len(resolved.encode())
                if resolved_size > min(remaining, FILE_LIMIT):
                    raise ValueError("File exceeds the text diff limits.")
            remaining -= resolved_size
            if "\0" in original or "\0" in resolved:
                raise ValueError("Binary content cannot be previewed.")
        except ValueError as exc:
            file["reason"] = str(exc)
            continue
        lines = unified_diff(
            StringIO(original, newline="\n").readlines(),
            StringIO(resolved, newline="\n").readlines(),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
        patch = redact(
            "".join(
                line
                if line.endswith("\n")
                else line + "\n\\ No newline at end of file\n"
                for line in lines
            )
        )
        file["diff"] = patch[:output_budget]
        if len(patch) > output_budget:
            file["truncated"] = True
        output_budget -= len(file["diff"])
    return {
        "baseline": baseline,
        "files": files,
        "omitted_files": max(0, len(paths) - PATH_LIMIT),
    }
