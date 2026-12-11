"""Evaluate structural and unsupported questions against a pinned upstream tree."""

import json
import os
import sys
from pathlib import Path

from codedna.retrieve import ask
from codedna.store import Store, out

HEAD = "672971d66a2ef9f85151e53283113f33d642dabd"
CASES = [
    ("Where is TimestampSigner defined?", "src/itsdangerous/timed.py:22"),
    ("Which file defines the BadSignature class?", "src/itsdangerous/exc.py:22"),
    ("Locate the base64_encode function.", "src/itsdangerous/encoding.py:20"),
    ("Where is want_bytes declared?", "src/itsdangerous/encoding.py:11"),
    (
        "Where is the URLSafeSerializer class defined?",
        "src/itsdangerous/url_safe.py:72",
    ),
    ("Which function rotates PostgreSQL backups?", None),
    ("Where is the KafkaPublisher class defined?", None),
    ("Why did the authors choose TimestampSigner over a database?", None),
    ("How much RAM does base64_encode use on a 10 MB input?", None),
    ("Which commit deployed the billing dashboard to Kubernetes?", None),
]


def main():
    os.environ.update(CODEDNA_OLLAMA="1", CODEDNA_EMBED_MODEL="all-minilm")
    store = Store(".codedna")
    item = next((r for r in store.list() if r["name"] == "itsdangerous"), None)
    if item is None:
        item = store.ingest("https://github.com/pallets/itsdangerous")
    repo, _ = store.resolve(item["id"])
    rows = []
    for query, gold in CASES:
        row = {"question": query, "gold": gold}
        for mode in ("vector", "hybrid"):
            answer = ask(repo, HEAD, query, hybrid=mode == "hybrid")
            assert answer["retriever"] == "Ollama embeddings"
            hits = answer["evidence"]
            for hit in hits:
                if "path" in hit:
                    assert hit["commit"] == HEAD
                    hit["source"] = (
                        out(repo, "show", HEAD + ":" + hit["path"])
                        .splitlines()[hit["line"] - 1]
                        .strip()
                    )
                else:
                    hit["source"] = out(
                        repo, "show", "-s", "--format=%s", hit["commit"]
                    )
            row[mode] = {"classification": answer["classification"], "hits": hits}
        rows.append(row)
    Path(sys.argv[1]).write_text(
        json.dumps({"head": HEAD, "results": rows}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
