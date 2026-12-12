from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .analysis import redact, revision, snapshot
from .conflict_diff import text_diff
from .merge_edits import review_edits
from .store import git, out

CONFLICT_PREVIEW_LIMIT = 128 * 1024


def conflict_files(lab, tree, paths):
    remaining = CONFLICT_PREVIEW_LIMIT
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


@contextmanager
def isolated_repo(repo):
    with TemporaryDirectory() as tmp:
        lab = Path(tmp)
        git(lab, "init", "--bare", "--template=")
        (lab / "objects/info/alternates").write_text(
            (repo.resolve() / "objects").as_posix() + "\n",
            encoding="utf-8",
            newline="\n",
        )
        yield lab


def complete_experiment(lab, head, current, report, runner):
    changed = git(lab, "diff", "--name-only", "-z", head, current).stdout
    report.update(
        status="Reconstructed",
        alternative=current,
        alternative_tree=out(lab, "rev-parse", current + "^{tree}"),
        changed=[p.decode("utf-8", "replace") for p in changed.split(b"\0") if p],
        original_graph=snapshot(lab, head),
        alternative_graph=snapshot(lab, current),
    )
    if runner:
        report["tests"] = runner(lab, head, current)
    return report


def branch_steps(repo, omit, head):
    rows = out(
        repo,
        "rev-list",
        "--ancestry-path",
        "--topo-order",
        "--reverse",
        "--parents",
        "--max-count=201",
        f"{omit}..{head}",
    ).splitlines()
    if len(rows) > 200:
        raise ValueError("Branch replay supports at most 200 affected descendants")
    steps = []
    for row in rows:
        commit, *parents = row.split()
        if len(parents) not in (1, 2):
            raise ValueError("Branch replay requires one or two parents per descendant")
        steps.append((commit, parents[0], "replayed", parents[1:]))
    return steps


def verified_merge_base(lab, rebuilt):
    if rebuilt[0] == rebuilt[1]:
        return None, "The omission would collapse both parents into one"
    bases = git(lab, "merge-base", "--all", *rebuilt, check=False)
    if bases.returncode or len(bases.stdout.split()) != 1:
        return None, "Rebuilt parents require one common merge base"
    return bases.stdout.decode().strip(), None


