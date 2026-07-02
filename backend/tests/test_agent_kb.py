"""Unit tests for the per-agent knowledge base + vector-store abstraction.

Uses a fake in-memory vector store so no embedding API is required. Document
parsing uses the real document_parser on plain-text bytes (offline-safe).
"""
from typing import Any, Dict, List

from agent_kb_service import AgentKnowledgeBase, BaseAgentVectorStore, _build_store, FaissAgentVectorStore


class FakeStore(BaseAgentVectorStore):
    name = "fake"

    def __init__(self):
        self.data: Dict[str, List[Dict[str, Any]]] = {}

    def add_chunks(self, agent_id, chunks):
        self.data.setdefault(agent_id, []).extend(chunks)
        return len(chunks)

    def search(self, agent_id, query, k=5):
        hits = self.data.get(agent_id, [])
        return [{"content": c.get("content", ""), "metadata": {}, "score": 1.0} for c in hits[:k]]

    def delete_agent(self, agent_id):
        self.data.pop(agent_id, None)


def test_factory_defaults_to_faiss(monkeypatch):
    monkeypatch.delenv("AGENT_VECTOR_STORE", raising=False)
    store = _build_store()
    assert isinstance(store, FaissAgentVectorStore)


def test_factory_falls_back_on_bad_backend(monkeypatch):
    monkeypatch.setenv("AGENT_VECTOR_STORE", "definitely-not-a-store")
    store = _build_store()
    assert store.name == "faiss"


def test_ingest_parses_and_stores_chunks():
    fake = FakeStore()
    kb = AgentKnowledgeBase(store=fake)
    # Varied content (identical repeated lines are intentionally stripped as boilerplate)
    paras = [f"Section {i}: Project Phoenix milestone {i} covers the {i}th deliverable "
             f"and its acceptance criteria in detail for the engineering team." for i in range(20)]
    text = "\n\n".join(paras).encode("utf-8")
    n = kb.ingest_document("agent-1", text, "notes.txt", agent_document_id="doc-1")
    assert n >= 1
    assert fake.data["agent-1"][0]["agent_document_id"] == "doc-1"


def test_retrieve_returns_hits():
    fake = FakeStore()
    kb = AgentKnowledgeBase(store=fake)
    kb.ingest_document("agent-2", b"alpha beta gamma " * 30, "f.txt", "d2")
    hits = kb.retrieve("agent-2", "alpha", k=3)
    assert len(hits) >= 1
    assert "content" in hits[0]


def test_retrieve_empty_query_is_safe():
    kb = AgentKnowledgeBase(store=FakeStore())
    assert kb.retrieve("agent-x", "", k=3) == []


def test_delete_agent_clears_store():
    fake = FakeStore()
    kb = AgentKnowledgeBase(store=fake)
    kb.ingest_document("agent-3", b"data " * 50, "f.txt", "d3")
    kb.delete_agent("agent-3")
    assert "agent-3" not in fake.data
