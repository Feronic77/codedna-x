"""Check five hand-picked upstream Python moves using existing local imports."""

import argparse
import os

from codedna.analysis import revision
from codedna.code_trace import _function_history
from codedna.store import Store, out

# Commit, parent path/name/line, moved path/name/line.
SAMPLES = {
    "click": [
        (
            "edcd2dc240f7f97ca5ef5b3c1f43c34234e2fee3",
            "src/click/core.py",
            "MultiCommand.invoke",
            1654,
            "src/click/core.py",
            "Group.invoke",
            1748,
        ),
        (
            "955beb8fd0657c6c3c59b27dfeebb8e6d0d17ce7",
            "click/core.py",
            "Command.make_context",
            373,
            "click/core.py",
            "BaseCommand.make_context",
            284,
        ),
        (
            "1103c5cac2a9336dad3b4b5ce1a25a0bcff49ec0",
            "tests/test_utils.py",
            "test_full_prompt_passed_to_readline",
            107,
            "tests/test_utils_2/test_prompt.py",
            "test_full_prompt_passed_to_readline",
            45,
        ),
    ],
    "itsdangerous": [
        (
            "8e611d7373acc874cc8bd3fc480cf3cf7b5b6a10",
            "src/itsdangerous/__init__.py",
            "Signer.unsign",
            388,
            "src/itsdangerous/signer.py",
            "Signer.unsign",
            166,
        ),
        (
            "8e611d7373acc874cc8bd3fc480cf3cf7b5b6a10",
            "src/itsdangerous/__init__.py",
            "URLSafeSerializerMixin.dump_payload",
            922,
            "src/itsdangerous/url_safe.py",
            "URLSafeSerializerMixin.dump_payload",
            41,
        ),
    ],
}


def audit(repo, head, sha, old_path, old_name, old_line, path, name, line):
    revision(repo, head, sha)
    parent = out(repo, "rev-parse", sha + "^1")
    change = next(_function_history(repo, sha, path, name), None)
    if not change or not change.lineage:
        return "missing"
    previous, moved = change.lineage[-1]

    def endpoint(node):
        return node["commit"], node["path"], node["symbol"], node["line"]

    if (
        endpoint(previous) != (parent, old_path, old_name, old_line)
        or endpoint(moved) != (sha, path, name, line)
        or moved["relation"] != "Moved definition"
        or change.commit == sha
        or change.symbol != old_name
    ):
        return "incorrect"
    return "matched"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("click_id")
    parser.add_argument("itsdangerous_id")
    args = parser.parse_args()
    store = Store(os.getenv("CODEDNA_STATE", ".codedna"))
    passed = True
    for project, key in (
        ("click", args.click_id),
        ("itsdangerous", args.itsdangerous_id),
    ):
        repo, head = store.resolve(key)
        for sample in SAMPLES[project]:
            result = audit(repo, head, *sample)
            print(project, sample[0], sample[-2], result, flush=True)
            passed &= result == "matched"
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
