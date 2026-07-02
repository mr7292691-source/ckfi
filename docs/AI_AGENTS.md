# Custom AI Agents Module

Production design + reference for the **AI Agents** feature (Agent Studio) —
create, manage, and execute custom AI agents, GitHub-Copilot-Agents / Copilot-Studio
/ CrewAI style, integrated into the Core Knowledge Fabric Engine.

This module **extends the existing Agent Studio** rather than duplicating it. It
reuses the LLM provider abstraction, the RAG framework, document parsing, export,
and the multi-persona pipeline. The pieces added by this feature are:

| Concern | Module |
|---|---|
| Unified execution engine | `backend/agent_execution_service.py` |
| Per-agent vector knowledge base | `backend/agent_kb_service.py` |
| Tool-calling framework (registry) | `backend/agent_tools.py` |
| Security (RBAC / audit / prompt-injection / validation) | `backend/agent_security.py` |
| Standalone chat UI | `frontend/src/components/agent-studio/AgentChatModal.tsx` |

---

## 1. Architecture

```mermaid
flowchart TD
    subgraph UI[Frontend · React]
        Page[AgentStudioPage]
        Creator[AgentCreatorModal]
        Chat[AgentChatModal · standalone]
        Run[RunAgentModal · pipeline]
    end

    subgraph API[FastAPI · routers/agent_studio.py]
        CRUD[agents CRUD · clone · enable/disable]
        EXEC[agents/:id/execute · unified]
        DOCS[agents/:id/documents · upload+embed]
        HIST[agents/:id/history]
        TOOLS[tools]
    end

    subgraph SEC[agent_security.py]
        RBAC[RBAC + ownership]
        AUD[Audit log]
        INJ[Prompt-injection guard]
        VAL[Input validation]
    end

    subgraph ENGINE[agent_execution_service.py]
        STD[Standalone strategy]
        PIPE[Pipeline strategy → existing run]
        LOOP[Tool-calling loop]
    end

    subgraph KB[agent_kb_service.py]
        VS{Vector store}
        FAISS[FAISS · default]
        CHROMA[ChromaDB]
        AZ[Azure AI Search]
    end

    REG[(Tool Registry\nagent_tools.py)]
    LLM[[llm_provider.get_llm]]
    DB[(SQLite/Postgres/…)]

    Page --> CRUD
    Chat --> EXEC
    Run --> EXEC
    Creator --> CRUD
    DOCS --> KB

    CRUD --> SEC
    EXEC --> SEC
    EXEC --> ENGINE
    ENGINE --> STD --> LOOP
    ENGINE --> PIPE
    LOOP --> REG
    LOOP --> LLM
    STD --> KB
    VS --> FAISS & CHROMA & AZ
    KB --> LLM
    SEC --> DB
    ENGINE --> DB
    CRUD --> DB
```

### Execution flow (standalone)

```
User Query
   ↓  guard_user_query()  ── prompt-injection + validation
Selected Agent (RBAC + ownership checked)
   ↓
Load Agent system_prompt  +  INJECTION_DEFENSE_PREAMBLE
   ↓
Load Knowledge Base       ── agent_kb_service.retrieve()  (+ optional project RAG)
   ↓  sanitize_kb_content()  ── defang indirect injection
Tool-calling loop         ── registry.openai_tools(allowed) → bind_tools → execute (gated)
   ↓
Invoke LLM                ── llm_provider.get_llm()
   ↓
Return Response           ── recorded in agent_execution_history
```

### Two strategies, one endpoint ("unified")

`POST /agents/{id}/execute` selects a strategy by `mode`:

- **`standalone`** (default) — synchronous; the lightweight query→response path
  above. Grounded in the agent's *own* uploaded knowledge base (and the project
  RAG index when a `project_id` is supplied).
- **`pipeline`** — delegates to the existing heavy multi-persona project pipeline
  (`run_custom_agent`); returns an `analysis_id` to poll/stream via SSE.

---

## 2. Database schema

New / changed tables (SQLAlchemy models in `backend/database.py`; auto-created and
migrated by `init_db()` / `run_migrations()`).

