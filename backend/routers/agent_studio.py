"""Agent Studio router — CRUD for custom agents + run endpoint."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from starlette.datastructures import UploadFile as StarletteUploadFile

from database import (
    AgentDocument, AgentExecution, AgentRun, AgentTool, AnalysisResult,
    CustomAgent, DocumentChunk, KnowledgeBase, Project, get_db,
)
from models import AnalysisResponse
from models_agent_studio import (
    AgentDocumentResponse, AgentExecuteRequest, AgentExecuteResponse,
    AgentExecutionResponse, AgentExportRequest, AgentRunResponse, AgentToolResponse,
    CustomAgentCreate, CustomAgentDraft, CustomAgentResponse,
    CustomAgentUpdate, GenerateAgentRequest, CustomAgentRunRequest,
)
from agent_security import (
    CurrentUser, audit_log, check_agent_access, get_current_user,
    guard_user_query, require_role, validate_agent_config,
)
from agent_execution_service import ExecutionResult, record_execution
from services import (
    agent_execution_service, agent_kb_service, agent_studio_service,
    export_service, quality_loop_service,
)
from services import agent_service as _agent_service
from services import quality_service as _quality_service
from state import analysis_progress, executor, generation_semaphore, sse_queues

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Helpers ────────────────────────────────────────────────────────────────────

def _agent_to_response(agent: CustomAgent) -> CustomAgentResponse:
    return CustomAgentResponse(
        id=agent.id,
        name=agent.name,
        description=agent.description,
        objective=agent.objective,
        is_template=bool(agent.is_template),
        is_shared=bool(agent.is_shared),
        system_prompt=agent.system_prompt or "",
        sections=agent.sections if isinstance(agent.sections, list) else (json.loads(agent.sections) if agent.sections else []),
        specialist_prompt=agent.specialist_prompt or "",
        judge_criteria=agent.judge_criteria,
        rag_keywords=agent.rag_keywords if isinstance(agent.rag_keywords, list) else (json.loads(agent.rag_keywords) if agent.rag_keywords else []),
        rag_strategy=agent.rag_strategy or "hybrid",
        pipeline_shape=agent.pipeline_shape or "dynamic",
        pipeline_steps=agent.pipeline_steps if isinstance(agent.pipeline_steps, list) else (json.loads(agent.pipeline_steps) if agent.pipeline_steps else []),
        allowed_tools=agent.allowed_tools if hasattr(agent, "allowed_tools") and isinstance(agent.allowed_tools, list) else (json.loads(agent.allowed_tools) if getattr(agent, "allowed_tools", None) else []),
        model=agent.model or "gpt-4.1",
        temperature=getattr(agent, "temperature", 0.2) or 0.2,
        max_tokens=getattr(agent, "max_tokens", 4000) or 4000,
        status=getattr(agent, "status", "active") or "active",
        model_used_for_generation=agent.model_used_for_generation,
        created_at=agent.created_at or datetime.utcnow(),
        updated_at=agent.updated_at or datetime.utcnow(),
    )


# ── Generate agent prompt (meta-LLM call, not saved) ──────────────────────────

@router.post("/api/agent-studio/agents/generate", response_model=CustomAgentDraft)
async def generate_agent_prompt(body: GenerateAgentRequest):
    """
    Call the meta-LLM to generate a world-class agent definition from a
    plain-English objective. Returns a draft for user review — NOT saved yet.
    """
    if not body.objective or len(body.objective.strip()) < 10:
        raise HTTPException(status_code=400, detail="Objective must be at least 10 characters")

    try:
        data = agent_studio_service.generate_agent_definition(
            objective=body.objective.strip(),
            model=body.model,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Agent generation error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Agent generation failed: {str(e)}")

    return CustomAgentDraft(
        agent_name=data.get("agent_name", ""),
        agent_description=data.get("agent_description", ""),
        system_prompt=data.get("system_prompt", ""),
        sections=data.get("sections", []),
        specialist_prompt=data.get("specialist_prompt", ""),
        judge_criteria=data.get("judge_criteria", ""),
        rag_keywords=data.get("rag_keywords", []),
        rag_strategy=data.get("rag_strategy", "hybrid"),
        pipeline_shape=data.get("pipeline_shape", "dynamic"),
        pipeline_steps=data.get("pipeline_agents", []),
        generation_model=body.model,
        objective=body.objective.strip(),
    )


# ── Built-in templates ─────────────────────────────────────────────────────────

@router.get("/api/agent-studio/templates", response_model=List[CustomAgentResponse])
async def list_templates():
    """Return the 7 built-in template agents."""
    db = next(get_db())
    agents = db.query(CustomAgent).filter(CustomAgent.is_template == True).order_by(CustomAgent.created_at).all()
    db.close()
    return [_agent_to_response(a) for a in agents]


# ── Agent CRUD ─────────────────────────────────────────────────────────────────

@router.post("/api/agent-studio/agents", response_model=CustomAgentResponse)
async def create_agent(body: CustomAgentCreate, user: CurrentUser = Depends(require_role("editor"))):
    """Save a new custom agent to the library."""
    validate_agent_config(
        name=body.name, temperature=body.temperature, max_tokens=body.max_tokens,
        status=body.status, system_prompt=body.system_prompt,
    )
    db = next(get_db())
    agent = CustomAgent(
        id=str(uuid.uuid4()),
        name=body.name.strip(),
        description=body.description,
        objective=body.objective.strip(),
        is_template=False,
        is_shared=body.is_shared,
        created_by=user.user_id,
        system_prompt=body.system_prompt,
        sections=body.sections,
        specialist_prompt=body.specialist_prompt or "",
        judge_criteria=body.judge_criteria,
        rag_keywords=body.rag_keywords or [],
        rag_strategy=body.rag_strategy or "hybrid",
        pipeline_shape=body.pipeline_shape or "dynamic",
        pipeline_steps=body.pipeline_steps or [],
        allowed_tools=body.allowed_tools or [],
        model=body.model or "gpt-4.1",
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        status=body.status or "active",
        model_used_for_generation=None,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    result = _agent_to_response(agent)
    audit_log(db, user, "create", "agent", agent.id, {"name": agent.name})
    db.close()
    return result


@router.get("/api/agent-studio/agents", response_model=List[CustomAgentResponse])
async def list_agents(
    include_templates: bool = Query(True),
    shared_only: bool = Query(False),
):
    """List all agents — user-created + optionally templates."""
    db = next(get_db())
    q = db.query(CustomAgent)
    if not include_templates:
        q = q.filter(CustomAgent.is_template == False)
    if shared_only:
        q = q.filter(CustomAgent.is_shared == True)
    agents = q.order_by(CustomAgent.is_template.desc(), CustomAgent.created_at.desc()).all()
    db.close()
    return [_agent_to_response(a) for a in agents]


@router.get("/api/agent-studio/agents/{agent_id}/documents", response_model=List[AgentDocumentResponse])
async def list_agent_documents(agent_id: str):
    db = next(get_db())
    documents = db.query(AgentDocument).filter(AgentDocument.custom_agent_id == agent_id).order_by(AgentDocument.created_at.desc()).all()
    db.close()
    return [AgentDocumentResponse(
        id=d.id,
        custom_agent_id=d.custom_agent_id,
        project_id=d.project_id,
        file_name=d.file_name,
        file_type=d.file_type,
        metadata=d.metadata_,
        chunk_count=getattr(d, "chunk_count", 0) or 0,
        index_status=getattr(d, "index_status", "pending") or "pending",
        created_at=d.created_at or datetime.utcnow(),
    ) for d in documents]


@router.post("/api/agent-studio/agents/{agent_id}/documents", response_model=AgentDocumentResponse)
async def upload_agent_document(agent_id: str, request: Request, user: CurrentUser = Depends(get_current_user)):
    """Upload a knowledge document (PDF/DOCX/TXT/MD/PPTX/RTF), parse it, and embed
    its chunks into the agent's private vector knowledge base."""
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "write")

    form = await request.form()
    upload = form.get("file")
    project_id = form.get("project_id")
    if not upload or not isinstance(upload, StarletteUploadFile):
        db.close()
        raise HTTPException(status_code=400, detail="File upload is required")

    raw_bytes = await upload.read()
    # Keep a best-effort text copy for display/fallback; embedding uses the parser
    content_text = raw_bytes.decode("utf-8", errors="ignore")

    doc_id = str(uuid.uuid4())
    document = AgentDocument(
        id=doc_id,
        custom_agent_id=agent_id,
        project_id=project_id,
        file_name=upload.filename,
        file_type=upload.content_type,
        content=content_text,
        metadata_={},
        chunk_count=0,
        index_status="pending",
        vector_store=agent_kb_service.backend,
        created_at=datetime.utcnow(),
    )
    db.add(document)
    db.commit()

    # Parse → chunk → embed into the agent's vector store (blocking I/O off the loop)
    chunk_count, status = 0, "indexed"
    try:
        loop = asyncio.get_running_loop()
        chunk_count = await loop.run_in_executor(
            None, agent_kb_service.ingest_document, agent_id, raw_bytes, upload.filename, doc_id
        )
        if chunk_count == 0:
            logger.warning(f"Agent KB: 0 chunks produced for {upload.filename} (doc {doc_id}) — file may be image-only or empty")
            status = "failed"
    except Exception as e:
        logger.error(f"Agent KB embedding failed for doc {doc_id} ({upload.filename}): {e}", exc_info=True)
        status = "failed"

    document.chunk_count = chunk_count
    document.index_status = status
    db.commit()
    db.refresh(document)
    audit_log(db, user, "upload", "document", doc_id, {"agent_id": agent_id, "file": upload.filename, "chunks": chunk_count})
    result = AgentDocumentResponse(
        id=document.id,
        custom_agent_id=document.custom_agent_id,
        project_id=document.project_id,
        file_name=document.file_name,
        file_type=document.file_type,
        metadata=document.metadata_,
        chunk_count=document.chunk_count,
        index_status=document.index_status,
        created_at=document.created_at or datetime.utcnow(),
    )
    db.close()
    return result


