"""Rank only facts observed at or before the chosen revision."""

import json
import math
import os
import re
import urllib.request
from collections import Counter

from .analysis import snapshot, timeline
from .evidence import supported


def words(s):
    return Counter(re.findall(r"[a-z0-9]+", s.lower()))


def cosine(a, b):
    return sum(i * j for i, j in zip(a, b)) / (math.hypot(*a) * math.hypot(*b) or 1)


def rank(query, documents):
    if os.getenv("CODEDNA_OLLAMA") == "1":
        inputs = [query, *documents]
        vectors = []
        for start in range(0, len(inputs), 16):
            batch = inputs[start : start + 16]
            body = json.dumps(
                {
                    "model": os.getenv("CODEDNA_EMBED_MODEL", "all-minilm"),
                    "input": batch,
                }
            ).encode()
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/embed",
                body,
                {"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=60) as response:
                vectors.extend(json.load(response)["embeddings"])
        if len(vectors) != len(documents) + 1:
            raise ValueError("Embedding model returned incomplete results")
        return "Ollama embeddings", [cosine(vectors[0], v) for v in vectors[1:]]
    q = words(query)
    scores = []
    for doc in documents:
        d = words(doc)
        scores.append(
            sum(q[k] * d[k] for k in q)
            / (math.hypot(*q.values()) * math.hypot(*d.values()) or 1)
        )
    return "lexical cosine", scores


def ask(repo, commit, query, hybrid=True):
    graph = snapshot(repo, commit)
    facts = []
    for n in graph["nodes"]:
        for s in n["symbols"]:
            facts.append(
                {
                    "text": f"{n['path']} defines {s['name']}",
                    "path": n["path"],
                    "line": s["line"],
                    "kind": s["kind"],
                    "commit": commit,
                }
            )
    for e in graph["edges"]:
        facts.append(
            {
                "text": f"{e['source']} imports {e['target']}",
                "path": e["source"],
                "target": e["target"],
                "line": e["line"],
                "commit": commit,
            }
        )
    for c in timeline(repo, commit):
        facts.append(
            {"text": "Commit message: " + c.get("message", ""), "commit": c["commit"]}
        )
    model, scores = rank(query, [f["text"] for f in facts])
    eligible = [
        i for i, fact in enumerate(facts) if supported(query, fact, scores[i], model)
    ]
    if hybrid:
        paths = {
            n["path"] for n in graph["nodes"] if n["module"].lower() in query.lower()
        }
        for i, fact in enumerate(facts):
            if fact.get("target") in paths or fact.get("path") in paths:
                scores[i] += 0.3
    hits = [facts[i] for i in sorted(eligible, key=scores.__getitem__, reverse=True)][
        :5
    ]
    return {
        "retriever": model,
        "classification": "Supported by repository evidence"
        if hits
        else "Insufficient evidence",
        "answer": "\n".join(h["text"] for h in hits) or "Insufficient evidence",
        "evidence": hits,
    }
