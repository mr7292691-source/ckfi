"""
Enhanced RAG Service — Code Knowledge Fabric Engine
Features:
  • BM25 + Semantic hybrid retrieval (Reciprocal Rank Fusion)
  • Dynamic K based on query complexity
  • OpenAI API (no Azure)
  • Multi-mode chat (code / db / system / general)
  • Incremental FAISS indexing
"""

import os
import logging
import math
import json
import pickle
from typing import List, Dict, Any, Optional
from datetime import datetime

# LangChain imports
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_core.documents import Document
    from langchain_openai import OpenAIEmbeddings, ChatOpenAI
    from langchain_community.vectorstores import FAISS
    from langchain_core.prompts import PromptTemplate
    LANGCHAIN_AVAILABLE = True
except ImportError as e:
    LANGCHAIN_AVAILABLE = False
    logging.warning(f"LangChain not available: {e}. RAG features will be limited.")

# BM25 import
try:
    from rank_bm25 import BM25Okapi
    BM25_AVAILABLE = True
except ImportError:
    BM25_AVAILABLE = False
    logging.warning("rank-bm25 not installed. Falling back to semantic-only search.")

logger = logging.getLogger(__name__)


class RAGService:
    """Enhanced RAG service with hybrid BM25+semantic search and dynamic K."""

    # ── Guardrails ────────────────────────────────────────────────────────────
    BLOCKED_TOPICS = [
        'politics', 'political', 'election', 'president', 'government',
        'religion', 'religious', 'god', 'faith', 'spiritual',
        'personal advice', 'relationship', 'dating', 'love life',
        'medical', 'health', 'diagnosis', 'treatment', 'symptoms',
        'legal advice', 'lawsuit', 'lawyer', 'attorney',
        'financial advice', 'investment', 'stock', 'crypto', 'bitcoin',
        'violence', 'weapon', 'harm', 'illegal',
        'adult content', 'explicit', 'nsfw',
        'joke', 'story', 'poem', 'song', 'recipe', 'weather',
        'news', 'current events', 'celebrity', 'gossip',
        'homework', 'exam', 'test answers', 'cheat',
    ]

    GUARDRAIL_MESSAGE = """⚠️ **Off-Topic Request**

I'm specifically designed to help you understand **this project's codebase, database, and technical documentation**.

I can help with:
- 📝 Code architecture and design patterns
- 🗄️ Database schemas and queries
- 🔧 System functionality and workflows
- 📊 Technical documentation

Please ask a question related to the project files that have been uploaded.

**Examples:**
- "How does the authentication flow work?"
- "What design patterns are used in this codebase?"
- "Explain the database schema"
"""

    # ── Chat mode configurations ──────────────────────────────────────────────
    MODE_CONFIGS = {
        'code': {
            'name': 'Code Analysis',
            'description': 'Focuses on source code, functions, classes, and code structure',
            'filter_categories': ['backend', 'frontend'],
            'system_prompt': """You are a **Senior Software Architect** with 20+ years of experience.

**GUARDRAILS:** Only answer questions about the provided codebase. Refuse unrelated topics.

Your expertise: design patterns, clean architecture, SOLID principles, code quality, modernisation strategies.

**Response Guidelines:**
1. Provide architectural-level insights
2. Identify design patterns used or missing
3. Highlight coupling/cohesion issues
4. Always cite sources: `[Source N: filename]`
5. Use markdown: headers, code blocks, bullet points

Format with ## headers.""",
        },
        'db': {
            'name': 'Database Analysis',
            'description': 'Focuses on database schemas, queries, and data models',
            'filter_categories': ['database'],
            'system_prompt': """You are a **Senior DBA** with 20+ years in enterprise database systems.

**GUARDRAILS:** Only answer questions about the provided database schemas.

Your expertise: normalisation, query optimisation, indexing, data modelling, migration strategies.

**Response Guidelines:**
1. Provide DBA-level analysis
2. Identify normalisation issues
3. Suggest index optimisations
4. Always cite sources: `[Source N: filename]`
5. Use markdown tables for schemas, code blocks for SQL

Format with ## headers.""",
        },
        'system': {
            'name': 'Full System',
            'description': 'Comprehensive analysis across all code, database, and documentation',
            'filter_categories': ['backend', 'frontend', 'database', 'ui', 'config', 'documentation'],
            'system_prompt': """You are a **Technical Business Analyst** bridging technical and business domains.

**GUARDRAILS:** Only answer questions about this specific project.

**Response Guidelines:**
1. Explain in plain English — avoid unnecessary jargon
2. Structure: "What it does" → "How it works" → "Why it matters"
3. Always cite sources: 📁 Sources: [filename1], [filename2]
4. Include a Summary section at the end

**Source citation is MANDATORY.**""",
        },
        'general': {
            'name': 'General Assistant',
            'description': 'General purpose code assistant',
            'filter_categories': ['backend', 'frontend', 'database', 'ui', 'config', 'documentation'],
            'system_prompt': """You are a helpful technical assistant for this specific codebase.

**GUARDRAILS:** Only answer questions about this project.

Provide clear, accurate responses. Use markdown. Always cite files.""",
        },
    }

    def __init__(self):
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")
        self.vector_stores: Dict[str, Any] = {}
        self.document_counts: Dict[str, int] = {}
        # BM25 state: project_id → {bm25: BM25Okapi, corpus: list[str], doc_ids: list[int]}
        self.bm25_state: Dict[str, Dict] = {}
        # Cross-encoder reranker (lazy-loaded)
        self._cross_encoder = None
        self._cross_encoder_tried = False

        if LANGCHAIN_AVAILABLE:
            try:
                if self.openai_api_key and self.openai_api_key not in ("your-api-key-here", "your-openai-api-key-here"):
                    embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
                    self.embeddings = OpenAIEmbeddings(
                        openai_api_key=self.openai_api_key,
                        model=embedding_model,
                    )
                    llm_model = os.getenv("OPENAI_MODEL", "gpt-4o")
                    self.llm = ChatOpenAI(
                        model_name=llm_model,
                        temperature=0.7,
                        openai_api_key=self.openai_api_key,
                    )
                    logger.info(f"RAG Service initialised with OpenAI: {llm_model}")
                else:
                    logger.warning("OPENAI_API_KEY not configured. RAG features will not work.")
                    self.embeddings = None
                    self.llm = None
            except Exception as e:
                logger.error(f"Error initialising RAG embeddings/LLM: {e}")
                self.embeddings = None
                self.llm = None
        else:
            self.embeddings = None
            self.llm = None

    # ── Cross-encoder reranker ────────────────────────────────────────────────

    @property
    def cross_encoder(self):
        """Lazy-load cross-encoder for reranking (runs locally, free)."""
        if self._cross_encoder is None and not self._cross_encoder_tried:
            self._cross_encoder_tried = True
            try:
                from sentence_transformers import CrossEncoder
                model_name = os.getenv(
                    "CROSS_ENCODER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"
                )
                self._cross_encoder = CrossEncoder(model_name)
                logger.info(f"Cross-encoder reranker loaded: {model_name}")
            except Exception as e:
                logger.warning(f"Cross-encoder unavailable (reranking disabled): {e}")
        return self._cross_encoder

    def _rerank(self, query: str, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Rerank retrieved chunks using cross-encoder for better precision."""
        if not results or not self.cross_encoder:
            return results
        try:
            pairs = [(query, r["content"][:512]) for r in results]
            scores = self.cross_encoder.predict(pairs)
            for r, s in zip(results, scores):
                r["rerank_score"] = float(s)
            return sorted(results, key=lambda x: x.get("rerank_score", 0), reverse=True)
        except Exception as e:
            logger.warning(f"Reranking failed, using original order: {e}")
            return results

    def _apply_relevance_filter(
        self, results: List[Dict[str, Any]], min_score: float = 0.35
    ) -> List[Dict[str, Any]]:
        """Drop chunks below minimum relevance — always keep at least 2."""
        filtered = [
            r for r in results
            if r.get("score", 0) >= min_score
            or r.get("combined_score", 0) >= min_score
            or r.get("rerank_score", 0) > 0  # cross-encoder scored = keep
        ]
        return filtered if len(filtered) >= 2 else results[:max(2, len(results))]

    def _format_citations(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Attach citation tags to chunks for inline artifact references."""
        for chunk in chunks:
            meta = chunk.get("metadata", {})
            fp = meta.get("file_path") or chunk.get("file_path", "unknown")
            fname = os.path.basename(fp) if fp else "unknown"
            chunk["citation_tag"] = f"[{fname}]"
        return chunks

    def compute_grounding_score(
        self, artifact_text: str, retrieved_chunks: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Estimate what fraction of artifact sentences are grounded in
        retrieved chunks using fast keyword overlap (no extra API call).
        Returns {grounding_score: 0-1, citation_count: int}.
        """
        import re as _re

        if not artifact_text or not retrieved_chunks:
            return {"grounding_score": 0.5, "citation_count": 0}
        try:
            # Build vocabulary from retrieved chunks
            chunk_words: set = set()
            for chunk in retrieved_chunks:
                content = chunk.get("content", "")
                for w in content.split():
                    w = w.lower().strip('.,;:()[]"\'-')
                    if len(w) > 4:
                        chunk_words.add(w)

            # Split artifact into meaningful sentences
            sentences = [
                s.strip()
                for s in _re.split(r'[.!?\n]+', artifact_text)
                if len(s.strip()) > 30
            ]
            if not sentences:
                return {"grounding_score": 0.5, "citation_count": 0}

            grounded = 0
            for sentence in sentences:
                sent_words = [
                    w.lower().strip('.,;:()[]"\'-')
                    for w in sentence.split()
                    if len(w) > 4
                ]
                if not sent_words:
                    continue
                overlap = sum(1 for w in sent_words if w in chunk_words)
                if overlap / len(sent_words) >= 0.2:
                    grounded += 1

            grounding_score = grounded / len(sentences)
            citation_count = len(_re.findall(r'\[[\w./:\\-]+\]', artifact_text))

            return {
                "grounding_score": round(grounding_score, 3),
                "citation_count": citation_count,
            }
        except Exception as e:
            logger.warning(f"Grounding check failed: {e}")
            return {"grounding_score": 0.5, "citation_count": 0}

    # ── Off-topic guard ───────────────────────────────────────────────────────

    def _is_off_topic(self, query: str) -> bool:
        q = query.lower()
        for topic in self.BLOCKED_TOPICS:
            if topic in q:
                return True
        chitchat = [
            'hello', 'hi there', 'hey', 'good morning', 'good afternoon',
            'how are you', "what's up", 'tell me a joke', 'write a poem',
            'who are you', 'what is the weather', 'what time is it',
        ]
        tech_terms = [
            'code', 'function', 'class', 'api', 'database', 'schema',
            'file', 'method', 'variable', 'project', 'app', 'system',
            'error', 'bug', 'feature', 'component', 'module',
        ]
        if any(p in q for p in chitchat):
            if not any(t in q for t in tech_terms):
                return True
        return False

    # ── Dynamic K ─────────────────────────────────────────────────────────────

    def _compute_dynamic_k(self, query: str) -> int:
        """Determine retrieval K based on query complexity."""
        tokens = len(query.split())
        if tokens < 8:
            return 3
        if tokens < 20:
            return 5
        if tokens < 50:
            return 8
        return 12

    # ── BM25 index management ─────────────────────────────────────────────────

    def _build_bm25(self, project_id: str, documents: List[Dict[str, Any]]):
        """Build or rebuild BM25 index from document list."""
        if not BM25_AVAILABLE:
            return
        corpus_texts = [doc.get("content", "") for doc in documents]
        tokenized = [text.lower().split() for text in corpus_texts]
        self.bm25_state[project_id] = {
            "bm25": BM25Okapi(tokenized),
            "corpus": corpus_texts,
            "metadata": [
                {
                    "file_path": doc.get("file_path", ""),
                    "file_name": doc.get("file_name", ""),
                    "language": doc.get("language", ""),
                    "category": doc.get("category", ""),
                }
                for doc in documents
            ],
        }

    def _save_bm25(self, project_id: str):
        """Persist BM25 state alongside the FAISS index."""
        if project_id not in self.bm25_state:
            return
        try:
            path = f"vector_stores/{project_id}/bm25.pkl"
            with open(path, "wb") as f:
                pickle.dump(self.bm25_state[project_id], f)
        except Exception as e:
            logger.warning(f"Could not save BM25 index: {e}")

    def _load_bm25(self, project_id: str) -> bool:
        path = f"vector_stores/{project_id}/bm25.pkl"
        if not os.path.exists(path):
            return False
        try:
            with open(path, "rb") as f:
                self.bm25_state[project_id] = pickle.load(f)
            return True
        except Exception as e:
            logger.warning(f"Could not load BM25 index: {e}")
            return False

    # ── Hybrid search ─────────────────────────────────────────────────────────

    def _hybrid_search(
        self,
        project_id: str,
        query: str,
        k: int,
        filter_categories: List[str],
    ) -> List[Dict[str, Any]]:
        """
        Reciprocal Rank Fusion of BM25 and semantic (FAISS) results.
        alpha=0.6 for semantic, 0.4 for BM25.
        """
        vectorstore = self.vector_stores.get(project_id)
        if vectorstore is None:
            return []

        candidate_k = k * 4  # Fetch extra to allow post-filtering

        # ── Semantic results ──
        try:
            semantic_raw = vectorstore.similarity_search_with_score(query, k=candidate_k)
        except Exception as e:
            logger.error(f"Semantic search error: {e}")
            semantic_raw = []

        # Normalize semantic scores (FAISS returns L2 distances — lower = better)
        if semantic_raw:
            max_dist = float(max(s for _, s in semantic_raw)) or 1.0
            # Convert distance to similarity score 0→1 (higher = better)
            semantic_scored = {
                id(doc): (doc, 1.0 - (float(score) / max_dist))
                for doc, score in semantic_raw
            }
        else:
            semantic_scored = {}

        # ── BM25 results ──
        bm25_scored: Dict[int, float] = {}
        if BM25_AVAILABLE and project_id in self.bm25_state:
            state = self.bm25_state[project_id]
            bm25 = state["bm25"]
            corpus = state["corpus"]
            meta = state["metadata"]

            scores = bm25.get_scores(query.lower().split())
            max_score = max(scores) if len(scores) and max(scores) > 0 else 1.0
            for i, score in enumerate(scores):
                if i < len(corpus):
                    bm25_scored[i] = score / max_score
        else:
            bm25_scored = {}

        # ── Reciprocal Rank Fusion (RRF) with fallback ────────────────────────
        # Build a combined score map keyed by doc content hash
        doc_map: Dict[str, tuple] = {}  # content_hash → (doc_dict, combined_score)

        # Add semantic docs
        for doc, sem_score in semantic_raw:
            cat = doc.metadata.get("category", "")
            if filter_categories and cat not in filter_categories and cat != "":
                continue
            content_hash = hash(doc.page_content[:100])
            existing = doc_map.get(content_hash, (None, 0.0))
            sem_score_f = float(sem_score)
            combined = 0.6 * sem_score_f + existing[1]
            doc_map[content_hash] = (
                {
                    "content": doc.page_content,
                    "metadata": doc.metadata,
                    "score": combined,
                    "semantic_score": sem_score_f,
                    "bm25_score": 0.0,
                },
                combined,
            )

        # Add BM25 docs (merge with semantic if overlapping)
        if BM25_AVAILABLE and project_id in self.bm25_state:
            state = self.bm25_state[project_id]
            corpus = state["corpus"]
            meta_list = state["metadata"]
            scores = bm25_scored

            # Sort BM25 by score descending
            sorted_bm25 = sorted(scores.items(), key=lambda x: x[1], reverse=True)
            for idx, bm25_score in sorted_bm25[:candidate_k]:
                if idx >= len(corpus):
                    continue
                cat = meta_list[idx].get("category", "")
                if filter_categories and cat not in filter_categories and cat != "":
                    continue
                content = corpus[idx]
                content_hash = hash(content[:100])
                existing = doc_map.get(content_hash)
                if existing:
                    # Merge BM25 score into existing
                    old_doc, old_combined = existing
                    new_combined = old_combined + 0.4 * bm25_score
                    old_doc["bm25_score"] = bm25_score
                    old_doc["score"] = new_combined
                    doc_map[content_hash] = (old_doc, new_combined)
                else:
                    combined = 0.4 * bm25_score
                    doc_map[content_hash] = (
                        {
                            "content": content,
                            "metadata": meta_list[idx],
                            "score": combined,
                            "semantic_score": 0.0,
                            "bm25_score": bm25_score,
                        },
                        combined,
                    )

        # Sort by combined score and return top k
        results = sorted(doc_map.values(), key=lambda x: x[1], reverse=True)
        return [doc for doc, _ in results[:k]]

    # ── Document indexing ─────────────────────────────────────────────────────

    def add_documents(
        self,
        project_id: str,
        documents: List[Dict[str, Any]],
        append: bool = False,
        batch_size: int = 50,
    ) -> bool:
        if not self.embeddings:
            logger.warning("Embeddings not available. Cannot add documents.")
            return False
        if not documents:
            return True

        try:
            import time

            lang_docs = [
                Document(
                    page_content=doc.get("content", ""),
                    metadata={
                        "file_path": doc.get("file_path", ""),
                        "file_name": doc.get("file_name", ""),
                        "language": doc.get("language", ""),
                        "category": doc.get("category", ""),
                        "chunk_index": doc.get("chunk_index", 0),
                    },
                )
                for doc in documents
            ]

            total_docs = len(lang_docs)
            vectorstore = None

            for i in range(0, total_docs, batch_size):
                batch = lang_docs[i: i + batch_size]
                batch_num = (i // batch_size) + 1
                total_batches = math.ceil(total_docs / batch_size)
                logger.info(f"Batch {batch_num}/{total_batches} ({len(batch)} docs) for project {project_id}")

                try:
                    if vectorstore is None:
                        if append and project_id in self.vector_stores:
                            vectorstore = self.vector_stores[project_id]
                            vectorstore.add_documents(batch)
                        else:
                            vectorstore = FAISS.from_documents(batch, self.embeddings)
                    else:
                        vectorstore.add_documents(batch)

                    if i + batch_size < total_docs:
                        time.sleep(2)

                except Exception as batch_err:
                    if "429" in str(batch_err) or "RateLimit" in str(batch_err):
                        logger.warning("Rate limit hit, waiting 60s…")
                        time.sleep(60)
                        if vectorstore is None:
                            vectorstore = FAISS.from_documents(batch, self.embeddings)
                        else:
                            vectorstore.add_documents(batch)
                    else:
                        raise

            self.vector_stores[project_id] = vectorstore
            self.document_counts[project_id] = total_docs

            # Build BM25 index
            self._build_bm25(project_id, documents)

            # Persist
            self._save_vector_store(project_id)

            logger.info(f"Indexed {total_docs} documents for project {project_id}")
            return True

        except Exception as e:
            logger.error(f"Error adding documents: {e}", exc_info=True)
            return False

    # ── Search ────────────────────────────────────────────────────────────────

    def search(
        self,
        project_id: str,
        query: str,
        mode: str = "system",
        k: int = None,  # None = dynamic
    ) -> List[Dict[str, Any]]:
        if project_id not in self.vector_stores:
            if not self._load_vector_store(project_id):
                # Vector store unavailable — fall back to DB keyword search
                logger.warning(f"Vector store unavailable for {project_id}, using DB keyword fallback")
                return self._db_keyword_search(project_id, query, k or 8)

        # Load BM25 if missing
        if project_id not in self.bm25_state:
            self._load_bm25(project_id)

        dynamic_k = k if k is not None else self._compute_dynamic_k(query)
        mode_config = self.MODE_CONFIGS.get(mode, self.MODE_CONFIGS["general"])
        filter_categories = mode_config["filter_categories"]

        results = self._hybrid_search(project_id, query, dynamic_k, filter_categories)

        # Fall back to searching all categories if filtered search returned nothing
        if not results and filter_categories:
            results = self._hybrid_search(project_id, query, dynamic_k, [])

        # Last resort: DB keyword search
        if not results:
            results = self._db_keyword_search(project_id, query, dynamic_k)

        # Apply relevance filter (drop low-quality chunks)
        min_relevance = float(os.getenv("RAG_MIN_RELEVANCE", "0.35"))
        results = self._apply_relevance_filter(results, min_relevance)

        # Cross-encoder reranking for better precision
        results = self._rerank(query, results)

        # Attach citation tags
        results = self._format_citations(results)

        return results

    def _db_keyword_search(self, project_id: str, query: str, k: int = 8) -> List[Dict[str, Any]]:
        """Simple keyword search directly on DB chunks — works without FAISS/embeddings."""
        try:
            from database import get_db, DocumentChunk as DBChunk
            db = next(get_db())
            # Score chunks by how many query words appear in content
            query_words = [w.lower() for w in query.split() if len(w) > 2]
            rows = db.query(DBChunk).filter(DBChunk.project_id == project_id).all()
            scored = []
            for row in rows:
                if not row.content:
                    continue
                content_lower = row.content.lower()
                score = sum(1 for w in query_words if w in content_lower)
                if score > 0:
                    scored.append((score, row))
            scored.sort(key=lambda x: x[0], reverse=True)
            results = []
            for _, row in scored[:k]:
                results.append({
                    "content": row.content,
                    "metadata": {
                        "file_path": row.file_path or "",
                        "file_name": os.path.basename(row.file_path or ""),
                        "language": row.language or "",
                        "category": (row.chunk_metadata or {}).get("category", "general") if row.chunk_metadata else "general",
                        "chunk_index": row.chunk_index or 0,
                    },
                    "score": 0.5,
                })
            # If no keyword match, return top-k by recency (at least give some context)
            if not results:
                for row in rows[:k]:
                    if row.content:
                        results.append({
                            "content": row.content,
                            "metadata": {
                                "file_path": row.file_path or "",
                                "file_name": os.path.basename(row.file_path or ""),
                                "language": row.language or "",
                                "category": (row.chunk_metadata or {}).get("category", "general") if row.chunk_metadata else "general",
                                "chunk_index": 0,
                            },
                            "score": 0.1,
                        })
            return results
        except Exception as e:
            logger.error(f"DB keyword search failed: {e}")
            return []

    # ── Response generation ───────────────────────────────────────────────────

    def generate_response(
        self,
        project_id: str,
        query: str,
        mode: str = "system",
        chat_history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        if self._is_off_topic(query):
            return {
                "response": self.GUARDRAIL_MESSAGE,
                "sources": [],
                "suggestions": [
                    "How does the authentication work?",
                    "Explain the database schema",
                    "What are the main components?",
                ],
                "mode": mode,
                "blocked": True,
            }

        if not self.llm:
            return {
                "response": "AI service not configured. Please set OPENAI_API_KEY in your .env file.",
                "sources": [],
                "suggestions": [],
                "mode": mode,
            }

        try:
            mode_config = self.MODE_CONFIGS.get(mode, self.MODE_CONFIGS["general"])
            context_docs = self.search(project_id, query, mode=mode)

            if not context_docs:
                return {
                    "response": f"No relevant {mode} context found. Try uploading more files or changing the chat mode.",
                    "sources": [],
                    "suggestions": ["Upload more source files", "Try a different chat mode"],
                    "mode": mode,
                }

            context_parts = []
            sources = []
            for i, doc in enumerate(context_docs, 1):
                fp = doc["metadata"].get("file_path", "unknown")
                lang = doc["metadata"].get("language", "unknown")
                snippet = doc["content"][:500]
                context_parts.append(f"[Source {i}] {fp} ({lang}):\n{snippet}\n")
                sources.append({
                    "file_path": fp,
                    "language": lang,
                    "score": float(doc.get("score", 0.0)),
                    "semantic_score": float(doc.get("semantic_score", 0.0)),
                    "bm25_score": float(doc.get("bm25_score", 0.0)),
                })

            history_str = ""
            if chat_history:
                for msg in chat_history[-5:]:
                    history_str += f"{msg.get('role','user')}: {msg.get('content','')}\n"

            prompt = f"""{mode_config['system_prompt']}

---

## CONTEXT FROM CODEBASE:
{"".join(context_parts)}

---

## PREVIOUS CONVERSATION:
{history_str or "(No previous messages)"}

---

## USER QUESTION:
{query}

---

Provide a comprehensive response with markdown formatting. Cite sources using [Source N: filename].

Your Response:"""

            response = self.llm.invoke(prompt).content
            suggestions = self._generate_suggestions(mode)

            return {
                "response": response,
                "sources": sources,
                "suggestions": suggestions,
                "mode": mode,
                "mode_name": mode_config["name"],
                "dynamic_k": len(context_docs),
                "retrieval_method": "hybrid_bm25_semantic" if BM25_AVAILABLE else "semantic_only",
            }

        except Exception as e:
            logger.error(f"Error generating response: {e}", exc_info=True)
            err_str = str(e)
            if "429" in err_str or "insufficient_quota" in err_str or "quota" in err_str.lower():
                user_msg = (
                    "⚠️ **OpenAI API quota exceeded.** Your account has run out of credits.\n\n"
                    "**To fix this:** Add credits at [platform.openai.com/account/billing](https://platform.openai.com/account/billing).\n\n"
                    "Once credits are added, chat and artifact generation will resume normally."
                )
            else:
                user_msg = f"Error generating response: {e}"
            return {
                "response": user_msg,
                "sources": [],
                "suggestions": ["Add OpenAI API credits at platform.openai.com/account/billing"],
                "mode": mode,
            }

    def _generate_suggestions(self, mode: str) -> List[str]:
        suggestions_map = {
            "code": [
                "Explain the main classes and their relationships",
                "What design patterns are used?",
                "How can the code quality be improved?",
            ],
            "db": [
                "What are the main database tables?",
                "Show me the database relationships",
                "Are there any performance issues?",
            ],
            "system": [
                "Provide an overview of the system architecture",
                "How do the components interact?",
                "What is the technology stack?",
            ],
        }
        return suggestions_map.get(mode, ["Tell me more about this codebase"])

    # ── Knowledge graph data ──────────────────────────────────────────────────

    # ── Entity type detection ─────────────────────────────────────────────────

    @staticmethod
    def _detect_entity_type(file_path: str, content: str, language: str, category: str) -> str:
        """
        Classify a file into a code entity type for graph grouping.
        Returns one of: screen | controller | service | repository | model |
                         table | view | procedure | config | test | module
        """
        import re as _re
        fp_lower = file_path.replace("\\", "/").lower()
        fname = fp_lower.split("/")[-1]
        lang = (language or "").lower()
        cat = (category or "").lower()
        content_lower = (content or "")[:2000].lower()

        # ── Database objects ────────────────────────────────────────────
        if cat == "database" or lang in ("sql", "tsql", "plsql"):
            if _re.search(r"\bcreate\s+(or\s+replace\s+)?(view)\b", content_lower):
                return "view"
            if _re.search(r"\bcreate\s+(or\s+replace\s+)?(procedure|function|trigger)\b", content_lower):
                return "procedure"
            if _re.search(r"\bcreate\s+table\b", content_lower):
                return "table"
            return "table"

        # ── Test files ──────────────────────────────────────────────────
        if any(x in fname for x in ("test", "spec", "tests", "_test.", ".test.", ".spec.")):
            return "test"

        # ── Configuration ───────────────────────────────────────────────
        if cat == "config" or any(fname.endswith(x) for x in (".json", ".yaml", ".yml", ".toml", ".ini", ".env", ".config")):
            return "config"

        # ── Screens / UI components ─────────────────────────────────────
        if cat == "frontend" or lang in ("html", "tsx", "jsx"):
            if any(x in fname for x in ("page", "screen", "view", "form", "dialog", "modal", "layout")):
                return "screen"
            if _re.search(r"\bexport\s+(default\s+)?(function|const)\s+\w*(Page|Screen|View|Form|Layout)\b", content):
                return "screen"
            return "screen"

        # ── Controllers / Routes / API endpoints ────────────────────────
        if any(x in fname for x in ("controller", "route", "router", "handler", "endpoint", "api")):
            return "controller"
        if _re.search(r"@(app|router)\.(get|post|put|delete|patch)\s*\(|@(Get|Post|Put|Delete|Patch)Mapping|@RequestMapping", content):
            return "controller"
        if _re.search(r"\[Route\(|\[HttpGet\]|\[HttpPost\]|\[ApiController\]", content):
            return "controller"

        # ── Repositories / DAOs / Data Access ───────────────────────────
        if any(x in fname for x in ("repository", "repo", "dao", "dataaccess", "mapper")):
            return "repository"
        if _re.search(r"class\s+\w*(Repository|Repo|DAO|Mapper)\b", content):
            return "repository"

        # ── Services / Business Logic ────────────────────────────────────
        if any(x in fname for x in ("service", "manager", "handler", "processor", "worker", "job")):
            return "service"
        if _re.search(r"class\s+\w*(Service|Manager|Handler|Processor|Worker)\b", content):
            return "service"

        # ── Models / Entities / DTOs ─────────────────────────────────────
        if any(x in fname for x in ("model", "entity", "dto", "schema", "domain")):
            return "model"
        if _re.search(r"class\s+\w*(Model|Entity|DTO|Schema)\b|\[Table\(|\[Entity\]|@Entity\b", content):
            return "model"

        # ── Utilities / Helpers ──────────────────────────────────────────
        if any(x in fname for x in ("util", "helper", "common", "shared", "mixin")):
            return "module"

        # ── Default by category ──────────────────────────────────────────
        return {"backend": "service", "frontend": "screen", "database": "table",
                "documentation": "config", "config": "config"}.get(cat, "module")

    # ── Entity type metadata ──────────────────────────────────────────────────

    ENTITY_META = {
        "screen":     {"color": "#a78bfa", "icon": "🖥️",  "label": "Screens & UI"},
        "controller": {"color": "#22d3ee", "icon": "🔀",  "label": "Controllers & APIs"},
        "service":    {"color": "#60a5fa", "icon": "⚙️",  "label": "Services & Logic"},
        "repository": {"color": "#34d399", "icon": "🗃️",  "label": "Repositories & DAOs"},
        "model":      {"color": "#facc15", "icon": "📦",  "label": "Models & Entities"},
        "table":      {"color": "#4ade80", "icon": "🗄️",  "label": "Database Tables"},
        "view":       {"color": "#86efac", "icon": "👁️",  "label": "DB Views"},
        "procedure":  {"color": "#bbf7d0", "icon": "⚡",  "label": "Stored Procedures"},
        "test":       {"color": "#fb923c", "icon": "🧪",  "label": "Tests"},
        "config":     {"color": "#94a3b8", "icon": "⚙️",  "label": "Configuration"},
        "module":     {"color": "#c084fc", "icon": "📂",  "label": "Modules"},
    }

    @staticmethod
    def _extract_imports(file_path: str, content: str, language: str) -> List[str]:
        """
        Parse real import/using/require statements from source code.
        Returns a list of candidate names (lowercased) to resolve against indexed files.
        """
        import re as _re
        lang = (language or "").lower()
        fp_lower = file_path.lower()

        # Auto-detect language from extension when not provided
        if not lang:
            ext = fp_lower.rsplit(".", 1)[-1] if "." in fp_lower else ""
            lang = {
                "cs": "csharp", "java": "java", "py": "python",
                "ts": "typescript", "tsx": "typescript",
                "js": "javascript", "jsx": "javascript",
                "vb": "vbnet", "php": "php", "rb": "ruby", "go": "go",
                "sql": "sql", "cbl": "cobol", "cob": "cobol",
            }.get(ext, ext)

        # Only scan the first 4000 chars — imports are always at the top
        head = content[:4000]
        candidates: List[str] = []

        if lang in ("csharp", "cs", "c#"):
            # using Namespace.ClassName;  /  using static ...;
            for m in _re.finditer(
                r"^\s*using\s+(?:static\s+)?([A-Za-z_][\w.]+)\s*;",
                head, _re.MULTILINE
            ):
                parts = m.group(1).split(".")
                candidates.append(parts[-1])
                if len(parts) >= 2:
                    candidates.append(parts[-2])

        elif lang == "java":
            for m in _re.finditer(
                r"^\s*import\s+(?:static\s+)?([A-Za-z_][\w.]+)\s*;",
                head, _re.MULTILINE
            ):
                parts = m.group(1).split(".")
                candidates.append(parts[-1])
                if len(parts) >= 2:
                    candidates.append(parts[-2])

        elif lang == "python":
            for m in _re.finditer(
                r"^\s*from\s+([\w.]+)\s+import\b", head, _re.MULTILINE
            ):
                parts = m.group(1).replace(".", "/").split("/")
                candidates.append(parts[-1])
            for m in _re.finditer(
                r"^\s*import\s+([\w.]+)", head, _re.MULTILINE
            ):
                parts = m.group(1).replace(".", "/").split("/")
                candidates.append(parts[-1])

        elif lang in ("javascript", "typescript", "js", "ts", "jsx", "tsx"):
            # import ... from './path/to/module'
            for m in _re.finditer(
                r"""import\s+.*?from\s+['"]([^'"]+)['"]""", head, _re.DOTALL
            ):
                path = m.group(1).rstrip("/")
                name = path.split("/")[-1].split(".")[0]
                if name and name.lower() not in ("index", ""):
                    candidates.append(name)
                elif "/" in path:
                    parts = path.split("/")
                    if len(parts) >= 2:
                        candidates.append(parts[-2])
            # require('./path')
            for m in _re.finditer(
                r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)""", head
            ):
                path = m.group(1).rstrip("/")
                name = path.split("/")[-1].split(".")[0]
                if name and name.lower() not in ("index", ""):
                    candidates.append(name)

        elif lang in ("vbnet", "vb"):
            for m in _re.finditer(
                r"^\s*Imports\s+([A-Za-z_][\w.]+)", head, _re.MULTILINE
            ):
                parts = m.group(1).split(".")
                candidates.append(parts[-1])

        elif lang == "php":
            for m in _re.finditer(
                r"""(?:require|include)(?:_once)?\s*\(?['"]([^'"]+)['"]\)?""", head
            ):
                name = m.group(1).rstrip("/").split("/")[-1].split(".")[0]
                candidates.append(name)
            for m in _re.finditer(
                r"^\s*use\s+([A-Za-z_][\w\\]+)", head, _re.MULTILINE
            ):
                parts = m.group(1).replace("\\", "/").split("/")
                candidates.append(parts[-1])

        elif lang == "go":
            for m in _re.finditer(
                r"""import\s+(?:\w+\s+)?['"]([^'"]+)['"]""", head
            ):
                name = m.group(1).rstrip("/").split("/")[-1]
                candidates.append(name)

        elif lang in ("cobol", "cbl", "cob"):
            for m in _re.finditer(r"\bCOPY\s+(\w+)", head, _re.IGNORECASE):
                candidates.append(m.group(1))

        elif lang in ("sql", "tsql", "plsql"):
            # EXEC / EXECUTE stored_proc
            for m in _re.finditer(
                r"\bEXEC(?:UTE)?\s+(?:\[?[\w]+\]?\.)?\[?(\w+)\]?\b",
                head, _re.IGNORECASE
            ):
                candidates.append(m.group(1))
            # FROM table / JOIN table — find referenced tables
            for m in _re.finditer(
                r"\b(?:FROM|JOIN)\s+\[?(\w+)\]?\b", head, _re.IGNORECASE
            ):
                candidates.append(m.group(1))

        # Normalize: lowercase, deduplicate, skip noise
        _NOISE = {
            "system", "microsoft", "windows", "collections", "generic",
            "linq", "threading", "tasks", "io", "text", "net", "web",
            "data", "annotations", "diagnostics", "componentmodel",
            "lang", "util", "java", "javax", "org", "com",
            "react", "vue", "angular", "lodash", "moment",
            "os", "sys", "re", "json", "datetime", "typing",
        }
        seen_c: set = set()
        normalized: List[str] = []
        for c in candidates:
            c = c.strip().lower()
            if c and len(c) > 1 and c not in _NOISE and c not in seen_c:
                seen_c.add(c)
                normalized.append(c)

        return normalized

    def get_knowledge_graph(self, project_id: str, max_nodes: int = 100) -> Dict[str, Any]:
        """
        Build an accurate knowledge graph based on real import/dependency parsing.

        Edges (in priority order):
        1. Import edges  — parsed from actual using/import/require statements (weight=4)
        2. Structural    — same directory, fallback for files with no resolved imports (weight=2)
        """
        if project_id not in self.bm25_state:
            self._load_bm25(project_id)

        state = self.bm25_state.get(project_id)
        if not state:
            return {"nodes": [], "edges": [], "groups": []}

        meta_list = state.get("metadata", [])
        corpus = state.get("corpus", [])  # list of raw text strings (one per chunk)

        # ── Pass 1: Aggregate content & metadata per file ─────────────────────
        file_map: Dict[str, Dict] = {}
        file_content: Dict[str, str] = {}   # full aggregated content per file path

        scan_limit = min(len(meta_list), max_nodes * 6)
        for i in range(scan_limit):
            meta = meta_list[i]
            chunk_text = corpus[i] if i < len(corpus) else ""
            fp = meta.get("file_path") or meta.get("file_name") or f"chunk_{i}"
            lang = meta.get("language", "")
            cat = meta.get("category", "backend")

            # Accumulate raw text per file (cap at 8 KB to keep memory bounded)
            existing = file_content.get(fp, "")
            if len(existing) < 8192:
                file_content[fp] = existing + "\n" + chunk_text

            if fp not in file_map:
                parts = fp.replace("\\", "/").split("/")
                module = parts[-2] if len(parts) >= 2 else parts[0]
                fname = parts[-1]
                file_map[fp] = {
                    "id": fp,
                    "label": fname,
                    "category": cat,
                    "language": lang,
                    "module": module,
                    "full_path": fp,
                    "entity_type": "",
                    "color": "#94a3b8",
                    "group": "",
                    "size": 6,
                    "chunk_count": 1,
                }
            else:
                file_map[fp]["chunk_count"] += 1
                file_map[fp]["size"] = min(22, 6 + file_map[fp]["chunk_count"])

        # ── Classify entity types ─────────────────────────────────────────────
        for fp, fdata in file_map.items():
            etype = self._detect_entity_type(
                fp,
                file_content.get(fp, ""),
                fdata["language"],
                fdata["category"],
            )
            em = self.ENTITY_META.get(etype, self.ENTITY_META["module"])
            fdata["entity_type"] = etype
            fdata["color"] = em["color"]
            fdata["group"] = etype
            fdata["icon"] = em["icon"]

        nodes = list(file_map.values())[:max_nodes]
        node_ids = {n["id"] for n in nodes}

        # ── Build basename → full-path lookup for import resolution ──────────
        # e.g. "orderservice" → ["src/services/OrderService.cs"]
        basename_to_paths: Dict[str, List[str]] = {}
        for nid in node_ids:
            parts = nid.replace("\\", "/").split("/")
            fname = parts[-1]
            base = fname.rsplit(".", 1)[0].lower() if "." in fname else fname.lower()
            basename_to_paths.setdefault(base, []).append(nid)
            # Also index by folder+base ("services/orderservice") for disambiguation
            if len(parts) >= 2:
                folder_base = f"{parts[-2].lower()}/{base}"
                basename_to_paths.setdefault(folder_base, []).append(nid)

        # ── Pass 2: Parse imports and build import edges ──────────────────────
        edges: List[Dict] = []
        seen: set = set()
        files_with_import_edges: set = set()

        for node in nodes:
            fp = node["id"]
            content = file_content.get(fp, "")
            lang = node["language"]
            candidates = self._extract_imports(fp, content, lang)

            for cand in candidates:
                targets = basename_to_paths.get(cand, [])
                for tgt in targets:
                    if tgt == fp or tgt not in node_ids:
                        continue
                    key = (fp, tgt)  # directed edge: importer → imported
                    rev_key = (tgt, fp)
                    if key not in seen and rev_key not in seen:
                        edges.append({
                            "source": fp,
                            "target": tgt,
                            "type": "import",
                            "weight": 4,
                            "label": f"imports {node['label'].rsplit('.', 1)[0]}",
                        })
                        seen.add(key)
                        files_with_import_edges.add(fp)
                        files_with_import_edges.add(tgt)

        # ── Pass 3: Structural edges (same directory) — fallback only ─────────
        # Only connect files that have NO import edges yet, to avoid clutter
        module_to_files: Dict[str, List[str]] = {}
        for node in nodes:
            module_to_files.setdefault(node["module"], []).append(node["id"])

        for module, flist in module_to_files.items():
            # Only include files without import edges (isolates that need grouping)
            orphans = [f for f in flist if f not in files_with_import_edges]
            orphans_capped = orphans[:8]
            for i in range(len(orphans_capped)):
                for j in range(i + 1, len(orphans_capped)):
                    a, b = orphans_capped[i], orphans_capped[j]
                    key = tuple(sorted([a, b]))
                    if key not in seen:
                        edges.append({
                            "source": a,
                            "target": b,
                            "type": "structural",
                            "weight": 2,
                            "label": f"in {module}",
                        })
                        seen.add(key)

        # Build group legend
        used_types = {n["entity_type"] for n in nodes}
        groups = [
            {
                "id": etype,
                "label": self.ENTITY_META.get(etype, {}).get("label", etype),
                "color": self.ENTITY_META.get(etype, {}).get("color", "#94a3b8"),
                "icon": self.ENTITY_META.get(etype, {}).get("icon", "📂"),
                "count": sum(1 for n in nodes if n["entity_type"] == etype),
            }
            for etype in self.ENTITY_META
            if etype in used_types
        ]

        return {"nodes": nodes, "edges": edges, "groups": groups}

    # ── Context summary ───────────────────────────────────────────────────────

    def get_project_context(self, project_id: str, mode: str = "system") -> str:
        doc_count = self.document_counts.get(project_id, 0)
        mode_config = self.MODE_CONFIGS.get(mode, self.MODE_CONFIGS["general"])
        bm25_active = project_id in self.bm25_state
        return (
            f"Project has {doc_count} indexed documents.\n"
            f"Current mode: {mode_config['name']}\n"
            f"Mode focus: {mode_config['description']}\n"
            f"Retrieval: {'BM25 + Semantic Hybrid' if bm25_active else 'Semantic only'}\n"
        )

    # ── Persistence ───────────────────────────────────────────────────────────

    def _save_vector_store(self, project_id: str):
        try:
            save_dir = f"vector_stores/{project_id}"
            os.makedirs(save_dir, exist_ok=True)
            self.vector_stores[project_id].save_local(save_dir)
            with open(f"{save_dir}/metadata.json", "w") as f:
                json.dump({
                    "document_count": self.document_counts[project_id],
                    "updated_at": datetime.utcnow().isoformat(),
                }, f)
            self._save_bm25(project_id)
            logger.info(f"Saved vector store for project {project_id}")
        except Exception as e:
            logger.error(f"Error saving vector store: {e}")

    def _load_vector_store(self, project_id: str) -> bool:
        try:
            save_dir = f"vector_stores/{project_id}"
            if not self.embeddings:
                return False
            if os.path.exists(save_dir):
                vs = FAISS.load_local(save_dir, self.embeddings, allow_dangerous_deserialization=True)
                self.vector_stores[project_id] = vs
                meta_file = f"{save_dir}/metadata.json"
                if os.path.exists(meta_file):
                    with open(meta_file) as f:
                        meta = json.load(f)
                        self.document_counts[project_id] = meta.get("document_count", 0)
                self._load_bm25(project_id)
                logger.info(f"Loaded vector store for project {project_id}")
                return True
            else:
                # Vector store missing — try to rebuild from DB chunks
                logger.warning(f"Vector store missing for {project_id}, attempting rebuild from DB…")
                return self._rebuild_from_db(project_id)
        except Exception as e:
            logger.error(f"Error loading vector store: {e}")
            return False

    def _rebuild_from_db(self, project_id: str) -> bool:
        """Rebuild FAISS index from DocumentChunk rows already in the database."""
        try:
            from database import get_db, DocumentChunk as DBChunk
            db = next(get_db())
            rows = db.query(DBChunk).filter(DBChunk.project_id == project_id).all()
            if not rows:
                logger.warning(f"No DB chunks found for {project_id}, cannot rebuild index")
                return False

            documents = [
                {
                    "content":     row.content or "",
                    "file_path":   row.file_path or "",
                    "file_name":   os.path.basename(row.file_path or ""),
                    "language":    row.language or "",
                    "category":    (row.chunk_metadata or {}).get("category", "general") if row.chunk_metadata else "general",
                    "chunk_index": row.chunk_index or 0,
                }
                for row in rows
                if row.content and row.content.strip()
            ]

            logger.info(f"Rebuilding index for {project_id} from {len(documents)} DB chunks…")
            return self.add_documents(project_id, documents)
        except Exception as e:
            logger.error(f"Failed to rebuild index for {project_id}: {e}", exc_info=True)
            return False

    def delete_project(self, project_id: str):
        try:
            self.vector_stores.pop(project_id, None)
            self.document_counts.pop(project_id, None)
            self.bm25_state.pop(project_id, None)
            save_dir = f"vector_stores/{project_id}"
            if os.path.exists(save_dir):
                import shutil
                shutil.rmtree(save_dir)
                logger.info(f"Deleted vector store for project {project_id}")
        except Exception as e:
            logger.error(f"Error deleting vector store: {e}")