def experiment(
    repo,
    head,
    omit,
    runner=None,
    *,
    omit_merge=False,
    preserve_merges=False,
    resolutions=None,
    apply_after=None,
    revert_decision=False,
    include_diff=False,
    reuse_contexts=None,
    approvals=None,
):
    if preserve_merges and (omit_merge or revert_decision or apply_after is not None):
        raise ValueError(
            "Preserving branches requires omission without first-parent mode"
        )
    if revert_decision and apply_after is not None:
        raise ValueError(
            "Decision reversal cannot be combined with applying a fix earlier"
        )
    if apply_after is None:
        revision(repo, head, omit)
    else:
        revision(repo, head, apply_after)
        revision(repo, omit, apply_after)
    parents = out(repo, "show", "-s", "--format=%P", omit).split()
    report = {
        "baseline": head,
        "replay": [],
        "tests": {"status": "Not run"},
    }
    if apply_after is None and not revert_decision:
        report["omitted"] = omit
    elif not revert_decision:
        report.update(intervention="apply_earlier", fix=omit, apply_after=apply_after)
    if revert_decision:
        report.update(intervention="revert_decision", decision={"commit": omit})
        if len(parents) not in (1, 2) or (len(parents) == 2 and not omit_merge):
            return dict(report, status="Unsupported history")
        if omit not in out(repo, "rev-list", "--first-parent", head).splitlines():
            return dict(report, status="Unsupported history")
        report["decision"].update(
            parent=parents[0],
            subject=redact(out(repo, "show", "-s", "--format=%s", omit)),
        )
        base = head
        steps = [(omit, parents[0], "reverted_at_baseline", [])]
    elif apply_after is not None:
        baseline_chain = out(repo, "rev-list", "--first-parent", head).splitlines()
        fix_chain = out(repo, "rev-list", "--first-parent", omit).splitlines()
        if (
            not parents
            or len(parents) > (2 if omit_merge else 1)
            or apply_after not in baseline_chain
            or apply_after not in fix_chain[1:]
            or (omit not in baseline_chain and head not in fix_chain)
        ):
            return dict(report, status="Unsupported history")
        ordered = baseline_chain[: baseline_chain.index(apply_after)][::-1]
        steps = [(omit, parents[0], "applied_earlier", [])]
        for original in ordered:
            if original == omit:
                continue
            original_parents = out(repo, "show", "-s", "--format=%P", original).split()
            if not 1 <= len(original_parents) <= (2 if omit_merge else 1):
                return dict(report, status="Unsupported history")
            steps.append((original, original_parents[0], "replayed", []))
        base = apply_after
    elif preserve_merges:
        if len(parents) not in (1, 2):
            return dict(report, status="Unsupported history")
        base = parents[0]
        steps = branch_steps(repo, omit, head)
        report.update(replay_mode="preserve_merges", omission_base=base)
    else:
        max_parents = 2 if omit_merge else 1
        if not 1 <= len(parents) <= max_parents:
            return dict(report, status="Unsupported history")
        history_mode = ["--first-parent"] if omit_merge else []
        if (
            omit_merge
            and omit not in out(repo, "rev-list", "--first-parent", head).splitlines()
        ):
            return dict(report, status="Unsupported history")
        later = out(
            repo, "rev-list", *history_mode, "--reverse", "--parents", f"{omit}..{head}"
        ).splitlines()
        rows = [row.split() for row in later]
        if any(not 2 <= len(row) <= max_parents + 1 for row in rows):
            return dict(report, status="Unsupported history")
        steps = [(row[0], row[1], "replayed", []) for row in rows]
        base = parents[0]
        if omit_merge:
            report.update(replay_mode="first_parent", omission_base=base)
    with isolated_repo(repo) as lab:
        current = base
        mapped = {omit: base}
        for original, parent, action, side in steps:
            original_parents = [parent, *side]
            rebuilt = (
                [mapped.get(p, p) for p in original_parents]
                if preserve_merges
                else [current]
            )
            current = rebuilt[0]
            delta_base, delta_target = (
                (original, parent) if revert_decision else (parent, original)
            )
            if side:
                historical = git(
                    lab, "merge-tree", "--write-tree", *original_parents, check=False
                )
                if historical.returncode:
                    return dict(
                        report,
                        status="Unsupported history",
                        failed=original,
                        reason="Git could not merge the original parents cleanly",
                    )
                automatic = historical.stdout.decode().strip()
                recorded = out(lab, "rev-parse", original + "^{tree}")
                delta_base, reason = verified_merge_base(lab, rebuilt)
                if reason:
                    return dict(
                        report,
                        status="Unsupported history",
                        failed=original,
                        reason=reason,
                    )
                delta_target = rebuilt[1]
            result = git(
                lab,
                "-c",
                "merge.conflictStyle=diff3",
                "merge-tree",
                "--write-tree",
                "--name-only",
                "-z",
                "--merge-base=" + delta_base,
                current,
                delta_target,
                check=False,
            )
            parts = result.stdout.decode("utf-8", "replace").split("\0")
            tree = parts[0]
            resolved = []
            if result.returncode == 1:
                paths = parts[1:]
                paths = paths[: paths.index("")] if "" in paths else paths
                replacements = (resolutions or {}).get(original, {})
                context = {
                    "current_tree": out(lab, "rev-parse", current + "^{tree}"),
                    "merge_base": delta_base,
                    "incoming": delta_target,
                }
                if side:
                    # Synthetic commit timestamps can vary across guided retries.
                    context = {
                        "current_tree": context["current_tree"],
                        "base_tree": out(lab, "rev-parse", delta_base + "^{tree}"),
                        "incoming_tree": out(
                            lab, "rev-parse", delta_target + "^{tree}"
                        ),
                    }
                expected = (reuse_contexts or {}).get(original)
                mismatch = expected is not None and (
                    expected != context or set(paths) != replacements.keys()
                )
                if not paths or mismatch or set(paths) != replacements.keys():
                    return dict(
                        report,
                        status="Conflict",
                        failed=original,
                        paths=paths,
                        conflict_files=conflict_files(lab, tree, paths),
                        reuse_mismatch=mismatch,
                    )
                git(lab, "read-tree", tree)
                for path in paths:
                    listing = out(
                        lab, "--literal-pathspecs", "ls-tree", tree, "--", path
                    ).split()
                    if not listing or listing[0] not in ("100644", "100755"):
                        raise ValueError("Conflict resolution requires a regular file")
                    blob = (
                        git(
                            lab,
                            "hash-object",
                            "-w",
                            "--stdin",
                            input_bytes=replacements[path],
                        )
                        .stdout.decode("ascii")
                        .strip()
                    )
                    git(lab, "update-index", "--cacheinfo", listing[0], blob, path)
                    resolved.append({"path": path, "blob": blob})
                tree = out(lab, "write-tree")
            elif result.returncode:
                return dict(report, status="Replay failed", failed=original)
            if side and automatic != recorded:
                review = review_edits(lab, original, automatic, recorded, tree)
                approval = (approvals or {}).get(original)
                if (
                    not review["can_apply"]
                    or not approval
                    or approval["review"] != review
                ):
                    return dict(
                        report,
                        status="Merge review required",
                        failed=original,
                        merge_review=review,
                    )
                tree = review["proposed_tree"]
                report.setdefault("approved_merges", []).append(approval)
            parent_args = [arg for sha in rebuilt for arg in ("-p", sha)]
            current = out(
                lab, "commit-tree", tree, *parent_args, "-m", "Replay " + original
            )
            entry = {"original": original, "alternative": current}
            if preserve_merges:
                mapped[original] = current
                entry.update(
                    original_parents=original_parents, alternative_parents=rebuilt
                )
            if report.get("replay_mode") == "first_parent":
                entry["first_parent"] = parent
            if apply_after is not None or revert_decision:
                entry["action"] = action
            if resolved:
                entry.update(resolutions=resolved, resolution_context=context)
                if expected is not None:
                    entry["reused_resolution"] = True
            report["replay"].append(entry)
        result = complete_experiment(lab, head, current, report, runner)
        if include_diff:
            result["final_diff"] = text_diff(
                lab, head, result["changed"], alternative=current
            )
        return result