@router.delete("/api/agent-studio/agents/{agent_id}/documents/{document_id}")
async def delete_agent_document(agent_id: str, document_id: str, user: CurrentUser = Depends(get_current_user)):
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "write")
    doc = db.query(AgentDocument).filter(
        AgentDocument.id == document_id, AgentDocument.custom_agent_id == agent_id
    ).first()
    if not doc:
        db.close()
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(doc)
    db.commit()
    audit_log(db, user, "delete", "document", document_id, {"agent_id": agent_id})
    db.close()
    # Note: per-document vector deletion is store-dependent; the agent KB is fully
    # rebuilt/cleared on agent delete. Remaining docs stay searchable.
    return {"message": "Document deleted"}


@router.get("/api/agent-studio/tools", response_model=List[AgentToolResponse])
async def list_agent_tools():
    db = next(get_db())
    tools = db.query(AgentTool).order_by(AgentTool.name).all()
    db.close()
    return [AgentToolResponse(
        name=t.name,
        description=t.description,
        input_schema=t.input_schema,
        created_at=t.created_at or datetime.utcnow(),
    ) for t in tools]


@router.get("/api/agent-studio/tools/{tool_name}", response_model=AgentToolResponse)
async def get_agent_tool(tool_name: str):
    db = next(get_db())
    tool = db.query(AgentTool).filter(AgentTool.name == tool_name).first()
    db.close()
    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    return AgentToolResponse(
        name=tool.name,
        description=tool.description,
        input_schema=tool.input_schema,
        created_at=tool.created_at or datetime.utcnow(),
    )