```mermaid
erDiagram
    custom_agents ||--o{ agent_documents : has
    custom_agents ||--o{ agent_runs : has
    custom_agents ||--o{ agent_execution_history : has
    agent_runs }o--|| analysis_results : links

    custom_agents {
        string  id PK
        string  name
        text    objective
        text    system_prompt
        json    sections
        json    allowed_tools
        string  model
        float   temperature
        int     max_tokens
        string  status        "active | disabled"
        string  created_by    "owner (RBAC)"
        bool    is_template
        bool    is_shared
    }
    agent_documents {
        string  id PK
        string  custom_agent_id FK
        string  file_name
        int     chunk_count    "NEW"
        string  index_status   "NEW: pending|indexed|failed"
        string  vector_store   "NEW: faiss|chroma|azure_search"
    }
    agent_execution_history {
        string  id PK
        string  custom_agent_id FK
        string  user_id
        string  mode           "standalone | pipeline"
        text    query
        text    response
        string  status
        json    tools_used
        json    sources
        int     token_count
        float   cost
        int     latency_ms
    }
    agent_audit_log {
        string  id PK
        string  user_id
        string  user_role
        string  action         "create|update|delete|execute|upload|clone"
        string  resource_type
        string  resource_id
        json    detail
    }
    agent_tools {
        string  name PK
        text    description
        json    input_schema
    }
```

`agent_execution_history` is the spec's **agent_execution_history** table;
`custom_agents`, `agent_documents`, `agent_tools` map to **agents**,
**agent_documents**, **agent_tools**.

---

## 3. API contracts

All write/execute endpoints accept identity headers (swap for real JWT/session
auth by changing `agent_security.get_current_user`):

```
X-User-Id:   <user identifier>     (default: anonymous)
X-User-Role: viewer | editor | admin   (default: AGENT_DEFAULT_ROLE)
```

| Method | Path | Min role | Notes |
|---|---|---|---|
| `POST` | `/api/agent-studio/agents` | editor | Create. Validated; `created_by`=caller |
| `GET` | `/api/agent-studio/agents` | — | List (templates + owned/shared) |
| `GET` | `/api/agent-studio/agents/{id}` | read access | Get one |
| `PUT` | `/api/agent-studio/agents/{id}` | owner/admin | Update (templates locked) |
| `DELETE` | `/api/agent-studio/agents/{id}` | owner/admin | Delete + KB teardown |
| `POST` | `/api/agent-studio/agents/{id}/duplicate` | editor | Clone (incl. templates) |
| `POST` | `/api/agent-studio/agents/{id}/execute` | execute access | **Unified execution** |
| `POST` | `/api/agent-studio/agents/{id}/run` | execute access | Pipeline run (legacy) |
| `GET` | `/api/agent-studio/agents/{id}/history` | read access | Standalone history |
| `POST` | `/api/agent-studio/agents/{id}/documents` | write access | Upload + embed KB doc |
| `GET` | `/api/agent-studio/agents/{id}/documents` | — | List KB docs |
| `DELETE` | `/api/agent-studio/agents/{id}/documents/{docId}` | write access | Delete KB doc |
| `GET` | `/api/agent-studio/tools` | — | List registered tools |

### Execute request / response

```jsonc
// POST /api/agent-studio/agents/{id}/execute
{
  "query": "Summarise the security risks in the uploaded report",
  "mode": "standalone",            // or "pipeline" (requires project_id)
  "project_id": null,              // optional grounding
  "model": null,                   // overrides agent default
  "allowed_tools": null,           // overrides agent default
  "kb_k": 5
}
```
```jsonc
// 200 OK — standalone
{
  "execution_id": "…", "agent_id": "…", "mode": "standalone",
  "status": "complete",
  "response": "…markdown answer…",
  "sources": [{ "source": "report.pdf", "type": "knowledge_base", "score": 0.82 }],
  "tools_used": [{ "name": "generate_report", "ok": true }],
  "token_count": 1234, "cost": 0.0042, "latency_ms": 1830, "model": "gpt-4.1"
}
// 200 OK — pipeline → { "mode":"pipeline", "status":"in-progress", "analysis_id":"…" }
```

---

## 4. Tool-calling framework

Tools self-register via the `@registry.tool(...)` decorator (`agent_tools.py`).
An agent may only invoke tools listed in its `allowed_tools` — enforced in
`ToolRegistry.execute`. Built-in reference tools:

