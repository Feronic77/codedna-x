"""Feed bounded regular blobs into a disposable Linux container over stdin."""

import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import time
import uuid
from pathlib import PurePosixPath

from .analysis import files
from .store import git

BOOT = """import os,sys,tarfile,unittest
os.chdir('/tmp')
with tarfile.open(fileobj=sys.stdin.buffer, mode='r|*') as archive:
    archive.extractall(filter='data')
sys.path.insert(0, '/tmp')
suite = unittest.defaultTestLoader.discover('tests')
if not suite.countTestCases(): sys.exit(5)
result = unittest.TextTestRunner().run(suite)
sys.exit(6 if result.errors else 0 if result.wasSuccessful() else 1)
"""


def package(repo, base, state, *, probe=None):
    buf = io.BytesIO()
    total = 0
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for commit, suite in ((state, False), (base, True)):
            if suite and probe is not None:
                info = tarfile.TarInfo("tests/test_codedna_probe.py")
                info.size = len(probe)
                tar.addfile(info, io.BytesIO(probe))
                continue
            for name, oid, size in files(repo, commit):
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or "\\" in name:
                    raise ValueError("Unsafe tracked path")
                if name.startswith("tests/") != suite:
                    continue
                total += size
                if total > 32 * 1024**2 or len(tar.members) >= 4000:
                    raise ValueError("Sandbox input exceeds budget")
                info = tarfile.TarInfo(name)
                info.size = size
                tar.addfile(info, io.BytesIO(git(repo, "cat-file", "blob", oid).stdout))
    return buf.getvalue()


def paired(repo, head, alternative, *, probe=None):
    if os.getenv("CODEDNA_ENABLE_TESTS") != "1" or not shutil.which("docker"):
        return {
            "status": "Unavailable",
            "reason": "Enable the Linux Docker runner to execute tests.",
        }
    image = os.getenv("CODEDNA_TEST_IMAGE", "python:3.12-slim")
    inspected = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Os}} {{.Id}}", image],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if inspected.returncode or not inspected.stdout.startswith("linux sha256:"):
        return {"status": "Unavailable", "reason": "Local Linux image required"}
    if probe is None and not any(
        p.startswith("tests/test") and p.endswith(".py")
        for p, _, _ in files(repo, head)
    ):
        return {"status": "No baseline unittest suite"}
    digest = inspected.stdout.split()[1]
    report = {"status": "Completed", "image": digest}
    if probe is None:
        report["suite_commit"] = head
    else:
        report["probe_sha256"] = hashlib.sha256(probe).hexdigest()
    for label, rev in (("baseline", head), ("alternative", alternative)):
        payload = package(repo, head, rev, probe=probe)
        name = "codedna-" + uuid.uuid4().hex
        command = [
            "docker",
            "run",
            "--rm",
            "-i",
            "--pull=never",
            "--name",
            name,
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--user=65534:65534",
            "--cpus=1",
            "--memory=256m",
            "--memory-swap=256m",
            "--pids-limit=64",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=64m",
            "--log-driver=none",
            "--entrypoint=python",
            digest,
            "-I",
            "-B",
            "-c",
            BOOT,
        ]
        start = time.monotonic()
        run_status = None
        try:
            run = subprocess.run(
                command,
                check=False,
                input=payload,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=45,
            )
            run_status = run.returncode
            status = {0: "Passed", 1: "Failed", 5: "No tests", 6: "Test error"}.get(
                run_status, "Runner error"
            )
        except subprocess.TimeoutExpired:
            status = "Timed out"
        finally:
            subprocess.run(
                ["docker", "rm", "-f", name],
                check=False,
                capture_output=True,
                timeout=10,
            )
        report[label] = {
            "status": status,
            "seconds": round(time.monotonic() - start, 3),
        }
        if run_status is not None:
            report[label]["exit_code"] = run_status
    return report