@router.get("/api/agent-studio/agents/{agent_id}", response_model=CustomAgentResponse)
async def get_agent(agent_id: str, user: CurrentUser = Depends(get_current_user)):
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "read")
    result = _agent_to_response(agent)
    db.close()
    return result


@router.put("/api/agent-studio/agents/{agent_id}", response_model=CustomAgentResponse)
async def update_agent(agent_id: str, body: CustomAgentUpdate, user: CurrentUser = Depends(get_current_user)):
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "write")  # ownership + template guard
    validate_agent_config(
        name=body.name, temperature=body.temperature, max_tokens=body.max_tokens,
        status=body.status, system_prompt=body.system_prompt,
    )

    for field, value in body.model_dump(exclude_none=True).items():
        setattr(agent, field, value)
    agent.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(agent)
    result = _agent_to_response(agent)
    audit_log(db, user, "update", "agent", agent_id, {"fields": list(body.model_dump(exclude_none=True).keys())})
    db.close()
    return result


@router.delete("/api/agent-studio/agents/{agent_id}")
async def delete_agent(agent_id: str, user: CurrentUser = Depends(get_current_user)):
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "delete")  # ownership + template guard
    db.delete(agent)
    db.commit()
    audit_log(db, user, "delete", "agent", agent_id, {"name": agent.name})
    db.close()
    # Tear down the agent's private vector knowledge base
    try:
        agent_kb_service.delete_agent(agent_id)
    except Exception as e:
        logger.warning(f"Agent KB cleanup failed for {agent_id}: {e}")
    return {"message": "Agent deleted"}