| Tool | Requires project | Purpose |
|---|---|---|
| `search_code` | yes | Hybrid RAG over project source |
| `search_logs` | yes | RAG over project docs/logs |
| `query_database` | no | Read-only schema introspection (list/describe) |
| `generate_report` | no | Render structured markdown |
| `create_work_item` | no | Stub follow-up item (wire to Jira/Boards) |

Add a tool:

```python
from agent_tools import registry, ToolContext

@registry.tool(
    name="my_tool",
    description="What it does (the LLM reads this).",
    parameters={"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]},
)
def _my_tool(args: dict, ctx: ToolContext):
    return {"answer": args["q"][::-1]}
```

Tools are seeded into `agent_tools` on startup so the UI can list them.

---

## 5. Knowledge base & vector-store abstraction

`AGENT_VECTOR_STORE` selects the backend (all share `get_embedding_model()`):

| Value | Backend | Extra dependency |
|---|---|---|
| `faiss` *(default)* | per-agent on-disk FAISS under `agent_kb/{agent_id}` | none |
| `chroma` | ChromaDB collection per agent | `chromadb` |
| `azure_search` | Azure AI Search (filtered by `agent_id`) | `azure-search-documents` |

Upload pipeline: `parse_document_bytes` (PDF/DOCX/PPTX/RTF/TXT/MD, reused) →
chunks → `store.add_chunks` → embeddings persisted. Retrieval returns the top-k
chunks as grounding context, sanitised against indirect prompt injection.

---

## 6. Security

- **RBAC** — `viewer < editor < admin`; enforced via `require_role` and
  `check_agent_access` (ownership + sharing + template locks).
- **Audit log** — every create/update/delete/execute/upload/clone is appended to
  `agent_audit_log` (never throws).
- **Prompt-injection** — `guard_user_query` blocks injection signatures in the
  user query (HTTP 422); `sanitize_kb_content` defangs indirect injection in
  retrieved documents; `INJECTION_DEFENSE_PREAMBLE` hardens the system prompt.
- **Agent guardrails (anti-misuse)** — every standalone execution applies two
  layers so an agent can't be pushed off-purpose or into unsafe territory:
  - **Scope boundary** — `build_guardrail_preamble` injects a per-agent
    `## OPERATING GUARDRAILS` block (derived from the agent's name + objective)
    instructing it to answer only within its purpose + provided context, decline
    off-topic/personal requests, refuse harmful/illegal/hateful content, and never
    reveal or change its instructions or adopt a new persona.
  - **Content safety** — `check_content_safety` is a narrow, high-confidence
    pre-LLM block for clearly dangerous intent (WMD, direct violence, child
    safety, self-harm, illicit-drug synthesis). It returns a graceful refusal
    (`status="blocked"`, rendered with a shield in chat) — it does **not** call the
    LLM. Deliberately conservative so legitimate security/DevOps agents
    (e.g. "find the SQL injection") are not hampered.
- **Input validation** — `validate_agent_config` bounds name/temperature/
  max_tokens/status and request models enforce length limits.

Config:

```bash
AGENT_DEFAULT_ROLE=admin          # role when no header (set to viewer in prod)
AGENT_BLOCK_INJECTION=true        # 422 on detected injection vs. log-only
AGENT_ENABLE_GUARDRAILS=true      # inject per-agent scope boundary into the prompt
AGENT_SAFETY_BLOCK=true           # pre-LLM block of clearly harmful requests
AGENT_MAX_QUERY_CHARS=8000
AGENT_VECTOR_STORE=faiss          # faiss | chroma | azure_search
AGENT_KB_DIR=agent_kb
```

---

## 7. Multi-agent extensibility

The dynamic pipeline (`pipeline_steps`) already supports Manager → worker chains
(Code / Test / Documentation agents). The standalone engine shares one
`ToolRegistry`, so a future orchestrator can compose agents by having a manager
agent call worker agents as tools — no schema changes required.

---

## 8. Tests

```bash
cd backend
python -m pytest tests/ -q
```

Covers security (RBAC/ownership/injection/validation), the tool registry +
gating, the KB abstraction + parsing, the execution engine + tool loop (fake
LLM), and the REST API end-to-end (RBAC, CRUD, execute, history) — fully offline.
