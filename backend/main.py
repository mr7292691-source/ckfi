"""
Core Knowledge Fabric Engine — FastAPI Backend
Multi-agent LangGraph pipeline, hybrid RAG, SSE streaming
"""

import os
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")  # Prevent OpenMP conflict crash with FAISS

from dotenv import load_dotenv
load_dotenv()

import logging
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from database import init_db, test_connection
from llm_provider import get_provider_info
from services import rag_service, agent_service  # noqa: F401 — eagerly initialise singletons

# Routers
from routers import analyses, chat, insights, media, projects, stats, agent_studio

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Ensure upload / media directories exist ───────────────────────────────────
Path("uploads").mkdir(exist_ok=True)
Path("media").mkdir(exist_ok=True)

# ── FastAPI application ───────────────────────────────────────────────────────
app = FastAPI(
    title="Core Knowledge Fabric Engine API",
    description="AI-powered legacy application modernization platform with multi-agent LangGraph pipeline",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to your frontend domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded media files as static assets
app.mount("/media", StaticFiles(directory="media"), name="media")

# ── Register routers ──────────────────────────────────────────────────────────
app.include_router(stats.router,         tags=["Stats"])
app.include_router(projects.router,      tags=["Projects"])
app.include_router(chat.router,          tags=["Chat"])
app.include_router(analyses.router,      tags=["Analyses"])
app.include_router(insights.router,      tags=["Insights"])
app.include_router(media.router,         tags=["Media"])
app.include_router(agent_studio.router,  tags=["Agent Studio"])


# ── Root & health ─────────────────────────────────────────────────────────────

@app.get("/", tags=["System"])
async def root():
    """API information"""
    return {
        "name": "Core Knowledge Fabric Engine API",
        "version": "3.0.0",
        "status": "operational",
        "features": [
            "Multi-source ingestion (ZIP, Files, GitHub)",
            "LangGraph 5-persona multi-agent pipeline",
            "BM25 + Semantic hybrid retrieval",
            "Dynamic K retrieval",
            "LLM-as-Judge quality scoring",
            "SME feedback loop",
            "SSE agent event streaming",
            "Knowledge graph visualization",
            "Document exports (Word, Markdown, HTML)",
        ],
    }


@app.get("/health", tags=["System"])
async def health_check():
    """Health check with service status"""
    db_ok = test_connection()
    provider = get_provider_info()
    return {
        "status": "healthy" if db_ok else "degraded",
        "timestamp": datetime.utcnow().isoformat(),
        "llm_provider": provider,
        "services": {
            "database": "ok" if db_ok else "error",
            "code_analyzer": "ok",
            "rag_service": "ok" if rag_service else "error",
            "agent_service": "ok" if agent_service else "error",
            "quality_service": "ok",
            "diagram_service": "ok",
            "insights_service": "ok",
            "export_service": "ok",
        },
    }


# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup_event():
    init_db()
    # Any analysis still marked in-progress from a previous run can never complete —
    # the background threads died with the process.  Mark them failed immediately so
    # the UI regenerate button is not permanently disabled.
    try:
        from database import get_session, AnalysisResult
        _db = get_session()
        stale = _db.query(AnalysisResult).filter(AnalysisResult.status == "in-progress").all()
        if stale:
            for a in stale:
                a.status = "failed"
                a.error_message = "Interrupted by server restart"
            _db.commit()
            logger.info(f"Startup: marked {len(stale)} stale in-progress analyses as failed")
        _db.close()
    except Exception as e:
        logger.warning(f"Startup cleanup error (non-fatal): {e}")
    # Seed built-in agent templates (idempotent — safe on every restart)
    try:
        from services import agent_studio_service
        from database import get_session
        _seed_db = get_session()
        agent_studio_service.seed_templates(_seed_db)
        _seed_db.close()
    except Exception as e:
        logger.warning(f"Agent Studio template seeding (non-fatal): {e}")

    # Seed built-in agent tools into the tool registry table (idempotent)
    try:
        from agent_tools import registry as agent_tool_registry
        from database import get_session
        _tool_db = get_session()
        agent_tool_registry.seed_db(_tool_db)
        _tool_db.close()
    except Exception as e:
        logger.warning(f"Agent tool seeding (non-fatal): {e}")

    logger.info("Core Knowledge Fabric Engine API started successfully")


# ── Dev entry-point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    print(
        f"\n  Core Knowledge Fabric Engine API v3.0.0\n"
        f"  Server:   http://{host}:{port}\n"
        f"  API Docs: http://{host}:{port}/docs\n"
        f"  Health:   http://{host}:{port}/health\n"
        "  Features: LangGraph Multi-Agent | LLM Judge | BM25+Semantic RAG | SSE\n"
    )
    uvicorn.run(app, host=host, port=port)