@router.post("/api/agent-studio/agents/{agent_id}/duplicate", response_model=CustomAgentResponse)
async def duplicate_agent(agent_id: str, user: CurrentUser = Depends(require_role("editor"))):
    """Create an editable copy of any agent (including templates)."""
    db = next(get_db())
    source = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not source:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(source, user, "read")

    copy = CustomAgent(
        id=str(uuid.uuid4()),
        name=f"{source.name} (Copy)",
        description=source.description,
        objective=source.objective,
        is_template=False,
        is_shared=False,
        created_by=user.user_id,
        system_prompt=source.system_prompt,
        sections=source.sections,
        specialist_prompt=source.specialist_prompt,
        judge_criteria=source.judge_criteria,
        rag_keywords=source.rag_keywords,
        rag_strategy=source.rag_strategy,
        pipeline_shape=source.pipeline_shape or "dynamic",
        pipeline_steps=source.pipeline_steps,
        allowed_tools=getattr(source, "allowed_tools", []) or [],
        model=source.model or "gpt-4.1",
        temperature=getattr(source, "temperature", 0.2) or 0.2,
        max_tokens=getattr(source, "max_tokens", 4000) or 4000,
        status=getattr(source, "status", "active") or "active",
        model_used_for_generation=source.model_used_for_generation,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    result = _agent_to_response(copy)
    audit_log(db, user, "clone", "agent", copy.id, {"source": agent_id})
    db.close()
    return result


# ── Run a custom agent against a project ──────────────────────────────────────

@router.post("/api/agent-studio/agents/{agent_id}/run", response_model=AnalysisResponse)
async def run_custom_agent(
    agent_id: str,
    body: CustomAgentRunRequest,
    user: CurrentUser = Depends(get_current_user),
):
    """
    Launch a custom agent run against an indexed project.
    Reuses the full existing pipeline: RAG → 5-persona agents → quality loop → SSE.
    Returns an analysis_id immediately; client polls or streams for progress.
    """
    db = next(get_db())

    # Load agent
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "execute")
    if getattr(agent, "status", "active") == "disabled":
        db.close()
        raise HTTPException(status_code=400, detail="Agent is disabled.")

    # Load project
    project = db.query(Project).filter(Project.id == body.project_id).first()
    if not project:
        db.close()
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != "ready":
        db.close()
        raise HTTPException(status_code=400, detail=f"Project is not ready. Status: {project.status}")

    # Create AnalysisResult row — same shape as existing runs
    analysis_id = str(uuid.uuid4())
    analysis_type = f"custom::{agent_id}"
    model          = body.model or agent.model or "gpt-4.1"
    temperature    = body.temperature if body.temperature is not None else getattr(agent, "temperature", 0.2) or 0.2
    max_tokens     = body.max_tokens if body.max_tokens is not None else getattr(agent, "max_tokens", 4000) or 4000
    allowed_tools  = body.allowed_tools if body.allowed_tools is not None else (agent.allowed_tools if getattr(agent, "allowed_tools", None) else [])
    options        = dict(body.options or {})
    options.update({
        "temperature": temperature,
        "max_tokens": max_tokens,
        "allowed_tools": allowed_tools,
    })

    analysis = AnalysisResult(
        id=analysis_id,
        project_id=body.project_id,
        analysis_type=analysis_type,
        model=model,
        status="in-progress",
        result=None,
        token_count=None,
        cost=None,
        quality_score=None,
        error_message=None,
        created_at=datetime.utcnow(),
    )
    db.add(analysis)

    # Create AgentRun link row
    agent_run = AgentRun(
        id=str(uuid.uuid4()),
        custom_agent_id=agent_id,
        analysis_id=analysis_id,
        project_id=body.project_id,
        status="in-progress",
        created_at=datetime.utcnow(),
    )
    db.add(agent_run)
    db.commit()

    # Capture data for background thread (avoid DetachedInstanceError)
    project_name   = project.name
    project_domain = project.domain
    project_id_cap = body.project_id
    agent_sections          = agent.sections if isinstance(agent.sections, list) else (json.loads(agent.sections) if agent.sections else [])
    agent_specialist_prompt = agent.specialist_prompt or ""
    agent_judge_criteria    = agent.judge_criteria
    agent_rag_keywords      = agent.rag_keywords if isinstance(agent.rag_keywords, list) else (json.loads(agent.rag_keywords) if agent.rag_keywords else [])
    agent_name_cap          = agent.name
    agent_pipeline_shape    = agent.pipeline_shape or "dynamic"
    agent_pipeline_steps    = agent.pipeline_steps if isinstance(agent.pipeline_steps, list) else (json.loads(agent.pipeline_steps) if agent.pipeline_steps else [])
    agent_run_id            = agent_run.id
    db.close()

    # SSE queue + progress tracking — same keys as analyses.py
    sse_queues[analysis_id] = asyncio.Queue()
    analysis_progress[analysis_id] = {
        "status": "in-progress",
        "current_step": 0,
        "total_steps": 5,
        "current_section": "initializing",
        "completed_sections": [],
        "percent_complete": 0.0,
        "message": f"Starting {agent_name_cap}…",
        "eta_seconds": None,
        "agents": [],
        "running_tokens": 0,
        "running_cost": 0.0,
    }

    _main_loop = asyncio.get_event_loop()

    def agent_event_callback(event: Dict[str, Any]):
        agent_key  = event.get("agent_key", "")
        status     = event.get("status", "")
        event_type = event.get("type", "agent_event")
        prog = analysis_progress[analysis_id]

        if status in ("section_thinking", "section_complete"):
            sec_step  = event.get("section_step", 0)
            sec_total = event.get("section_total", 1)
            if sec_total and prog.get("total_steps", 5) == 5:
                prog["total_steps"] = sec_total
            prog.update({
                "current_step": sec_step,
                "current_section": event.get("section", "document_writer"),
                "percent_complete": round((sec_step / max(sec_total, 1)) * 100, 1),
                "message": event.get("message", ""),
                "running_tokens": event.get("running_tokens", prog.get("running_tokens", 0)),
                "running_cost": event.get("running_cost", prog.get("running_cost", 0.0)),
            })
        else:
            step_map = {
                "business_analyst": 1, "technical_architect": 2,
                "domain_specialist": 3, "document_writer": 4, "llm_judge": 5,
            }
            step = step_map.get(agent_key, prog["current_step"])
            completed = prog["completed_sections"]
            if status == "complete" and agent_key and agent_key not in completed:
                completed = completed + [event.get("agent", agent_key)]
            prog.update({
                "current_step": step,
                "current_section": agent_key or "processing",
                "completed_sections": completed,
                "percent_complete": round((step / max(prog.get("total_steps", 5), 1)) * 100, 1),
                "message": event.get("message", ""),
                "running_tokens": event.get("running_tokens", prog.get("running_tokens", 0)),
                "running_cost": event.get("running_cost", prog.get("running_cost", 0.0)),
            })

        if event_type == "complete":
            prog.update({"status": "complete", "percent_complete": 100.0, "message": "Analysis complete!", "eta_seconds": 0})
        elif event_type == "error":
            prog.update({"status": "failed", "message": event.get("message", "Error")})

        try:
            if _main_loop.is_running():
                _main_loop.call_soon_threadsafe(sse_queues[analysis_id].put_nowait, event)
        except Exception:
            pass

    def process_custom_agent_sync():
        generation_semaphore.acquire()
        logger.info(f"[AGENT STUDIO] Starting custom agent run analysis_id={analysis_id}, agent={agent_name_cap}")
        from database import get_session
        thread_db = get_session()

        try:
            thread_analysis = thread_db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
            if not thread_analysis:
                logger.error(f"[AGENT STUDIO] Analysis {analysis_id} not found in DB")
                return

            # Load chunks
            all_chunks = thread_db.query(DocumentChunk).filter(
                DocumentChunk.project_id == project_id_cap
            ).all()

            # Optional RAG keyword pre-filter
            if agent_rag_keywords:
                keywords = [kw.lower() for kw in agent_rag_keywords]
                filtered = [
                    c for c in all_chunks
                    if any(kw in (c.content or "").lower() for kw in keywords)
                ]
                chunks_to_use = filtered if len(filtered) >= 20 else all_chunks
            else:
                chunks_to_use = all_chunks

            # Load supporting knowledge
            knowledge_items = thread_db.query(KnowledgeBase).filter(
                KnowledgeBase.project_id == project_id_cap
            ).order_by(KnowledgeBase.priority.desc()).all()
            supporting_knowledge = [
                {"title": item.title, "content": item.content, "type": item.doc_type,
                 "priority": item.priority, "source": item.source}
                for item in knowledge_items
            ]

            # Build project_data — inject custom agent config via _custom_* keys
            project_data = {
                "project_id": project_id_cap,
                "project_name": project_name,
                "domain": project_domain,
                "chunks": [
                    {"content": c.content, "file_path": c.file_path,
                     "file_name": Path(c.file_path).name if c.file_path else "",
                     "language": c.language}
                    for c in chunks_to_use
                ],
                "supporting_knowledge": supporting_knowledge,
                # Custom agent overrides — read by agent_service nodes
                "_custom_sections":          agent_sections,
                "_custom_specialist_prompt": agent_specialist_prompt,
                "_custom_judge_criteria":    agent_judge_criteria,
                "_custom_allowed_tools":     allowed_tools,
                "_custom_agent_status":      agent.status if getattr(agent, "status", None) else "active",
                "_custom_task_query":        body.task_query,
                # System prompt injected into Document Writer as its expert persona
                "_custom_system_prompt":     agent_studio_service._get_agent_system_prompt(agent_id, agent_name_cap),
                # Artifact purpose hint so BA/TA know what document they're building toward
                "_custom_artifact_purpose":  agent_name_cap,
                # Pipeline shape + dynamic steps
                "_pipeline_shape":           agent_pipeline_shape,
                "_pipeline_steps":           agent_pipeline_steps,
                # Documentation audience mode (business | technical)
                "_audience":                 options.get("audience"),
            }

            logger.info(f"[AGENT STUDIO] Running pipeline={agent_pipeline_shape} for {agent_name_cap} on {project_id_cap}")

            use_quality_loop = options.get("quality_loop", False)
            target_score     = float(options.get("target_score", 90.0))
            max_runs         = int(options.get("max_runs", 5))

            # Route to the right execution path
            # Dynamic takes priority — uses meta-LLM designed pipeline_steps
            if agent_pipeline_steps and agent_pipeline_shape == "dynamic":
                result = _agent_service.run_dynamic_pipeline(
                    analysis_type=analysis_type,
                    project_data=project_data,
                    model=model,
                    options=options,
                    progress_callback=agent_event_callback,
                    sme_feedback="",
                )
            elif agent_pipeline_shape == "direct":
                # Single-pass — no multi-agent overhead (summariser, extractor, etc.)
                result = _agent_service.run_direct_agent(
                    analysis_type=analysis_type,
                    project_data=project_data,
                    model=model,
                    options=options,
                    progress_callback=agent_event_callback,
                    sme_feedback="",
                )
            elif agent_pipeline_shape == "focused":
                # DS → DW only (skip BA/TA)
                result = _agent_service.run_focused_agent(
                    analysis_type=analysis_type,
                    project_data=project_data,
                    model=model,
                    options=options,
                    progress_callback=agent_event_callback,
                    sme_feedback="",
                )
            elif use_quality_loop:
                # Full pipeline with quality loop
                thread_db_loop = next(__import__("database", fromlist=["get_db"]).get_db())
                result = quality_loop_service.run_quality_loop(
                    analysis_id=analysis_id,
                    project_id=project_id_cap,
                    analysis_type=analysis_type,
                    project_data=project_data,
                    options=options,
                    db=thread_db_loop,
                    progress_callback=agent_event_callback,
                    sme_feedback="",
                    target_score=target_score,
                    max_runs=max_runs,
                )
            else:
                # Full 5-persona pipeline (BA → TA → DS → DW → Judge)
                result = _agent_service.run_analysis(
                    analysis_type=analysis_type,
                    project_data=project_data,
                    model=model,
                    options=options,
                    progress_callback=agent_event_callback,
                    sme_feedback="",
                )

            # Persist result — identical to analyses.py pattern
            quality_score = _quality_service.validate_document(result, project_id_cap, analysis_type)
            is_partial = isinstance(result, dict) and result.get("partial", False)
            content = result.get("content") if isinstance(result, dict) else result
            # Dynamic / direct / focused pipelines emit the full clean markdown at the
            # TOP level (result["raw_output"]). Fold it into the persisted content so
            # downloads render the polished document rather than reconstructed sections.
            if isinstance(content, dict) and isinstance(result, dict) and result.get("raw_output") and not content.get("raw_output"):
                content = {**content, "raw_output": result["raw_output"]}
            thread_analysis.result = json.dumps(content) if isinstance(content, dict) else content
            thread_analysis.status = "partial" if is_partial else "complete"
            thread_analysis.token_count = result.get("token_count") if isinstance(result, dict) else None
            thread_analysis.cost = result.get("cost") if isinstance(result, dict) else None
            thread_analysis.quality_score = quality_score

            if isinstance(result, dict):
                if result.get("quality_loop_runs"):
                    thread_analysis.quality_loop_runs = result["quality_loop_runs"]
                if result.get("grounding_score") is not None:
                    thread_analysis.grounding_score = result["grounding_score"]
                if result.get("judge_score") is not None:
                    try:
                        existing = json.loads(thread_analysis.result) if isinstance(thread_analysis.result, str) else (thread_analysis.result or {})
                        existing["judge_score"] = result["judge_score"]
                        existing["judge_feedback"] = result.get("judge_feedback", {})
                        thread_analysis.result = json.dumps(existing)
                    except Exception:
                        pass
                    thread_analysis.quality_score = float(result["judge_score"]) / 100.0

            thread_db.commit()

            # Update AgentRun status
            try:
                run_row = thread_db.query(AgentRun).filter(AgentRun.id == agent_run_id).first()
                if run_row:
                    run_row.status = "complete" if not is_partial else "partial"
                    thread_db.commit()
            except Exception:
                pass

            analysis_progress[analysis_id] = {
                "status": "complete",
                "current_step": analysis_progress[analysis_id]["total_steps"],
                "total_steps": analysis_progress[analysis_id]["total_steps"],
                "current_section": "complete",
                "completed_sections": analysis_progress[analysis_id]["completed_sections"],
                "percent_complete": 100.0,
                "message": "Analysis complete!",
                "eta_seconds": 0,
            }

            # Signal the SSE stream so the live workflow panel finishes cleanly
            # instead of hanging on "Running" until the connection times out.
            try:
                if _main_loop.is_running():
                    _main_loop.call_soon_threadsafe(
                        sse_queues[analysis_id].put_nowait,
                        {"type": "complete", "message": "Analysis complete!"},
                    )
            except Exception:
                pass

        except Exception as e:
            logger.error(f"[AGENT STUDIO] Error: {e}", exc_info=True)
            thread_analysis.status = "failed"
            thread_analysis.error_message = str(e)
            for _attempt in range(3):
                try:
                    thread_db.commit()
                    break
                except Exception as ce:
                    import time as _time
                    logger.warning(f"[AGENT STUDIO] Commit failure status attempt {_attempt+1}: {ce}")
                    _time.sleep(1)

            try:
                run_row = thread_db.query(AgentRun).filter(AgentRun.id == agent_run_id).first()
                if run_row:
                    run_row.status = "failed"
                    thread_db.commit()
            except Exception:
                pass

            analysis_progress[analysis_id] = {
                "status": "failed",
                "current_step": analysis_progress[analysis_id].get("current_step", 0),
                "total_steps": analysis_progress[analysis_id].get("total_steps", 0),
                "current_section": "failed",
                "completed_sections": analysis_progress[analysis_id].get("completed_sections", []),
                "percent_complete": analysis_progress[analysis_id].get("percent_complete", 0),
                "message": f"Failed: {str(e)}",
                "eta_seconds": None,
            }
            try:
                if _main_loop.is_running():
                    _main_loop.call_soon_threadsafe(
                        sse_queues[analysis_id].put_nowait,
                        {"type": "error", "message": f"Failed: {str(e)}"},
                    )
            except Exception:
                pass
        finally:
            thread_db.close()
            generation_semaphore.release()

    future = executor.submit(process_custom_agent_sync)

    def _on_error(fut):
        try:
            fut.result()
        except Exception as e:
            logger.error(f"[EXECUTOR] Unhandled agent studio exception for {analysis_id}: {e}", exc_info=True)

    future.add_done_callback(_on_error)

    return AnalysisResponse(
        analysis_id=analysis_id,
        project_id=body.project_id,
        analysis_type=analysis_type,
        model=model,
        status="in-progress",
        result=None,
        token_count=None,
        cost=None,
        quality_score=None,
        error_message=None,
        created_at=datetime.utcnow(),
    )


