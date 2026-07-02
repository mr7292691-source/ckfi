# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Commands

### Backend (FastAPI, Python 3.9+)
```bash
cd backend
pip install -r requirements.txt          # first time
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
```
Must use `--workers 1` — the app uses process-global state (`state.py`) and in-memory queues that break under multiple workers.

### Frontend (React 18, Vite, TypeScript)
```bash
cd frontend
npm install                              # first time
npm run dev                              # dev server on port 8080
npm run build                            # production build
npm run lint                             # ESLint
```

### One-click start (Windows PowerShell)
```powershell
.\start.ps1          # opens two terminal windows
.\start-backend.ps1  # backend only
.\start-frontend.ps1 # frontend only
```

### Stop by port (cross-shell safe)
```python
python -c "import os, signal; os.kill(<PID>, signal.SIGTERM)"
```
`taskkill /PID X /F` does not work in Git Bash (interprets `/PID` as path). Use the Python one-liner instead.

### URLs
| URL | Purpose |
|---|---|
| `http://localhost:8080` | React UI |
| `http://localhost:8000/health` | Backend health + LLM provider info |
| `http://localhost:8000/docs` | Swagger / interactive API docs |

---

## Architecture Overview

### Backend structure
```
backend/
├── main.py              # FastAPI app: thin entrypoint, registers 6 routers
├── state.py             # Process-global singletons: executor, sse_queues, analysis_progress, upload_logs
├── services.py          # All service singletons initialized once and shared by all routers
├── models.py            # All Pydantic request/response models
├── database.py          # SQLAlchemy models + multi-DB config (SQLite/Postgres/MySQL/MSSQL)
├── llm_provider.py      # LLM abstraction: get_llm(), get_embedding_model(), get_provider_info()
├── agent_service.py     # LangGraph 5-persona pipeline (Business Analyst → Tech Architect → Domain Specialist → Writer → Judge)
├── quality_loop_service.py  # Runs agent_service up to 5 times, escalating model/strategy until score ≥ 90%
├── rag_service.py       # Hybrid BM25 + FAISS search with Reciprocal Rank Fusion and dynamic K
├── ingest.py            # Orchestrates file ingestion → parsing → chunking → FAISS index
├── export_service.py    # Generates Word/Markdown/HTML artifacts (run in executor — blocking I/O)
├── routers/
│   ├── analyses.py      # Generation, status, download, diff, version history, SME feedback
│   ├── projects.py      # CRUD, upload, GitHub ingest, file listing
│   ├── chat.py          # RAG-powered chat (3 modes: code/db/system)
│   ├── insights.py      # Tech stack, complexity, knowledge graph, diagrams
│   ├── stats.py         # Dashboard stats, recent activity, extended stats, agent personas
│   └── media.py         # Uploaded file serving
└── .env                 # LLM provider config + FAISS/chunking settings
```

Key constraint: `state.py` uses `asyncio.Queue` for SSE — all routers share the same event loop. Never spawn a second uvicorn worker.

### Frontend structure
```
frontend/src/
├── lib/api.ts           # All HTTP calls to backend — single source of truth for types + API contract
├── App.tsx              # React Router routes
├── components/
│   ├── Dashboard.tsx    # Landing page: stats cards, project list, recent activity
│   ├── GlobalSearch.tsx # ⌘K global search
│   ├── projects/
│   │   ├── ProjectWizard.tsx          # Multi-step new-project wizard
│   │   ├── ProjectDetail.tsx          # Container: 4-second poll for project status
│   │   └── detail/
│   │       ├── DeliverablesTab.tsx    # Generation UI, quality loop config, model selector, judge score
│   │       ├── AgentWorkflowPanel.tsx # Live SSE agent cards (Business Analyst → Judge)
│   │       ├── VersionHistoryPanel.tsx # Version diff + rollback (lazy-loaded on sheet open)
│   │       ├── InsightsTab.tsx        # Tech stack, knowledge graph, complexity
│   │       ├── ChatTab.tsx            # RAG chat with source citations
│   │       └── OverviewTab.tsx        # Uploaded files list, project metadata
```

The frontend has no build-time proxy — API calls go to `VITE_API_URL` (defaults to `/api`). In dev, Vite proxies `/api` → `http://localhost:8000`.

### LLM provider
`llm_provider.py` is the single place to change the LLM. Controlled by `LLM_PROVIDER` env var:
- `openai` → `OPENAI_API_KEY` + `OPENAI_MODEL`
- `azure` → `AZURE_OPENAI_*` vars
- `anthropic` → `ANTHROPIC_API_KEY` + `ANTHROPIC_MODEL`
- `ollama` → `OLLAMA_BASE_URL` + `OLLAMA_MODEL`
- `custom` → `CUSTOM_LLM_BASE_URL` + `CUSTOM_LLM_API_KEY` + `CUSTOM_LLM_MODEL`

### Quality loop strategy ladder
Defined in both `agent_service.py` and `quality_loop_service.py` (must stay in sync):
Run 1: `gpt-4.1-mini` (fast baseline) → Run 2: `gpt-4o` → Runs 3–5: `gpt-4.1` (conservative / CoT / synthesis).
Target score ≥ 90 (configurable). Best version auto-selected; all runs persisted.

### Database
Default: SQLite (`ckfe.db` in the `backend/` directory). Controlled by `DB_TYPE` env var. SQLite is fine for dev/demo; use PostgreSQL for production. Note: `cast(col, SADate)` crashes on SQLite — always use `func.date()` in queries.

### Known env requirement
`KMP_DUPLICATE_LIB_OK=TRUE` must be set before FAISS imports (OpenMP conflict on Windows). It is set at the top of `main.py` via `os.environ.setdefault(...)` and also in `backend/.env`.

---

## Key Patterns

- **Async blocking work**: Any synchronous call (export, file I/O) must be offloaded with `await loop.run_in_executor(None, fn, ...)` to avoid blocking uvicorn.
- **SSE streaming**: Analysis generation emits agent events into `state.sse_queues[analysis_id]` (asyncio.Queue). The `/stream` endpoint in `analyses.py` drains this queue to the client.
- **List responses strip heavy fields**: `list_analyses` intentionally omits `content`, `raw_output`, `sections`, `output` — fetch a single analysis by ID to get full content.
- **Poll intervals**: Frontend polls analysis status every 3 s and project status every 4 s to reduce server load.
- **Version history**: `VersionHistoryPanel` only fetches data when the sheet is opened — no background polling.
