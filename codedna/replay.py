from pathlib import Path
from tempfile import TemporaryDirectory

from .analysis import revision, snapshot
from .store import git, out


def experiment(repo, head, omit, runner=None, *, omit_merge=False):
    revision(repo, head, omit)
    parents = out(repo, "show", "-s", "--format=%P", omit).split()
    later = out(
        repo, "rev-list", "--reverse", "--parents", f"{omit}..{head}"
    ).splitlines()
    report = {
        "baseline": head,
        "omitted": omit,
        "replay": [],
        "tests": {"status": "Not run"},
    }
    if len(parents) == 2 and omit_merge:
        if omit not in out(repo, "rev-list", "--first-parent", head).splitlines():
            return dict(report, status="Unsupported history")
        report["omission_base"] = parents[0]
    elif len(parents) != 1:
        return dict(report, status="Unsupported history")
    if any(len(row.split()) != 2 for row in later):
        return dict(report, status="Unsupported history")
    with TemporaryDirectory() as tmp:
        lab = Path(tmp)
        git(lab, "init", "--bare", "--template=")
        (lab / "objects/info/alternates").write_text(
            (repo.resolve() / "objects").as_posix() + "\n",
            encoding="utf-8",
            newline="\n",
        )
        current = parents[0]
        for row in later:
            original, parent = row.split()
            result = git(
                lab,
                "merge-tree",
                "--write-tree",
                "--name-only",
                "-z",
                "--merge-base=" + parent,
                current,
                original,
                check=False,
            )
            parts = result.stdout.decode("utf-8", "replace").split("\0")
            if result.returncode == 1:
                paths = parts[1:]
                return dict(
                    report,
                    status="Conflict",
                    failed=original,
                    paths=paths[: paths.index("")] if "" in paths else paths,
                )
            if result.returncode:
                return dict(report, status="Replay failed", failed=original)
            current = out(
                lab, "commit-tree", parts[0], "-p", current, "-m", "Replay " + original
            )
            report["replay"].append({"original": original, "alternative": current})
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