# ── List custom agent runs for a project ──────────────────────────────────────

@router.get("/api/agent-studio/projects/{project_id}/runs", response_model=List[AgentRunResponse])
async def list_project_agent_runs(project_id: str):
    """Return all custom agent runs for a given project, newest first."""
    db = next(get_db())
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.project_id == project_id)
        .order_by(AgentRun.created_at.desc())
        .all()
    )

    result = []
    for run in runs:
        agent = db.query(CustomAgent).filter(CustomAgent.id == run.custom_agent_id).first()
        ar = db.query(AnalysisResult).filter(AnalysisResult.id == run.analysis_id).first()

        judge_score = None
        model_used = None
        if ar and ar.result:
            try:
                data = json.loads(ar.result) if isinstance(ar.result, str) else (ar.result or {})
                judge_score = data.get("judge_score")
            except Exception:
                pass
            model_used = ar.model

        result.append(AgentRunResponse(
            id=run.id,
            custom_agent_id=run.custom_agent_id,
            analysis_id=run.analysis_id,
            project_id=run.project_id,
            status=run.status or "unknown",
            created_at=run.created_at or datetime.utcnow(),
            agent_name=agent.name if agent else "Unknown Agent",
            agent_description=agent.description if agent else None,
            judge_score=judge_score,
            analysis_status=ar.status if ar else None,
            model_used=model_used,
        ))

    db.close()
    return result


