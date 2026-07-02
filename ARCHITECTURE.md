# Code Knowledge Fabric Engine — Architecture & Technical Design

> v3.0 · FastAPI + LangGraph + Hybrid RAG + Quality Loop + SSE Streaming

---

## System Overview

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              CLIENT LAYER (Port 8080)                            │
│                                                                                  │
│    React 18 + TypeScript + Vite + Tailwind CSS + shadcn/ui                      │
│                                                                                  │
│    Dashboard  │  Project Wizard  │  Deliverables  │  Chat  │  Insights           │
│                                                                                  │
│    AgentWorkflowPanel  │  VersionHistoryPanel  │  KnowledgeGraph                 │
└────────────────────────────────┬────────────────────────────────────────────────┘
                                 │  HTTP/REST + Server-Sent Events
                                 │  Vite dev proxy: /api → localhost:8000
                                 ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              API LAYER (Port 8000)                               │
│                                                                                  │
│    FastAPI + Uvicorn (--workers 1, single process required)                      │
│                                                                                  │
│    routers/analyses.py  │  routers/projects.py  │  routers/chat.py              │
│    routers/insights.py  │  routers/stats.py     │  routers/media.py             │
│                                                                                  │
│    state.py — process-global: ThreadPoolExecutor, asyncio.Queue (SSE), progress  │
└────────────────────────────────┬────────────────────────────────────────────────┘
                                 │
          ┌──────────────────────┼──────────────────────┐
          ▼                      ▼                      ▼
┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐
│  AGENT PIPELINE  │   │   RAG / SEARCH   │   │  DATA SERVICES   │
│                  │   │                  │   │                  │
│  agent_service   │   │  rag_service     │   │  ingest.py       │
│  (LangGraph 5-   │   │  (FAISS + BM25   │   │  code_analyzer   │
│   persona chain) │   │   hybrid + RRF   │   │  cobol_parser    │
│                  │   │   + dynamic K)   │   │  tandem_parser   │
│  quality_loop_   │   │                  │   │  document_parser │
│  service.py      │   │  llm_provider    │   │                  │
│  (up to 5 runs,  │   │  (OpenAI/Azure/  │   │  export_service  │
│   score ≥ 90)    │   │   Ollama/Custom) │   │  diagram_service │
│                  │   │                  │   │  insights_service│
└────────┬─────────┘   └────────┬─────────┘   └────────┬─────────┘
         │                      │                      │
         └──────────────────────┼──────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                               DATA LAYER                                         │
│                                                                                  │
│    SQLite  ckfe.db  (SQLAlchemy)              FAISS vector stores               │
│    ─────────────────────────────              ──────────────────────────────    │
│    Project                                    backend/vector_stores/{id}/       │
│    AnalysisResult (+ versions)                • index.faiss                    │
│    DocumentChunk                              • index.pkl                       │
│    KnowledgeBase                              • bm25_data.pkl (BM25 corpus)     │
│    ChatHistory                                                                  │
│    AnalysisVersion                                                              │
│    MediaFile                                                                    │
└─────────────────────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                             LLM LAYER (External)                                 │
│                                                                                  │
│    OpenAI API (default)  │  Azure OpenAI  │  Ollama (local)  │  Custom LiteLLM  │
│    text-embedding-3-small/large  (embeddings)                                    │
│    gpt-4.1-mini / gpt-4o / gpt-4.1  (generation)                               │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## Multi-Agent Pipeline (LangGraph)

The core generation pipeline is a sequential 5-persona LangGraph chain implemented in `agent_service.py`.

