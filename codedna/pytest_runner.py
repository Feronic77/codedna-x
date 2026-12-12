"""Compare one pinned pytest suite across two isolated snapshots."""

import json
import os
import subprocess
import tempfile
import time
import uuid

from .analysis import redact
from .sandbox import container_command, package
from .store import git, out

BOOT = """import contextlib, json, os, sys, tarfile, platform
import xml.etree.ElementTree as ET
from importlib.metadata import PackageNotFoundError, version
try:
    import coverage
except ImportError:
    coverage = None
os.chdir('/tmp')
with tarfile.open(fileobj=sys.stdin.buffer, mode='r|*') as archive:
    archive.extractall(filter='data')
sys.path[:0] = ['/tmp/src', '/tmp/tests', '/tmp']
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
import pytest
args = ['-q', '-p', 'no:cacheprovider', '--junitxml=/tmp/results.xml',
        '--basetemp=/tmp/pytest-run', 'tests']
measurement = None
if coverage is not None and hasattr(coverage.Coverage, 'json_report') and os.path.isdir('/tmp/src'):
    measurement = coverage.Coverage(data_file=None, config_file=False, source=['/tmp/src'])
with open(os.devnull, 'w') as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
    if measurement:
        measurement.start()
    try:
        code = pytest.main(args + extra_options)
    finally:
        if measurement:
            measurement.stop()
coverage_totals = None
if measurement and code in (0, 1):
    try:
        measurement.json_report(outfile='/tmp/coverage.json')
        with open('/tmp/coverage.json', encoding='utf-8') as payload:
            totals = json.load(payload)['totals']
        coverage_totals = [totals['covered_lines'], totals['num_statements']]
    except (coverage.CoverageException, OSError, ValueError, KeyError):
        pass
root = ET.parse('/tmp/results.xml').getroot()
suite = root.find('testsuite')
cases = []
for case in suite.findall('testcase'):
    for tag in ('failure', 'error', 'skipped'):
        event = case.find(tag)
        if event is not None:
            name = case.get('classname') + '::' + case.get('name')
            if len(cases) < 200:
                cases.append([tag, name[:300], (event.get('message') or '')[:500]])
            break
environment = dict(python=platform.python_version(), pytest=pytest.__version__)
try:
    environment['freezegun'] = version('freezegun')
except PackageNotFoundError:
    pass
print(json.dumps(dict(**environment, counts=suite.attrib, cases=cases, coverage_counts=coverage_totals)))
sys.exit(code)
"""


def run_upstream(repo, baseline, alternative, *, diagnostic=False, suite_commit=None):
    if os.getenv("CODEDNA_ENABLE_TESTS") != "1":
        return {
            "status": "Unavailable",
            "reason": "Enable sandbox tests on the server.",
        }
    configs = ["pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg"]

    def configuration(commit):
        return git(repo, "ls-tree", "-z", commit, "--", *configs).stdout

    if configuration(baseline) != configuration(alternative):
        return {
            "status": "Unavailable",
            "reason": "The snapshots have different pytest configuration.",
        }
    if (
        git(
            repo, "cat-file", "-t", f"{suite_commit or baseline}:tests", check=False
        ).stdout.strip()
        != b"tree"
    ):
        return {
            "status": "Unavailable",
            "reason": "The selected suite has no tests/ directory.",
        }
    image = os.getenv("CODEDNA_PYTEST_IMAGE", "codedna-itsdangerous-pytest:local")
    try:
        inspected = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Os}} {{.Id}}", image],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return {
            "status": "Unavailable",
            "reason": "A local pytest Docker image is required.",
        }
    if len(inspected) != 2 or inspected[0] != "linux":
        return {
            "status": "Unavailable",
            "reason": "The pytest runner requires a local Linux image.",
        }
    digest = inspected[1]
    suite = suite_commit or baseline
    report = {
        "status": "Completed",
        "image": digest,
        "suite_commit": suite,
        "suite_tree": out(repo, "rev-parse", f"{suite}:tests"),
    }
    extra_options = (
        ["-W", "ignore:datetime.datetime.utcfromtimestamp():DeprecationWarning"]
        if diagnostic
        else []
    )
    report["extra_pytest_options"] = extra_options
    boot = f"extra_options = {extra_options!r}\n" + BOOT
    for label, state in (("baseline", baseline), ("alternative", alternative)):
        data = package(repo, suite, state)
        name = "codedna-pytest-" + uuid.uuid4().hex
        start = time.monotonic()
        with tempfile.TemporaryFile() as output:
            try:
                run = subprocess.run(
                    container_command(digest, name, boot),
                    input=data,
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=45,
                )
            except subprocess.TimeoutExpired:
                report[label] = {"status": "Timed out"}
                report["status"] = "Incomplete"
                continue
            finally:
                subprocess.run(
                    ["docker", "rm", "-f", name],
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
            output.seek(0)
            try:
                evidence = json.loads(output.read(256 * 1024))
            except ValueError:
                report[label] = {
                    "status": "No test report",
                    "exit_code": run.returncode,
                }
                report["status"] = "Incomplete"
                continue
        evidence["cases"] = [
            [kind, redact(name), redact(message)]
            for kind, name, message in evidence["cases"]
        ]
        counts = evidence.pop("coverage_counts", None)
        evidence.pop("line_coverage", None)
        if (
            isinstance(counts, list)
            and len(counts) == 2
            and all(type(value) is int for value in counts)
            and 0 <= counts[0] <= counts[1] <= 32 * 1024**2
            and counts[1] > 0
            and run.returncode in (0, 1)
        ):
            evidence["line_coverage"] = {
                "scope": "src/",
                "covered": counts[0],
                "statements": counts[1],
            }
        report[label] = {
            **evidence,
            "exit_code": run.returncode,
            "wall_seconds": round(time.monotonic() - start, 3),
        }
    return report