# ── Clean-filename download for custom agent runs ─────────────────────────────

def _result_to_markdown(result_content: Any) -> str:
    """
    Extract a clean markdown document from a stored analysis result. Prefers the
    full `raw_output`; otherwise synthesises markdown from the `sections` dict (or
    any string fields) so the document always renders with proper formatting
    rather than dumping literal markdown inside a generic template.
    """
    data = result_content
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return data  # already a plain string
    if not isinstance(data, dict):
        return str(data)
    if isinstance(data.get("content"), dict):
        data = data["content"]

    raw = data.get("raw_output")
    if isinstance(raw, str) and raw.strip():
        return raw

    sections = data.get("sections")
    if isinstance(sections, dict) and sections:
        return "\n\n".join(f"## {name}\n\n{val}" for name, val in sections.items())

    parts = [
        f"## {k}\n\n{v}" for k, v in data.items()
        if isinstance(v, str) and k not in ("raw_output", "error", "timestamp", "judge_score", "judge_feedback", "sections")
    ]
    return "\n\n".join(parts) if parts else str(data)


@router.get("/api/agent-studio/analyses/{analysis_id}/download")
async def download_custom_analysis(analysis_id: str, format: str = "word"):
    """
    Download a custom agent run artifact with a clean, human-readable filename.
    Uses the custom agent's name instead of the raw analysis_type UUID, and the
    same clean unified template as chat exports (proper markdown rendering).
    """
    db = next(get_db())

    ar = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
    if not ar:
        db.close()
        raise HTTPException(status_code=404, detail="Analysis not found")

    project = db.query(Project).filter(Project.id == ar.project_id).first()
    project_name = project.name if project else "Project"

    # Find agent name from AgentRun link
    run = db.query(AgentRun).filter(AgentRun.analysis_id == analysis_id).first()
    agent_name = "Custom"
    if run:
        agent = db.query(CustomAgent).filter(CustomAgent.id == run.custom_agent_id).first()
        if agent:
            agent_name = agent.name

    result_content = ar.result
    db.close()

    if not result_content:
        raise HTTPException(status_code=404, detail="No content available for download")

    # Extract clean markdown (raw_output or synthesised from sections) + fix the
    # U+FFFD replacement char that can appear from upstream encoding glitches.
    markdown = _result_to_markdown(result_content).replace("�", "-")
    title = agent_name

    # Build clean filename
    safe_project = "".join(c if c.isalnum() or c in " _-" else "_" for c in project_name).strip().replace(" ", "_")
    safe_agent   = "".join(c if c.isalnum() or c in " _-" else "_" for c in agent_name).strip().replace(" ", "_")
    date_str     = datetime.utcnow().strftime("%Y%m%d")
    base = f"{safe_project}_{safe_agent}_v1.0_{date_str}"

    loop = asyncio.get_running_loop()

    fmt = (format or "word").lower()
    if fmt in ("word", "docx"):
        content_bytes = await loop.run_in_executor(None, export_service.simple_word, title, markdown)
        filename, mime = f"{base}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt in ("markdown", "md"):
        content_bytes = await loop.run_in_executor(None, export_service.simple_markdown, title, markdown)
        filename, mime = f"{base}.md", "text/markdown"
    elif fmt == "html":
        content_bytes = await loop.run_in_executor(None, export_service.simple_html, title, markdown)
        filename, mime = f"{base}.html", "text/html"
    elif fmt == "pdf":
        content_bytes = await loop.run_in_executor(None, export_service.simple_pdf, title, markdown)
        filename, mime = f"{base}.pdf", "application/pdf"
    elif fmt in ("txt", "text"):
        content_bytes = await loop.run_in_executor(None, export_service.simple_text, title, markdown)
        filename, mime = f"{base}.txt", "text/plain"
    else:
        raise HTTPException(status_code=400, detail="format must be word, markdown, html, pdf, or txt")

    return StreamingResponse(
        iter([content_bytes]),
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── Unified execution: standalone query→response OR project pipeline ───────────

@router.post("/api/agent-studio/agents/{agent_id}/execute", response_model=AgentExecuteResponse)
async def execute_agent(
    agent_id: str,
    body: AgentExecuteRequest,
    user: CurrentUser = Depends(get_current_user),
):
    """
    Unified agent execution endpoint.

      • mode="standalone" (default): synchronous. Retrieves from the agent's own
        knowledge base (+ optional project RAG), runs the tool-calling loop, and
        returns the answer immediately.
      • mode="pipeline": delegates to the heavy multi-persona project pipeline and
        returns an analysis_id to poll/stream (async).
    """
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "execute")
    if getattr(agent, "status", "active") == "disabled":
        db.close()
        raise HTTPException(status_code=400, detail="Agent is disabled.")

    # Validate + prompt-injection guard on the user query
    query = guard_user_query(body.query)
    audit_log(db, user, "execute", "agent", agent_id, {"mode": body.mode})

    # ── Pipeline strategy: reuse the existing project pipeline ──────────────────
    if body.mode == "pipeline":
        if not body.project_id:
            db.close()
            raise HTTPException(status_code=400, detail="project_id is required for pipeline mode.")
        db.close()
        run_req = CustomAgentRunRequest(
            project_id=body.project_id,
            model=body.model,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            allowed_tools=body.allowed_tools,
            options=body.options,
            task_query=query,
        )
        analysis = await run_custom_agent(agent_id, run_req, user)  # returns AnalysisResponse
        # Record the pipeline execution in unified history
        db2 = next(get_db())
        exec_id = record_execution(
            db2, agent_id=agent_id, user_id=user.user_id, query=query,
            result=ExecutionResult(response="", status="in-progress", model=analysis.model),
            mode="pipeline", project_id=body.project_id,
        )
        db2.close()
        return AgentExecuteResponse(
            execution_id=exec_id, agent_id=agent_id, mode="pipeline",
            status="in-progress", model=analysis.model,
            analysis_id=analysis.analysis_id, created_at=datetime.utcnow(),
        )

    # ── Standalone strategy: synchronous query → response ───────────────────────
    # Snapshot agent fields so the worker thread never touches the ORM session
    from types import SimpleNamespace
    # If a specific model was requested use it; otherwise fall back to the agent's
    # stored model, but ensure it is valid for the current provider.
    from llm_provider import get_available_models
    _available = [m["value"] for m in get_available_models()]
    _agent_model = agent.model or ""
    _resolved_model = (
        body.model if body.model
        else _agent_model if _agent_model in _available
        else (_available[0] if _available else _agent_model)
    )

    agent_snapshot = SimpleNamespace(
        id=agent.id,
        name=agent.name,
        model=_resolved_model,
        temperature=getattr(agent, "temperature", 0.2),
        max_tokens=getattr(agent, "max_tokens", 4000),
        allowed_tools=agent.allowed_tools if isinstance(agent.allowed_tools, list) else [],
        system_prompt=agent.system_prompt or "",
        specialist_prompt=agent.specialist_prompt or "",
        sections=agent.sections if isinstance(agent.sections, list) else [],
        objective=agent.objective or "",
    )
    db.close()

    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None,
        lambda: agent_execution_service.execute_standalone(
            agent=agent_snapshot,
            query=query,
            model=body.model,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            allowed_tools=body.allowed_tools,
            project_id=body.project_id,
            user_id=user.user_id,
            kb_k=body.kb_k,
            history=[t.model_dump() for t in body.history] if body.history else None,
        ),
    )

    db3 = next(get_db())
    exec_id = record_execution(
        db3, agent_id=agent_id, user_id=user.user_id, query=query,
        result=result, mode="standalone", project_id=body.project_id,
    )
    db3.close()

    return AgentExecuteResponse(
        execution_id=exec_id,
        agent_id=agent_id,
        mode="standalone",
        status=result.status,
        response=result.response,
        sources=result.sources,
        tools_used=result.tools_used,
        token_count=result.token_count,
        cost=result.cost,
        latency_ms=result.latency_ms,
        model=result.model,
        error_message=result.error_message,
        created_at=datetime.utcnow(),
    )