```
                     ┌──────────────────────────────────────┐
                     │           GENERATION REQUEST          │
                     │   (project_id, artifact_type, model,  │
                     │    sme_feedback, quality_loop_config) │
                     └──────────────────┬───────────────────┘
                                        │
                                        ▼
                     ┌──────────────────────────────────────┐
                     │   1. BUSINESS ANALYST (amber)         │
                     │   • Extracts business rules           │
                     │   • Identifies stakeholder needs      │
                     │   • Scopes functional boundaries      │
                     │   • Injects SME feedback if present   │
                     └──────────────────┬───────────────────┘
                                        │ context dict
                                        ▼
                     ┌──────────────────────────────────────┐
                     │   2. TECHNICAL ARCHITECT (cyan)       │
                     │   • Assesses system design patterns   │
                     │   • Identifies tech debt              │
                     │   • Maps integration points           │
                     └──────────────────┬───────────────────┘
                                        │
                                        ▼
                     ┌──────────────────────────────────────┐
                     │   3. DOMAIN SPECIALIST (violet)       │
                     │   • DBA focus for db_analysis         │
                     │   • QA focus for test_cases           │
                     │   • PM focus for user_stories         │
                     │   • BA focus for BRD/FRD              │
                     └──────────────────┬───────────────────┘
                                        │
                                        ▼
                     ┌──────────────────────────────────────┐
                     │   4. DOCUMENT WRITER (green)          │
                     │   • Formats structured final artifact │
                     │   • Applies artifact-specific schema  │
                     │   • Produces markdown output          │
                     └──────────────────┬───────────────────┘
                                        │
                                        ▼
                     ┌──────────────────────────────────────┐
                     │   5. LLM JUDGE (red)                  │
                     │   • Evaluates completeness 0–100      │
                     │   • Identifies strengths and gaps     │
                     │   • Returns judge_score + feedback    │
                     │   • Triggers quality loop if < 90     │
                     └──────────────────┬───────────────────┘
                                        │
                          SSE events emitted at each step
                          (agent name, status, output preview)
```

Each agent is a LCEL chain: `ChatPromptTemplate | ChatOpenAI | StrOutputParser`

Agent progress events are pushed into `state.sse_queues[analysis_id]` and streamed to the frontend via `GET /api/projects/{id}/analyses/{aid}/stream`.

---

## Quality Loop

`quality_loop_service.py` wraps `agent_service.py` and runs up to 5 iterations, escalating strategy until `judge_score ≥ 90`:

```
Run 1  gpt-4o-mini   temperature=0.3   strategy="baseline"
Run 2  gpt-4o        temperature=0.3   strategy="standard"
Run 3  gpt-4o        temperature=0.2   strategy="conservative"
Run 4  gpt-4o        temperature=0.3   strategy="chain_of_thought"
Run 5  gpt-4o        temperature=0.4   strategy="synthesis" (incorporates prior runs)
```

All runs saved to `AnalysisVersion` table. Best version (highest judge_score) written back to `AnalysisResult`. Frontend can compare diffs between any two versions and roll back.

---

## Hybrid RAG Architecture

`rag_service.py` builds two indices per project and fuses results using Reciprocal Rank Fusion:

```
Query
  │
  ├──► FAISS semantic search  (top K×3 by cosine similarity)
  │         OpenAI text-embedding-3-small vectors
  │
  ├──► BM25 keyword search    (top K×3 by Okapi BM25 score)
  │         corpus stored in bm25_data.pkl alongside FAISS index
  │
  └──► Reciprocal Rank Fusion (RRF)
            combined_score = 0.6 × semantic_rank + 0.4 × bm25_rank
            Return top K documents
```

**Dynamic K** is computed from query complexity:

| Query tokens | K |
|---|---|
| < 8 (simple lookup) | 3 |
| 8–20 (moderate) | 5 |
| 20–50 (complex) | 8 |
| 50+ (architectural) | 12 |

Vector stores live in `backend/vector_stores/{project_id}/` — NOT in `INDEX_DIR` from `.env` (legacy, unused).

---

## SSE Streaming Architecture

```
Background thread (ThreadPoolExecutor)
     │  emits agent events
     ▼
state.sse_queues[analysis_id]   ← asyncio.Queue (per analysis run)
     │
     ▼
GET /api/projects/{pid}/analyses/{aid}/stream
     │  EventSourceResponse (sse-starlette)
     ▼
Browser EventSource  →  AgentWorkflowPanel.tsx
     │  parses {agent, status, message, output_preview, score}
     ▼
Live agent cards  +  scrolling activity log  +  judge score panel
```

Key constraint: `asyncio.Queue` is tied to the event loop. The app must run with `--workers 1`. Multiple workers each create their own event loop and their own `state.sse_queues` dict — cross-process streaming is impossible without a message broker.

