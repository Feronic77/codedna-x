"""Live retrieval check on the controlled invoice history."""

import os

import pytest
from fastapi.testclient import TestClient

from codedna.app import app
from codedna.demo import create


@pytest.mark.skipif(os.getenv("CODEDNA_OLLAMA") != "1", reason="Ollama disabled")
def test_live_semantic_search(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path))
    route = "/api/repositories/" + create()["id"]
    client = TestClient(app)
    history = client.get(route + "/history").json()
    query = "Which revision fixed the amount charged for one product?"
    expected = history[2]["commit"]
    for hybrid in (False, True):
        answer = client.post(route + "/ask", json={"query": query, "hybrid": hybrid})
        answer.raise_for_status()
        result = answer.json()
        assert result["retriever"] == "Ollama embeddings"
        matching = [
            rank
            for rank, fact in enumerate(result["evidence"], 1)
            if fact["commit"] == expected and "pricing offset" in fact["text"]
        ]
        print(f"hybrid={hybrid}, expected_commit={expected}, rank={matching}")
        assert matching
    previous = history[-1]["commit"]
    early = client.post(route + "/ask", json={"query": query, "commit": previous})
    early.raise_for_status()
    assert early.json()["evidence"]
    assert all(fact["commit"] == previous for fact in early.json()["evidence"])