# ── Standalone execution history for an agent ─────────────────────────────────

@router.get("/api/agent-studio/agents/{agent_id}/history", response_model=List[AgentExecutionResponse])
async def get_agent_history(
    agent_id: str,
    limit: int = Query(50, ge=1, le=200),
    user: CurrentUser = Depends(get_current_user),
):
    """Return standalone execution history for an agent, newest first."""
    db = next(get_db())
    agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
    if not agent:
        db.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    check_agent_access(agent, user, "read")

    rows = (
        db.query(AgentExecution)
        .filter(AgentExecution.custom_agent_id == agent_id)
        .order_by(AgentExecution.created_at.desc())
        .limit(limit)
        .all()
    )
    out = [
        AgentExecutionResponse(
            id=r.id,
            custom_agent_id=r.custom_agent_id,
            user_id=r.user_id or "anonymous",
            project_id=r.project_id,
            mode=r.mode or "standalone",
            query=r.query or "",
            response=r.response,
            status=r.status or "complete",
            tools_used=r.tools_used if isinstance(r.tools_used, list) else [],
            sources=r.sources if isinstance(r.sources, list) else [],
            token_count=r.token_count,
            cost=r.cost,
            latency_ms=r.latency_ms,
            created_at=r.created_at or datetime.utcnow(),
        )
        for r in rows
    ]
    db.close()
    return out