---

## File Ingestion Pipeline

```
Upload (files / ZIP / GitHub URL)
  │
  ├─► code_analyzer.py      — AST parsing, language detection, chunking
  │       Java / Python / C# / JS/TS / SQL / Go / Rust / C++ / ABAP / RPG …
  │
  ├─► cobol_parser.py       — COBOL-specific structured parsing
  │
  ├─► tandem_parser.py      — Tandem/TAL parser
  │
  └─► document_parser.py    — PDF (pypdf) · Word (.docx) · plain text

  All parsers produce:  List[Document(content=str, metadata=dict)]

  ingest.py orchestrates:
    1. Parse files → Document chunks
    2. Save chunks to DocumentChunk table (SQLite)
    3. Add chunks to FAISS + BM25 index
    4. Update project.status → "ready"
```

Incremental re-index: existing chunks for unchanged files are preserved; new files appended.

---

## Export Service

`export_service.py` generates Word / Markdown / HTML from the stored artifact content.

Runs in `ThreadPoolExecutor` (blocking I/O — must not block uvicorn event loop).

```
AnalysisResult.content (JSON with sections)
  │
  └─► ExportService.export()
        │
        ├─► _to_word()       python-docx
        │     • Heading styles H1/H2/H3
        │     • Tables with header row
        │     • Code blocks (Courier New, shaded)
        │     • Bold/italic inline runs
        │     • _add_markdown_text() — paragraph accumulator
        │       (safe: always advances i, no infinite-loop risk)
        │
        ├─► _to_markdown()   plain text with GitHub-flavoured markdown
        │
        └─► _to_html()       styled HTML with dark-theme CSS

  Download filename format: {ProjectName}_{TYPE}_v1.0_{YYYYMMDD}.{ext}
  Content-Disposition header: attachment; filename="..."  (quoted)
```

---

## Database Schema (SQLite / PostgreSQL)

```
projects
├── id              UUID PK
├── name
├── description
├── domain
├── environment
├── status          (uploading → indexing → ready → error)
├── created_at      INDEX
└── updated_at

analysis_results
├── id              UUID PK
├── project_id      FK → projects   INDEX
├── analysis_type   (reverse_eng | brd | frd | migration_plan |
│                    tdd | db_analysis | user_stories | test_cases)
├── status          (in-progress | complete | partial | failed)  INDEX
├── content         JSON (sections dict)
├── judge_score     FLOAT
├── judge_feedback  TEXT
├── model_used
├── strategy
├── version_number  INT
├── run_number      INT
├── grounding_score FLOAT
├── sme_feedback    TEXT
├── created_at      INDEX
└── updated_at

analysis_versions
├── id              UUID PK
├── analysis_id     FK → analysis_results
├── version_number  INT
├── content         JSON
├── judge_score     FLOAT
├── model_used
├── strategy
└── created_at

document_chunks
├── id              UUID PK
├── project_id      FK → projects   INDEX
├── file_path
├── content         TEXT
├── language
├── chunk_index     INT
├── metadata        JSON
└── created_at

knowledge_base
├── id              UUID PK
├── project_id      FK → projects
├── filename
├── content         TEXT
└── created_at

chat_history
├── id              UUID PK
├── project_id      FK → projects
├── message
├── response
├── sources         JSON
└── created_at

media_files
├── id              UUID PK
├── project_id      FK
├── filename
├── original_name
├── file_type
└── created_at
```

Indexes created on first start via `run_migrations()` in `database.py` using `CREATE INDEX IF NOT EXISTS` — safe to run on existing databases.

---

## LLM Provider Abstraction

`llm_provider.py` is the single point of LLM configuration. `get_llm(model, temperature, timeout)` returns a LangChain-compatible `ChatOpenAI` (or equivalent) instance:

