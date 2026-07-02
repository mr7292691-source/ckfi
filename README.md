# Code Knowledge Fabric Engine (CKFE)

> **Turn decades of legacy code into living knowledge — in minutes, not months.**

An AI-powered platform that ingests your legacy codebase, understands its business intent,
and generates production-ready documentation through a self-improving multi-agent pipeline.

![Version](https://img.shields.io/badge/version-4.0.0-0891b2?style=flat-square)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688?style=flat-square)
![React](https://img.shields.io/badge/React-18-61DAFB?style=flat-square)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-7C3AED?style=flat-square)

---

## What It Does

```
Legacy Codebase          AI Pipeline                Living Documentation
──────────────   ──►   ─────────────────────   ──►  ──────────────────────────
COBOL / TAL             5-Persona Multi-Agent        Business Requirements (BRD)
Java / C# / .NET        + Dynamic Agent Studio       Functional Requirements (FRD)
SQL / RPG / ABAP        + Hybrid RAG (BM25+FAISS)    Technical Design (TDD)
Python / JS / TS        + Quality Loop               Migration Plan
ZIP / GitHub            + LLM Judge                  Test Cases · User Stories
PDF / Word / PPT        + Document Pre-processing    + Custom Agent Outputs
Meeting Transcripts     + Duplicate Detection
```

No manual effort. No interviews. No reverse-engineering by hand.

---

## Key Features

### 1. Multi-Agent Pipeline (LangGraph)
Five specialized AI personas collaborate on every document — visible in real time:

| Agent | Role |
|---|---|
| **Business Analyst** | Extracts business rules, processes, and stakeholder needs |
| **Technical Architect** | Assesses system design, tech debt, and patterns |
| **Domain Specialist** | Deep-dives into DBA / QA / PM context |
| **Document Writer** | Formats the structured final artifact |
| **LLM Judge** | Scores quality 0–100 · identifies gaps |

Agent activity streams live to the UI via Server-Sent Events (SSE).

### 2. Agent Studio — Build Custom Agents
Create any agent from a plain-English objective. The meta-LLM designs a custom pipeline:

- **Meeting Transcript Summarizer** → single-pass: Meeting Analyst → Writer
- **Security Audit** → Vulnerability Scanner → Risk Rater → Remediation Advisor → Writer
- **Data Dictionary** → Schema Extractor → Relationship Mapper → Writer
- **Any custom need** → AI designs the right agents for the job

9 built-in templates included. User-created agents are saved and reusable across projects.

### 3. Self-Improving Quality Loop
Runs up to 5 iterations, escalating model and strategy until quality ≥ 90%:

| Run | Model | Strategy |
|-----|-------|----------|
| 1 | GPT-4.1 Mini | Fast baseline |
| 2 | GPT-4o | Standard quality |
| 3–5 | GPT-4.1 | Conservative / CoT / Synthesis |

All runs stored — compare diffs, roll back to any version.

### 4. Hybrid RAG (BM25 + Semantic + Dynamic K)
- **BM25** for exact keyword/identifier matching
- **FAISS semantic search** for business intent and synonyms
- **Reciprocal Rank Fusion** combines both signals
- Every section grounded with source file citations

### 5. Document Pre-processing
Before chunking, documents are automatically cleaned:
- **Word (.docx)**: Headers, footers, TOC paragraphs, page number fields removed
- **PDF**: Repeated header/footer lines detected across pages and stripped; TOC pages skipped
- **All formats**: Copyright notices, CONFIDENTIAL watermarks, page numbers stripped

### 6. Duplicate File Detection
SHA-256 hash computed for every upload:
- Detects identical files uploaded again (by hash and filename)
- **Skip** — don't re-index
- **Replace** — delete old chunks, index new version
- **Keep Both** — version alongside existing

### 7. Upload Controls (configurable in `.env`)
- Token-based access control (`X-Upload-Token` header)
- Per-file size limit (default 50 MB)
- File type whitelist
- LLM quality gate — rejects low-quality documents below a configurable score

### 8. 8 Production-Ready Deliverables
| Modernization | Enhancement |
|---|---|
| Reverse Engineering Document | Technical Design (TDD) |
| Business Requirements (BRD) | Database Analysis & ER Diagrams |
| Functional Requirements (FRD) | User Stories |
| Migration Plan | Test Cases |

### 9. RAG-Powered Chat Assistant
Ask natural-language questions about your code in three modes:
- **Code** — source files, functions, logic
- **Database** — schema, queries, table relationships
- **System** — architecture, flows, integrations

### 10. Tech Stack Insights
- Language breakdown with correct identification of 80+ languages (COBOL, XAML, ABAP, F#, Dart, etc.)
- Complexity hotspots
- Knowledge graph (force-directed visual)
- Architecture & ER diagrams

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.9+ | 3.11 recommended |
| Node.js | 18+ | For the frontend |
| npm | 8+ | Comes with Node.js |
| OpenAI API key | — | Or Azure / Anthropic / Ollama |

---

## Quick Start (First Time Setup)

### Step 1 — Get the code

Unzip the provided archive or clone from GitHub.

### Step 2 — Configure the backend

```powershell
cd backend
copy .env.example .env
```

Open `backend\.env` and set your API key:

```env
OPENAI_API_KEY=sk-proj-YOUR_KEY_HERE
OPENAI_MODEL=gpt-4.1-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

See the **LLM Configuration** section below for Azure / Anthropic / Ollama options.

### Step 3 — Install dependencies

```powershell
# Backend (run once)
cd backend
pip install -r requirements.txt

# Frontend (run once)
cd ..\frontend
npm install
```

### Step 4 — Start the application

**Option A — One click (recommended):**
```powershell
# From the project root
.\start.ps1
```
Opens two terminal windows. App is ready at http://localhost:8080

**Option B — Two terminals:**

Terminal 1 (Backend):
```powershell
cd backend
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
```

Terminal 2 (Frontend):
```powershell
cd frontend
npm run dev
```

### Step 5 — Verify it's running

| URL | What you should see |
|---|---|
| http://localhost:8080 | Main application UI |
| http://localhost:8000/health | `{"status":"healthy", ...}` |
| http://localhost:8000/docs | Swagger interactive API |

---

## How to Use

### Create a Project
1. Click **New Project** on the dashboard
2. Enter name, description, domain (e.g. Banking, Insurance)
3. Choose source: **Upload Files**, **Upload ZIP**, or **GitHub repo URL**
4. *(Optional)* Add supporting Word/PDF documents for extra context
5. Click **Create** — watch the ingestion log

When status shows **Ready**, the project is indexed.

### Generate Deliverables
1. Open project → **Deliverables** tab
2. Select model and toggle Quality Loop
3. Click **Generate** on any artifact type
4. Watch the 5 agents collaborate live in the workflow panel
5. Download as **Word**, **Markdown**, or **HTML**

### Use Agent Studio
1. Click **Agent Studio** button on the dashboard
2. Click **New Agent** — type what you want the agent to do
3. The AI designs a custom pipeline for your objective
4. Review and edit the pipeline, then save
5. Run the agent against any project

### Chat with Your Code
1. Open project → **Chat Assistant** tab
2. Ask anything: *"What does the batch settlement process do?"*
3. Get answers with source citations

### Add More Files (Append Mode)
1. Open project → **Overview** tab
2. Click **Add Files**
3. If a duplicate is detected, choose **Skip / Replace / Keep Both**

---

## Stopping the Application

```powershell
# Stop backend (port 8000)
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8000).OwningProcess -Force

# Stop frontend (port 8080)
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8080).OwningProcess -Force
```

Or just close the terminal windows.

---

## LLM Configuration

All settings in `backend/.env` — no code changes needed.

### OpenAI (default)
```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-proj-...
OPENAI_MODEL=gpt-4.1-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

### Azure OpenAI
```env
LLM_PROVIDER=azure
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://<resource>.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_VERSION=2024-02-01
```

### Anthropic Claude
```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-6
```

### Ollama (local / air-gapped)
```env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3
```

### Enterprise Gateway (LiteLLM-compatible)
```env
LLM_PROVIDER=custom
CUSTOM_LLM_BASE_URL=https://your-gateway/v1
CUSTOM_LLM_API_KEY=...
CUSTOM_LLM_MODEL=gpt-4o
```

---

## Upload Controls

Configure in `backend/.env`:

```env
# Restrict who can upload (blank = anyone can upload)
UPLOAD_TOKEN=your-secret-token

# Max file size
MAX_UPLOAD_SIZE_MB=50

# LLM quality gate (0 = disabled, 60 = reject low-quality docs)
UPLOAD_QUALITY_THRESHOLD=0
```

When `UPLOAD_TOKEN` is set, every upload request must include:
```
X-Upload-Token: your-secret-token
```

---

## Supported Languages & File Types

### Legacy Mainframe (dedicated parsers)
COBOL · IBM JCL · RPG/RPGLE · CL · PL/I · Tandem TAL/TACL · SAP ABAP

### Modern Languages
Python · Java · Kotlin · Scala · C# · VB.NET · F# · Go · Rust · C/C++ ·
Swift · Dart · Ruby · PHP · JavaScript · TypeScript · Vue · Svelte · Elixir · Haskell · R · Julia

### Web & Frontend
HTML · CSS · SCSS · SASS · LESS · XAML · Razor · JSX · TSX · Handlebars · Pug · Jinja

### Database & Query
SQL · PL/SQL · T-SQL · Oracle · HQL (Hive) · Apache Pig

### DevOps & Infrastructure
Terraform/HCL · Bicep · Dockerfile · Kubernetes (YAML) · Puppet · Ansible · Makefile · Bazel

### Documents
PDF · Word (.docx) · PowerPoint (.pptx) · RTF · Plain Text · Markdown · Meeting Transcripts

### Source Inputs
- Individual file upload (any mix of types)
- ZIP archive (extracted and walked recursively)
- GitHub repository URL (cloned with optional branch and token)
- Append to existing project (incremental, deduplication aware)

---

## Project Structure

```
ckfe/
├── backend/
│   ├── main.py                   # FastAPI entry point
│   ├── database.py               # SQLAlchemy models + migrations
│   ├── services.py               # Service singletons
│   ├── state.py                  # Shared runtime (SSE queues, executor)
│   ├── models.py                 # Pydantic request/response models
│   ├── models_agent_studio.py    # Agent Studio models
│   ├── llm_provider.py           # Pluggable LLM (OpenAI/Azure/Anthropic/Ollama)
│   ├── agent_service.py          # LangGraph 5-persona pipeline
│   ├── agent_studio_service.py   # Meta-LLM agent designer
│   ├── quality_loop_service.py   # Self-improving quality loop
│   ├── rag_service.py            # Hybrid RAG (FAISS + BM25)
│   ├── ingest.py                 # File ingestion pipeline
│   ├── upload_guard.py           # Token auth, size/type/duplicate/quality checks
│   ├── document_parser.py        # PDF / Word / text parsers
│   ├── document_preprocessor.py  # Header/footer/TOC removal before chunking
│   ├── code_analyzer.py          # AST parsing, GitHub clone, chunking (80+ langs)
│   ├── cobol_parser.py           # COBOL dedicated parser
│   ├── tandem_parser.py          # Tandem/TAL dedicated parser
│   ├── export_service.py         # Word / Markdown / HTML export
│   ├── insights_service.py       # Tech stack analytics
│   ├── tech_stack_service.py     # Language detection & colors
│   ├── diagram_service.py        # Architecture & ER diagram generation
│   ├── quality_service.py        # LLM-as-Judge scoring
│   ├── requirements.txt
│   ├── .env.example              # ← copy to .env and fill in keys
│   └── routers/
│       ├── projects.py           # Project CRUD, upload (with all guards)
│       ├── analyses.py           # Analysis lifecycle, SSE, feedback, versions
│       ├── agent_studio.py       # Agent Studio CRUD + run endpoints
│       ├── chat.py               # RAG chat
│       ├── insights.py           # Insights, diagrams, knowledge graph
│       ├── stats.py              # Dashboard stats
│       └── media.py              # Media serving
├── frontend/
│   └── src/
│       ├── App.tsx               # Routes (includes /agent-studio)
│       ├── lib/api.ts            # Typed API client
│       ├── pages/
│       │   └── AgentStudioPage.tsx
│       └── components/
│           ├── Dashboard.tsx
│           ├── agent-studio/
│           │   ├── AgentCreatorModal.tsx
│           │   ├── AgentCard.tsx
│           │   └── RunAgentModal.tsx
│           └── projects/detail/
│               ├── DeliverablesTab.tsx
│               ├── AgentRunsTab.tsx
│               ├── InsightsTab.tsx
│               ├── OverviewTab.tsx
│               ├── ChatTab.tsx
│               ├── AgentWorkflowPanel.tsx
│               └── VersionHistoryPanel.tsx
├── start.ps1                     # One-click start (Windows)
├── start-backend.ps1
├── start-frontend.ps1
├── CLAUDE.md                     # Architecture notes
└── README.md
```

---

## Troubleshooting

### Backend won't start
```powershell
pip install -r backend/requirements.txt
```

### Port already in use
```powershell
# Kill whatever is on port 8000
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8000).OwningProcess -Force
```

### OpenMP / FAISS conflict on Windows
Already handled — `KMP_DUPLICATE_LIB_OK=TRUE` is set in `main.py` and `.env`.

### Frontend can't reach backend
Check `frontend/vite.config.ts` — proxy must point to `http://localhost:8000`:
```ts
proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true } }
```

### npm install fails
```powershell
cd frontend
Remove-Item -Recurse -Force node_modules
npm install
```

### Database corrupted on restart
The DB is SQLite in `backend/ckfe.db`. If corrupted (hard shutdown during write):
```powershell
# Delete and restart — DB is recreated automatically (you lose project data)
Remove-Item backend/ckfe.db
# Then restart backend
```
For production use, switch to PostgreSQL (see LLM Configuration section).

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18 · TypeScript · Vite · Tailwind CSS · shadcn/ui |
| Backend | FastAPI · Python 3.9+ · SQLAlchemy · Uvicorn |
| AI Agents | LangGraph · LangChain · LangChain-OpenAI |
| RAG | FAISS · rank-bm25 · OpenAI Embeddings |
| LLM | OpenAI GPT-4.1 / GPT-4o · Azure OpenAI · Anthropic Claude · Ollama |
| Streaming | sse-starlette (Server-Sent Events) |
| Export | python-docx · markdown · html |
| Database | SQLite (default) / PostgreSQL / MySQL / SQL Server |
| Parsers | Custom COBOL · Tandem/TAL · pdfminer · python-docx · python-pptx |

---

*Code Knowledge Fabric Engine v4.0 · Patent Filed 154270-005*
*From legacy code to living knowledge*