# ── Export arbitrary agent content (chat replies) to pdf / word / txt / md ─────

@router.post("/api/agent-studio/export")
async def export_agent_content(body: AgentExportRequest, user: CurrentUser = Depends(get_current_user)):
    """
    Convert agent-generated markdown (e.g. a chat reply) into a downloadable file.
    Stateless — the content is supplied by the client (chat lives in the browser),
    so no agent/analysis lookup is needed. Reuses export_service for all formats.
    """
    fmt = (body.format or "pdf").lower().strip()
    title = (body.title or "Agent Response").strip()
    content = (body.content or "").replace("�", "-")
    safe = "".join(c if c.isalnum() or c in " _-" else "_" for c in title).strip().replace(" ", "_") or "agent_response"
    safe = safe[:60]
    date_str = datetime.utcnow().strftime("%Y%m%d")
    loop = asyncio.get_running_loop()

    # One clean, consistent template across all formats — dynamic title + content.
    if fmt in ("md", "markdown"):
        data = await loop.run_in_executor(None, export_service.simple_markdown, title, content)
        filename, mime = f"{safe}_{date_str}.md", "text/markdown"
    elif fmt in ("txt", "text"):
        data = await loop.run_in_executor(None, export_service.simple_text, title, content)
        filename, mime = f"{safe}_{date_str}.txt", "text/plain"
    elif fmt in ("word", "docx"):
        data = await loop.run_in_executor(None, export_service.simple_word, title, content)
        filename, mime = f"{safe}_{date_str}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt == "pdf":
        data = await loop.run_in_executor(None, export_service.simple_pdf, title, content)
        filename, mime = f"{safe}_{date_str}.pdf", "application/pdf"
    else:
        raise HTTPException(status_code=400, detail="format must be pdf, word, txt, or md")

    return StreamingResponse(
        iter([data]),
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