```
LLM_PROVIDER env var
  │
  ├── "openai"    → ChatOpenAI(api_key=OPENAI_API_KEY)
  ├── "azure"     → AzureChatOpenAI(AZURE_OPENAI_*)
  ├── "anthropic" → ChatAnthropic(api_key=ANTHROPIC_API_KEY)
  ├── "ollama"    → ChatOpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")
  └── "custom"    → ChatOpenAI(base_url=CUSTOM_LLM_BASE_URL, api_key=CUSTOM_LLM_API_KEY)
                      optional: LiteLLMTokenManager for auto token refresh
                      (LITELLM_AUTH_ENDPOINT + username/password → 18-min daemon thread)

get_embedding_model() → OpenAIEmbeddings (always uses OPENAI_API_KEY regardless of provider)
```

Auto-detection order (when `LLM_PROVIDER` not set): Azure → Ollama → Custom → OpenAI.

---

## Frontend Architecture

```
frontend/src/
│
├── lib/api.ts                  — Typed HTTP client (single source of truth)
│                                 All endpoint calls, TypeScript types, base URL
│
├── App.tsx                     — React Router v6 routes
│
└── components/
    ├── Dashboard.tsx           — Landing: stats cards, project list, recent activity
    │                             Polls: /api/stats, /api/recent-activity
    │
    ├── GlobalSearch.tsx        — ⌘K global semantic search overlay
    │
    └── projects/
        ├── ProjectWizard.tsx   — Multi-step onboarding wizard
        │   ├── BasicInfoStep   — Name, description, domain, environment
        │   ├── SourceInputsStep — File/ZIP/GitHub upload
        │   └── SupportingKnowledgeStep — Supporting PDF/Word docs
        │
        └── ProjectDetail.tsx   — Container: polls project status every 4s
            │
            ├── OverviewTab.tsx
            │   • Uploaded files list (name, language, chunk count, size)
            │   • Project metadata
            │   • Ingestion log
            │   • Add more files (append mode)
            │
            ├── DeliverablesTab.tsx
            │   • 8 artifact type cards (4 Modernization + 4 Enhancement)
            │   • Model selector (gpt-4o-mini → gpt-4.1)
            │   • Quality loop toggle + target score
            │   • Generate / Regenerate buttons
            │   • Judge score badge on completed artifacts
            │   • SME feedback panel (expandable, submit → stored in DB)
            │   • Download (Word / Markdown / HTML)
            │   • History button → VersionHistoryPanel sheet
            │
            ├── AgentWorkflowPanel.tsx
            │   • Connects to SSE stream for active generation
            │   • 5 animated agent cards with glow rings (amber/cyan/violet/green/red)
            │   • SVG connector arrows with traveling packet animation
            │   • Brain-dot "thinking" indicator on active agent
            │   • Scrolling live activity log
            │   • Judge score circular display
            │
            ├── VersionHistoryPanel.tsx
            │   • Lazy-loaded when sheet opens (no background polling)
            │   • Unified diff between any two versions
            │   • One-click rollback
            │
            ├── InsightsTab.tsx
            │   • Tech stack breakdown (language, file count, line count)
            │   • Complexity hotspots chart
            │   • Knowledge graph (force-directed, react-force-graph-2d)
            │   • Architecture diagram (Mermaid)
            │   • Database ER diagram (Mermaid)
            │   • Modernization recommendations (derived from actual detected stack)
            │
            └── ChatTab.tsx
                • RAG chat (Code / Database / System modes)
                • Source citations per response
                • Chat history
```

---

## Request Lifecycle: Document Generation

```
User clicks Generate
        │
        ▼
POST /api/analyze
  {project_id, analysis_type, model, quality_loop, target_score, sme_feedback}
        │
        ▼
analyses.py router
  • Creates AnalysisResult row (status=in-progress)
  • Returns analysis_id immediately (202 Accepted)
  • Submits _run_analysis_bg() to ThreadPoolExecutor
        │
        ▼  (background thread)
quality_loop_service.run_quality_loop()
  │
  ├── Loop run 1..5:
  │     agent_service.run_agents(project_id, type, model, strategy, sme_feedback)
  │       │
  │       ├── RAG: hybrid_search(query) → top-K grounding chunks
  │       ├── Agent 1 (BA) → SSE event → state.sse_queues[analysis_id]
  │       ├── Agent 2 (TA) → SSE event
  │       ├── Agent 3 (DS) → SSE event
  │       ├── Agent 4 (DW) → SSE event
  │       └── Agent 5 (Judge) → SSE event + judge_score
  │
  │     Save AnalysisVersion (run N)
  │     If judge_score ≥ target → break
  │     Else escalate model/strategy for next run
  │
  └── Write best version to AnalysisResult (status=complete)
        │
        ▼
Frontend SSE stream closes (type="complete" sentinel event)
AgentWorkflowPanel unmounts / shows final judge score
DeliverablesTab shows completed card with download buttons
```

