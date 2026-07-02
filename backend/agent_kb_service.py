"""
Agent Studio — Per-Agent Knowledge Base (Vector Store Abstraction)
==================================================================

Each custom agent can own a private knowledge base built from uploaded documents
(PDF / DOCX / TXT / MD / PPTX / RTF). Documents are parsed → chunked → embedded
→ stored in a vector store, and retrieved as grounding context at execution time.

The vector store is abstracted behind :class:`BaseAgentVectorStore` so the
backend is pluggable via the ``AGENT_VECTOR_STORE`` env var:

  faiss         — local FAISS index per agent (default, zero extra infra)
  chroma        — ChromaDB persistent collection per agent (pip install chromadb)
  azure_search  — Azure AI Search index (pip install azure-search-documents)

All backends share one embedding model (``llm_provider.get_embedding_model()``),
so switching stores does not change embedding semantics. Parsing reuses the
existing ``document_parser`` and chunking pipeline — no duplication.
"""
from __future__ import annotations

import logging
import os
import shutil
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

AGENT_KB_ROOT = os.getenv("AGENT_KB_DIR", "agent_kb")


# ── Abstract interface ──────────────────────────────────────────────────────────

class BaseAgentVectorStore(ABC):
    """Contract every vector-store backend must implement (namespaced per agent)."""

    name: str = "base"

    @abstractmethod
    def add_chunks(self, agent_id: str, chunks: List[Dict[str, Any]]) -> int:
        """Embed + persist chunks for an agent. Returns the number stored."""

    @abstractmethod
    def search(self, agent_id: str, query: str, k: int = 5) -> List[Dict[str, Any]]:
        """Return the top-k chunks ({content, metadata, score}) for the query."""

    @abstractmethod
    def delete_agent(self, agent_id: str) -> None:
        """Remove all stored vectors for an agent."""

    def health(self) -> Dict[str, Any]:
        return {"store": self.name, "ok": True}


# ── FAISS backend (default) ─────────────────────────────────────────────────────

class FaissAgentVectorStore(BaseAgentVectorStore):
    """One on-disk FAISS index per agent under ``{AGENT_KB_ROOT}/{agent_id}``."""

    name = "faiss"

    def __init__(self) -> None:
        self._cache: Dict[str, Any] = {}  # agent_id → FAISS in-memory handle
        self._embeddings = None

    @property
    def embeddings(self):
        if self._embeddings is None:
            from llm_provider import get_embedding_model
            self._embeddings = get_embedding_model()
        return self._embeddings

    def _dir(self, agent_id: str) -> str:
        return os.path.join(AGENT_KB_ROOT, agent_id)

    def _load(self, agent_id: str):
        if agent_id in self._cache:
            return self._cache[agent_id]
        path = self._dir(agent_id)
        if os.path.exists(os.path.join(path, "index.faiss")):
            from langchain_community.vectorstores import FAISS
            vs = FAISS.load_local(path, self.embeddings, allow_dangerous_deserialization=True)
            self._cache[agent_id] = vs
            return vs
        return None

    def add_chunks(self, agent_id: str, chunks: List[Dict[str, Any]]) -> int:
        if not chunks:
            return 0
        from langchain_community.vectorstores import FAISS
        from langchain_core.documents import Document

        docs = [
            Document(
                page_content=c.get("content", ""),
                metadata={
                    "file_path": c.get("file_path", ""),
                    "file_name": c.get("file_name", ""),
                    "chunk_index": c.get("chunk_index", 0),
                    "agent_document_id": c.get("agent_document_id", ""),
                },
            )
            for c in chunks
            if (c.get("content") or "").strip()
        ]
        if not docs:
            return 0

        existing = self._load(agent_id)
        if existing is not None:
            existing.add_documents(docs)
            vs = existing
        else:
            vs = FAISS.from_documents(docs, self.embeddings)

        path = self._dir(agent_id)
        os.makedirs(path, exist_ok=True)
        vs.save_local(path)
        self._cache[agent_id] = vs
        logger.info(f"[agent-kb/faiss] stored {len(docs)} chunks for agent {agent_id}")
        return len(docs)

    def search(self, agent_id: str, query: str, k: int = 5) -> List[Dict[str, Any]]:
        vs = self._load(agent_id)
        if vs is None:
            return []
        try:
            raw = vs.similarity_search_with_score(query, k=max(1, k))
        except Exception as e:
            logger.warning(f"[agent-kb/faiss] search failed for {agent_id}: {e}")
            return []
        max_dist = max((float(s) for _, s in raw), default=1.0) or 1.0
        return [
            {
                "content": doc.page_content,
                "metadata": doc.metadata,
                "score": round(1.0 - (float(score) / max_dist), 3),
            }
            for doc, score in raw
        ]

    def delete_agent(self, agent_id: str) -> None:
        self._cache.pop(agent_id, None)
        path = self._dir(agent_id)
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)


