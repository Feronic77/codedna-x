"""Pin committed Git objects in application-owned storage."""

import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path


def git(repo, *args, check=True, input_bytes=None):
    env = {
        k: os.environ[k]
        for k in ("PATH", "SystemRoot", "TEMP", "TMP", "LANG")
        if k in os.environ
    }
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="https",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_LFS_SKIP_SMUDGE="1",
    )
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "credential.helper=",
            "-c",
            "http.followRedirects=false",
            "-c",
            "user.name=CodeDNA",
            "-c",
            "user.email=lab@localhost",
            *args,
        ],
        cwd=repo,
        env=env,
        input=input_bytes,
        check=False,
        capture_output=True,
        timeout=90,
    )
    if check and result.returncode:
        raise ValueError("Git could not complete " + args[0])
    return result


def out(repo, *args):
    return git(repo, *args).stdout.decode("utf-8", "replace").strip()


def transfer(source, dest, budget):
    info = source.lstat()
    if (
        source.is_symlink()
        or source.is_junction()
        or getattr(info, "st_file_attributes", 0) & 1024
    ):
        raise ValueError("Linked Git metadata is unsupported")
    if stat.S_ISDIR(info.st_mode):
        dest.mkdir(exist_ok=True)
        for item in source.iterdir():
            if item.name == "info" and source.name == "objects":
                if (item / "alternates").exists():
                    raise ValueError("Shared object stores are unsupported")
                continue
            transfer(item, dest / item.name, budget)
    elif stat.S_ISREG(info.st_mode):
        budget[0] -= info.st_size
        if budget[0] < 0:
            raise ValueError("Local object store exceeds 256 MiB")
        shutil.copyfile(source, dest)
    else:
        raise ValueError("Unsupported Git metadata")


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS repositories(id TEXT PRIMARY KEY,name TEXT,head TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS experiment_reports("
                "id TEXT PRIMARY KEY, repository_id TEXT NOT NULL, created_at TEXT NOT NULL, body TEXT NOT NULL)"
            )

    def db(self):
        return sqlite3.connect(self.root / "registry.sqlite")

    def list(self):
        with self.db() as db:
            db.row_factory = sqlite3.Row
            return [
                dict(r)
                for r in db.execute("SELECT * FROM repositories ORDER BY rowid DESC")
            ]

    def ingest(self, source):
        key = uuid.uuid4().hex
        remote = re.fullmatch(
            r"https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?/?", source, re.ASCII
        )
        local = None
        if remote:
            name = remote[2]
            if name in (".", ".."):
                raise ValueError("Invalid repository URL")
        else:
            if "://" in source or source.startswith(("//", "\\\\")):
                raise ValueError("Use a public GitHub HTTPS URL or local directory")
            local = Path(source).resolve()
            if self.root.is_relative_to(local) or not (local / ".git").is_dir():
                raise ValueError("Select a working repository outside managed storage")
            name = local.name
        with tempfile.TemporaryDirectory(dir=self.root) as work:
            dest = Path(work) / "bare"
            if remote:
                git(work, "clone", "--bare", "--template=", "--", source, str(dest))
            else:
                meta = local / ".git"
                if meta.is_symlink() or meta.is_junction():
                    raise ValueError("Linked metadata is unsupported")
                git(work, "init", "--bare", "--template=", str(dest))
                budget = [256 * 1024**2]
                for entry in ("objects", "refs", "packed-refs", "HEAD"):
                    if (meta / entry).exists():
                        transfer(meta / entry, dest / entry, budget)
            head = out(dest, "rev-parse", "--verify", "HEAD^{commit}")
            with self.db() as db:
                db.execute("INSERT INTO repositories VALUES(?,?,?)", (key, name, head))
                dest.rename(self.root / key)
        return {"id": key, "name": name, "head": head}

    def resolve(self, key):
        with self.db() as db:
            row = db.execute(
                "SELECT head FROM repositories WHERE id=?", (key,)
            ).fetchone()
        if not row:
            raise ValueError("Unknown repository")
        return self.root / key, row[0]

    def save_report(self, key, mode, result):
        report = {
            "schema_version": 1,
            "id": uuid.uuid4().hex,
            "repository_id": key,
            "created_at": datetime.now(UTC).isoformat(),
            "mode": mode,
            **{
                field: value
                for field, value in result.items()
                if field not in {"original_graph", "alternative_graph"}
            },
        }
        with self.db() as db:
            db.execute(
                "INSERT INTO experiment_reports VALUES(?,?,?,?)",
                (report["id"], key, report["created_at"], json.dumps(report)),
            )
        return report

    def report_list(self, key):
        self.resolve(key)
        with self.db() as db:
            return [
                {"id": report, "created_at": created, "mode": mode, "status": status}
                for report, created, mode, status in db.execute(
                    "SELECT id, created_at, json_extract(body, '$.mode'),"
                    " json_extract(body, '$.status') FROM experiment_reports"
                    " WHERE repository_id=? ORDER BY rowid DESC LIMIT 100",
                    (key,),
                )
            ]

    def report(self, key, report_id, *, include_retry=False):
        with self.db() as db:
            row = db.execute(
                "SELECT body FROM experiment_reports WHERE repository_id=? AND id=?",
                (key, report_id),
            ).fetchone()
        if not row:
            raise ValueError("Unknown experiment report")
        report = json.loads(row[0])
        if not include_retry:
            reusable = report.pop("_reusable", None)
            if reusable is not None:
                report["reuse_settings"] = reusable["settings"]
            retry = report.pop("_retry", None)
            if retry is not None and report["status"] == "Conflict":
                report["can_retry"] = bool(report["paths"]) and all(
                    "draft" in item for item in report["conflict_files"]
                )
        return report

    def decision_reports(self, key, sha):
        with self.db() as db:
            rows = db.execute(
                "SELECT id, json_extract(body, '$.baseline'), json_extract(body, '$.mode'),"
                " json_extract(body, '$.status') FROM experiment_reports WHERE repository_id=?"
                " AND json_extract(body, '$.decision.commit')=? ORDER BY rowid DESC LIMIT 10",
                (key, sha),
            )
            return [
                {"id": report, "baseline": baseline, "mode": mode, "status": status}
                for report, baseline, mode, status in rows
            ]

    def pytest_baselines(self, key, sha):
        with self.db() as db:
            rows = db.execute(
                "SELECT id, json_extract(body, '$.tests.baseline.counts'),"
                " json_extract(body, '$.tests.baseline.exit_code') FROM experiment_reports"
                " WHERE repository_id=? AND json_extract(body, '$.baseline')=?"
                " AND json_extract(body, '$.tests.suite_commit')=?"
                " AND json_extract(body, '$.mode')='pytest'"
                " AND json_type(body, '$.tests.baseline.counts')='object'"
                " ORDER BY rowid DESC LIMIT 5",
                (key, sha, sha),
            )
            return [
                {"report_id": report, "counts": json.loads(counts), "exit_code": code}
                for report, counts, code in rows
            ]

    def reports_for_intervention(self, key, sha):
        with self.db() as db:
            rows = db.execute(
                "SELECT id, COALESCE(json_extract(body, '$.intervention'), 'omit')"
                " FROM experiment_reports WHERE repository_id=? AND ("
                " json_extract(body, '$.omitted')=? OR json_extract(body, '$.fix')=?"
                " OR json_extract(body, '$.decision.commit')=?)"
                " ORDER BY CASE WHEN json_extract(body, '$.mode')='pytest' THEN 0 ELSE 1 END,"
                " rowid DESC LIMIT 20",
                (key, sha, sha, sha),
            )
            return list(rows)