---

## Request Lifecycle: File Download

```
User clicks Download (Word / Markdown / HTML)
        │
        ▼
GET /api/analyses/{id}/download?format=word
        │
        ▼
analyses.py router
  • Reads AnalysisResult.content, type, project_id from DB
  • Closes DB session before blocking I/O
  • loop = asyncio.get_running_loop()
  • content_bytes = await loop.run_in_executor(None, export_fn, content)
  • Returns StreamingResponse(BytesIO(content_bytes))
  • Header: Content-Disposition: attachment; filename="ProjectName_BRD_v1.0_20260404.docx"
        │
        ▼
Browser saves file
```

Critical: `asyncio.get_running_loop()` not `get_event_loop()` — required for Python 3.10+.

---

## Performance Characteristics

| Operation | Typical latency | Notes |
|---|---|---|
| Project list / stats | < 100 ms | SQL with indexes; no content fields loaded |
| File list | < 200 ms | GROUP BY aggregation (no content rows loaded) |
| Recent activity | < 100 ms | joinedload eliminates N+1 query |
| Chat response | 2–6 s | Hybrid search + LLM call |
| Single-agent artifact | 20–60 s | 5 LLM calls + RAG |
| Quality loop (5 runs) | 2–5 min | Up to 25 LLM calls |
| Word download | < 2 s | python-docx in executor |
| FAISS search | < 50 ms | In-memory index |

SQLite WAL mode + 30-second busy_timeout enabled. SQLite is not the bottleneck for single-user or small-team usage.

---

## Technology Stack Summary

| Layer | Technology | Version |
|---|---|---|
| Frontend | React + TypeScript + Vite | 18 / 5.x / 5.x |
| UI Components | Tailwind CSS + shadcn/ui | 3.x / latest |
| Graph Visualization | react-force-graph-2d | latest |
| Backend Framework | FastAPI + Uvicorn | 0.100+ |
| ORM | SQLAlchemy | 2.x |
| Validation | Pydantic | 2.x |
| AI Agents | LangGraph + LangChain | 0.2+ |
| LLM client | langchain-openai | 0.1+ |
| Vector search | FAISS (faiss-cpu) | latest |
| Keyword search | rank-bm25 (BM25Okapi) | 0.2+ |
| Embeddings | OpenAI text-embedding-3-* | via API |
| SSE streaming | sse-starlette | 1.6+ |
| Word export | python-docx | 0.8+ |
| PDF parsing | pypdf | 3.x |
| COBOL parsing | custom (cobol_parser.py) | — |
| Tandem/TAL parsing | custom (tandem_parser.py) | — |
| Diagrams | Mermaid.js (frontend render) | latest |
| Database (default) | SQLite + WAL mode | 3.x |
| Database (production) | PostgreSQL / MySQL / MSSQL | any |

---

## Scalability Path

| Component | Current (dev) | Production upgrade |
|---|---|---|
| Database | SQLite (`ckfe.db`) | PostgreSQL (set `DATABASE_URL`) |
| Vector store | FAISS local files | Managed vector DB (Pinecone, pgvector) |
| Background tasks | ThreadPoolExecutor | Celery + Redis |
| API instances | Single Uvicorn process | Multiple instances behind a load balancer (requires externalizing SSE queues to Redis Streams) |
| File storage | Local `backend/uploads/` | Object storage (S3, Azure Blob) |
| LLM | OpenAI API | Azure OpenAI / enterprise LiteLLM (token auto-refresh built in) |

---

*Code Knowledge Fabric Engine v3.0 · Architecture updated 2026-04-03*