# ── ChromaDB backend ────────────────────────────────────────────────────────────

class ChromaAgentVectorStore(BaseAgentVectorStore):
    """ChromaDB persistent client; one collection per agent."""

    name = "chroma"

    def __init__(self) -> None:
        self._client = None
        self._embeddings = None

    @property
    def embeddings(self):
        if self._embeddings is None:
            from llm_provider import get_embedding_model
            self._embeddings = get_embedding_model()
        return self._embeddings

    @property
    def client(self):
        if self._client is None:
            import chromadb  # lazy — optional dependency
            self._client = chromadb.PersistentClient(
                path=os.getenv("CHROMA_DIR", os.path.join(AGENT_KB_ROOT, "_chroma"))
            )
        return self._client

    def _collection(self, agent_id: str):
        return self.client.get_or_create_collection(name=f"agent_{agent_id.replace('-', '')}")

    def add_chunks(self, agent_id: str, chunks: List[Dict[str, Any]]) -> int:
        docs = [c for c in chunks if (c.get("content") or "").strip()]
        if not docs:
            return 0
        col = self._collection(agent_id)
        texts = [c["content"] for c in docs]
        embeds = self.embeddings.embed_documents(texts)
        col.add(
            ids=[f"{c.get('agent_document_id','d')}_{c.get('chunk_index', i)}" for i, c in enumerate(docs)],
            documents=texts,
            embeddings=embeds,
            metadatas=[{"file_path": c.get("file_path", ""), "file_name": c.get("file_name", "")} for c in docs],
        )
        logger.info(f"[agent-kb/chroma] stored {len(docs)} chunks for agent {agent_id}")
        return len(docs)

    def search(self, agent_id: str, query: str, k: int = 5) -> List[Dict[str, Any]]:
        try:
            col = self._collection(agent_id)
            q_embed = self.embeddings.embed_query(query)
            res = col.query(query_embeddings=[q_embed], n_results=max(1, k))
        except Exception as e:
            logger.warning(f"[agent-kb/chroma] search failed for {agent_id}: {e}")
            return []
        out: List[Dict[str, Any]] = []
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        for i, content in enumerate(docs):
            dist = float(dists[i]) if i < len(dists) else 0.0
            out.append({
                "content": content,
                "metadata": metas[i] if i < len(metas) else {},
                "score": round(1.0 / (1.0 + dist), 3),
            })
        return out

    def delete_agent(self, agent_id: str) -> None:
        try:
            self.client.delete_collection(name=f"agent_{agent_id.replace('-', '')}")
        except Exception:
            pass


# ── Azure AI Search backend ─────────────────────────────────────────────────────

class AzureAISearchAgentVectorStore(BaseAgentVectorStore):
    """
    Azure AI Search backend. Agents are namespaced via an ``agent_id`` field and
    filtered at query time, sharing a single vector index (set AZURE_SEARCH_INDEX).
    Requires azure-search-documents and the AZURE_SEARCH_* env vars.
    """

    name = "azure_search"

    def __init__(self) -> None:
        self._embeddings = None
        self._client = None
        self._index = os.getenv("AZURE_SEARCH_INDEX", "agent-kb")

    @property
    def embeddings(self):
        if self._embeddings is None:
            from llm_provider import get_embedding_model
            self._embeddings = get_embedding_model()
        return self._embeddings

    @property
    def client(self):
        if self._client is None:
            from azure.core.credentials import AzureKeyCredential  # lazy
            from azure.search.documents import SearchClient
            self._client = SearchClient(
                endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
                index_name=self._index,
                credential=AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"]),
            )
        return self._client

    def add_chunks(self, agent_id: str, chunks: List[Dict[str, Any]]) -> int:
        docs = [c for c in chunks if (c.get("content") or "").strip()]
        if not docs:
            return 0
        embeds = self.embeddings.embed_documents([c["content"] for c in docs])
        payload = [
            {
                "id": f"{agent_id}_{c.get('agent_document_id','d')}_{c.get('chunk_index', i)}".replace("-", ""),
                "agent_id": agent_id,
                "content": c["content"],
                "file_path": c.get("file_path", ""),
                "content_vector": embeds[i],
            }
            for i, c in enumerate(docs)
        ]
        self.client.upload_documents(documents=payload)
        logger.info(f"[agent-kb/azure_search] stored {len(payload)} chunks for agent {agent_id}")
        return len(payload)

    def search(self, agent_id: str, query: str, k: int = 5) -> List[Dict[str, Any]]:
        try:
            from azure.search.documents.models import VectorizedQuery
            q_embed = self.embeddings.embed_query(query)
            vq = VectorizedQuery(vector=q_embed, k_nearest_neighbors=max(1, k), fields="content_vector")
            res = self.client.search(
                search_text=None,
                vector_queries=[vq],
                filter=f"agent_id eq '{agent_id}'",
                top=max(1, k),
            )
        except Exception as e:
            logger.warning(f"[agent-kb/azure_search] search failed for {agent_id}: {e}")
            return []
        return [
            {
                "content": r.get("content", ""),
                "metadata": {"file_path": r.get("file_path", "")},
                "score": round(float(r.get("@search.score", 0.0)), 3),
            }
            for r in res
        ]

    def delete_agent(self, agent_id: str) -> None:
        try:
            res = self.client.search(search_text="*", filter=f"agent_id eq '{agent_id}'", select=["id"], top=1000)
            ids = [{"id": r["id"]} for r in res]
            if ids:
                self.client.delete_documents(documents=ids)
        except Exception:
            pass


# ── Factory ─────────────────────────────────────────────────────────────────────

def _build_store() -> BaseAgentVectorStore:
    backend = os.getenv("AGENT_VECTOR_STORE", "faiss").lower().strip()
    try:
        if backend == "chroma":
            return ChromaAgentVectorStore()
        if backend in ("azure_search", "azure"):
            return AzureAISearchAgentVectorStore()
    except Exception as e:
        logger.warning(f"Agent vector store '{backend}' unavailable ({e}); falling back to FAISS")
    return FaissAgentVectorStore()


# ── High-level service used by the router / execution engine ───────────────────

class AgentKnowledgeBase:
    """Parse → chunk → embed → retrieve, on top of the configured vector store."""

    def __init__(self, store: Optional[BaseAgentVectorStore] = None) -> None:
        self.store = store or _build_store()

    @property
    def backend(self) -> str:
        return self.store.name

    def ingest_document(
        self,
        agent_id: str,
        content_bytes: bytes,
        filename: str,
        agent_document_id: str = "",
    ) -> int:
        """Parse a document's bytes into chunks and store its embeddings.
        Returns the number of chunks indexed. Raises on hard parse/embed failure."""
        from document_parser import parse_document_bytes

        chunks = parse_document_bytes(content_bytes, filename)
        for c in chunks:
            c["agent_document_id"] = agent_document_id
        return self.store.add_chunks(agent_id, chunks)

    def retrieve(self, agent_id: str, query: str, k: int = 5) -> List[Dict[str, Any]]:
        """Retrieve grounding context from the agent's own knowledge base."""
        if not query or not agent_id:
            return []
        return self.store.search(agent_id, query, k=k)

    def delete_agent(self, agent_id: str) -> None:
        self.store.delete_agent(agent_id)
