"""Analysis generation, progress, streaming, feedback, versioning, and comment routes."""
from __future__ import annotations

import asyncio
import difflib
import hashlib
import io
import json
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from database import (
    AnalysisResult, ArtifactComment, ArtifactVersion,
    DocumentChunk, KnowledgeBase, Project, get_db
)
from models import (
    AnalysisRequest, AnalysisResponse, CommentRequest,
    DeliverableStatusUpdate, ProgressResponse, SMEFeedbackRequest,
)
from services import agent_service, export_service, quality_loop_service, quality_service
from state import analysis_progress, sse_queues, executor, generation_semaphore

try:
    from sse_starlette.sse import EventSourceResponse
    SSE_AVAILABLE = True
except ImportError:
    SSE_AVAILABLE = False

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/analyze", response_model=AnalysisResponse)
async def run_analysis(request: AnalysisRequest):
    """
    Run CrewAI analysis with model selection and quality scoring

    Analysis types:
    - brd: Business Requirements Document
    - frd: Functional Requirements Document
    - user_stories: Agile user stories
    - test_cases: Test case generation
    - migration_plan: Migration strategy
    - reverse_eng: Reverse engineering document (NEW)
    - tdd: Technical Design Document (NEW)
    - db_analysis: Database analysis & ER diagrams (NEW)
    """
    db = next(get_db())

    # Verify project
    project = db.query(Project).filter(Project.id == request.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status != "ready":
        raise HTTPException(
            status_code=400,
            detail=f"Project is not ready. Current status: {project.status}"
        )

    # Create analysis record
    analysis_id = str(uuid.uuid4())
    analysis = AnalysisResult(
        id=analysis_id,
        project_id=request.project_id,
        analysis_type=request.analysis_type,
        model=request.model,  # NEW
        status="in-progress",
        result=None,
        token_count=None,
        cost=None,
        quality_score=None,
        error_message=None,
        created_at=datetime.utcnow()
    )

    db.add(analysis)
    db.commit()

    # Capture project data before background thread (to avoid DetachedInstanceError)
    project_name = project.name
    project_domain = project.domain
    project_id_cap = request.project_id
    analysis_type = request.analysis_type
    model = request.model
    options = request.options
    sme_feedback = request.sme_feedback or ""
    analysis_id = analysis.id

    # Create SSE queue for this analysis
    sse_queues[analysis_id] = asyncio.Queue()

    # Initialize progress tracking
    analysis_progress[analysis_id] = {
        'status': 'in-progress',
        'current_step': 0,
        'total_steps': 5,          # Will be updated to actual section count during Document Writer
        'current_section': 'initializing',
        'completed_sections': [],
        'percent_complete': 0.0,
        'message': 'Starting analysis…',
        'eta_seconds': None,
        'agents': [],
        'running_tokens': 0,
        'running_cost': 0.0,
    }

    # Capture event loop while still in async context — background threads cannot
    # call asyncio.get_event_loop() safely in Python 3.10+.
    _main_loop = asyncio.get_event_loop()

    # Agent event callback — updates progress + pushes to SSE queue
    def agent_event_callback(event: Dict[str, Any]):
        agent_key = event.get("agent_key", "")
        status = event.get("status", "")
        event_type = event.get("type", "agent_event")

        prog = analysis_progress[analysis_id]

        # Handle section-level events from Document Writer
        if status in ("section_thinking", "section_complete"):
            sec_step = event.get("section_step", 0)
            sec_total = event.get("section_total", 1)
            # Update total_steps to the actual section count if we now know it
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
            # Map agent_key to logical step (before section info is available)
            step_map = {
                "business_analyst": 1,
                "technical_architect": 2,
                "domain_specialist": 3,
                "document_writer": 4,
                "llm_judge": 5,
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
            prog.update({
                "status": "complete",
                "percent_complete": 100.0,
                "message": "Analysis complete!",
                "eta_seconds": 0,
                "running_tokens": event.get("running_tokens", prog.get("running_tokens", 0)),
                "running_cost": event.get("running_cost", prog.get("running_cost", 0.0)),
            })
        elif event_type == "error":
            prog.update({
                "status": "failed",
                "message": event.get("message", "Error"),
            })

        # Push event to SSE queue (thread-safe — uses loop captured before thread spawn)
        try:
            if _main_loop.is_running():
                _main_loop.call_soon_threadsafe(sse_queues[analysis_id].put_nowait, event)
        except Exception:
            pass

    # Sync function to run analysis in a separate thread
    def process_analysis_sync():
        # Block here if 2 generations are already running; queue until a slot opens.
        generation_semaphore.acquire()
        logger.info(f"[BACKGROUND] Starting analysis_id={analysis_id}, type={analysis_type}")
        from database import get_session
        thread_db = get_session()

        try:
            thread_analysis = thread_db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
            if not thread_analysis:
                logger.error(f"[BACKGROUND] Analysis {analysis_id} not found!")
                return

            chunks = thread_db.query(DocumentChunk).filter(
                DocumentChunk.project_id == project_id_cap
            ).all()

            knowledge_items = thread_db.query(KnowledgeBase).filter(
                KnowledgeBase.project_id == project_id_cap
            ).order_by(KnowledgeBase.priority.desc()).all()

            supporting_knowledge = [
                {
                    "title": item.title,
                    "content": item.content,
                    "type": item.doc_type,
                    "priority": item.priority,
                    "source": item.source,
                }
                for item in knowledge_items
            ]

            # Fetch prior SME feedback from DB if not provided in request
            effective_sme_feedback = sme_feedback
            if not effective_sme_feedback:
                prior = thread_db.query(AnalysisResult).filter(
                    AnalysisResult.project_id == project_id_cap,
                    AnalysisResult.analysis_type == analysis_type,
                    AnalysisResult.sme_feedback != None,
                ).order_by(AnalysisResult.created_at.desc()).first()
                if prior and prior.sme_feedback:
                    effective_sme_feedback = prior.sme_feedback
                    logger.info(f"[BACKGROUND] Injecting prior SME feedback for {analysis_type}")

            project_data = {
                "project_id": project_id_cap,
                "project_name": project_name,
                "domain": project_domain,
                "chunks": [
                    {
                        "content": chunk.content,
                        "file_path": chunk.file_path,
                        "file_name": Path(chunk.file_path).name if chunk.file_path else "",
                        "language": chunk.language,
                    }
                    for chunk in chunks
                ],
                "supporting_knowledge": supporting_knowledge,
                # Documentation audience mode (business | technical) — tunes the writer
                "_audience": (options or {}).get("audience"),
            }

            logger.info(f"[BACKGROUND] Running agent pipeline for {analysis_type}")

            # Decide: quality loop or single run
            use_quality_loop = options.get("quality_loop", False) if options else False
            target_score = float(options.get("target_score", 90.0)) if options else 90.0
            max_runs = int(options.get("max_runs", 5)) if options else 5

            if use_quality_loop:
                logger.info(f"[BACKGROUND] Quality loop enabled — target={target_score}% max_runs={max_runs}")
                thread_db_for_loop = next(get_db())
                result = quality_loop_service.run_quality_loop(
                    analysis_id=analysis_id,
                    project_id=project_id_cap,
                    analysis_type=analysis_type,
                    project_data=project_data,
                    options=options,
                    db=thread_db_for_loop,
                    progress_callback=agent_event_callback,
                    sme_feedback=effective_sme_feedback,
                    target_score=target_score,
                    max_runs=max_runs,
                )
            else:
                # Single run (standard)
                result = agent_service.run_analysis(
                    analysis_type=analysis_type,
                    project_data=project_data,
                    model=model,
                    options=options,
                    progress_callback=agent_event_callback,
                    sme_feedback=effective_sme_feedback,
                )

            logger.info(f"[BACKGROUND] agent_service.run_analysis completed, result keys: {result.keys() if isinstance(result, dict) else 'not a dict'}")

            # Calculate quality score
            quality_score = quality_service.validate_document(
                result,
                project_id_cap,
                analysis_type
            )

            # Check for complete failure (no content at all)
            if isinstance(result, dict) and result.get('error') and not result.get('content'):
                raise Exception(result.get('error'))

            # Handle partial results (some sections completed before failure)
            is_partial = isinstance(result, dict) and result.get('partial', False)

            # Update analysis - serialize content to JSON string for database storage
            content = result.get('content') if isinstance(result, dict) else result
            if isinstance(content, dict):
                thread_analysis.result = json.dumps(content)
            else:
                thread_analysis.result = content

            # Set status based on whether we have partial or complete results
            if is_partial:
                thread_analysis.status = "partial"
                failed_section = result.get('failed_section', 'unknown')
                steps_completed = result.get('steps_completed', 0)
                total_steps = result.get('total_steps', 0)
                thread_analysis.error_message = f"Partial: {steps_completed}/{total_steps} sections completed. Failed at: {failed_section}"
            else:
                thread_analysis.status = "complete"

            thread_analysis.token_count = result.get('token_count') if isinstance(result, dict) else None
            thread_analysis.cost = result.get('cost') if isinstance(result, dict) else None
            thread_analysis.quality_score = quality_score
            # Quality loop metadata
            if isinstance(result, dict):
                if result.get('quality_loop_runs'):
                    thread_analysis.quality_loop_runs = result['quality_loop_runs']
                if result.get('grounding_score') is not None:
                    thread_analysis.grounding_score = result['grounding_score']
                if result.get('citation_count') is not None:
                    thread_analysis.citation_count = result['citation_count']
            # Snapshot source hash for drift detection
            try:
                _hash_chunks = thread_db.query(DocumentChunk).filter(
                    DocumentChunk.project_id == project_id_cap
                ).all()
                if _hash_chunks:
                    h = hashlib.sha256()
                    for c in sorted(_hash_chunks, key=lambda x: x.file_path or ""):
                        h.update((c.content or "").encode("utf-8"))
                    thread_analysis.source_hash = h.hexdigest()
                    # Update project content_hash
                    _proj = thread_db.query(Project).filter(Project.id == project_id_cap).first()
                    if _proj:
                        _proj.content_hash = thread_analysis.source_hash
            except Exception:
                pass

            # Store LLM Judge results
            if isinstance(result, dict) and result.get('judge_score') is not None:
                judge_data = result.get('judge_feedback', {})
                # Append judge data to result content
                try:
                    existing = json.loads(thread_analysis.result) if isinstance(thread_analysis.result, str) else (thread_analysis.result or {})
                    existing['judge_score'] = result['judge_score']
                    existing['judge_feedback'] = judge_data
                    thread_analysis.result = json.dumps(existing)
                except Exception:
                    pass
                thread_analysis.quality_score = float(result['judge_score']) / 100.0  # Normalise 0-1

            thread_db.commit()

            # Update progress
            if is_partial:
                steps_completed = result.get('steps_completed', 0)
                total_steps = result.get('total_steps', 0)
                analysis_progress[analysis_id] = {
                    'status': 'partial',
                    'current_step': steps_completed,
                    'total_steps': total_steps,
                    'current_section': 'partial_complete',
                    'completed_sections': analysis_progress[analysis_id].get('completed_sections', []),
                    'percent_complete': round((steps_completed / total_steps) * 100, 1) if total_steps > 0 else 0,
                    'message': f'Partial: {steps_completed}/{total_steps} sections. Failed at: {result.get("failed_section", "unknown")}',
                    'eta_seconds': None
                }
            else:
                analysis_progress[analysis_id] = {
                    'status': 'complete',
                    'current_step': analysis_progress[analysis_id]['total_steps'],
                    'total_steps': analysis_progress[analysis_id]['total_steps'],
                    'current_section': 'complete',
                    'completed_sections': analysis_progress[analysis_id]['completed_sections'],
                    'percent_complete': 100.0,
                    'message': 'Analysis complete!',
                    'eta_seconds': 0
                }

        except Exception as e:
            logger.error(f"[BACKGROUND] Analysis error: {str(e)}", exc_info=True)
            thread_analysis.status = "failed"
            thread_analysis.error_message = str(e)
            # Retry commit up to 3 times — initial commit may itself fail if DB was locked
            for _attempt in range(3):
                try:
                    thread_db.commit()
                    break
                except Exception as commit_err:
                    import time as _time
                    logger.warning(f"[BACKGROUND] Failed to commit failure status (attempt {_attempt+1}): {commit_err}")
                    _time.sleep(1)

            # Update progress to failed
            analysis_progress[analysis_id] = {
                'status': 'failed',
                'current_step': analysis_progress[analysis_id].get('current_step', 0),
                'total_steps': analysis_progress[analysis_id].get('total_steps', 0),
                'current_section': 'failed',
                'completed_sections': analysis_progress[analysis_id].get('completed_sections', []),
                'percent_complete': analysis_progress[analysis_id].get('percent_complete', 0),
                'message': f'Analysis failed: {str(e)}',
                'eta_seconds': None
            }
        finally:
            logger.info(f"[BACKGROUND] Closing thread database session for analysis {analysis_id}")
            thread_db.close()
            generation_semaphore.release()  # allow next queued generation to proceed

    # Start the analysis in a separate thread
    logger.info(f"Submitting analysis {analysis_id} to executor (type={analysis_type})")
    future = executor.submit(process_analysis_sync)
    # Add a callback to log any unexpected exceptions
    def on_thread_error(fut):
        try:
            fut.result()  # This will raise any exception that occurred
        except Exception as e:
            logger.error(f"[EXECUTOR] Unhandled exception in background thread for {analysis_id}: {str(e)}", exc_info=True)
    future.add_done_callback(on_thread_error)

    return AnalysisResponse(
        analysis_id=analysis.id,
        project_id=analysis.project_id,
        analysis_type=analysis.analysis_type,
        model=analysis.model,
        status=analysis.status,
        result=None,
        token_count=None,
        cost=None,
        quality_score=None,
        error_message=None,
        created_at=analysis.created_at
    )


@router.get("/api/projects/{project_id}/analyses", response_model=List[AnalysisResponse])
async def list_analyses(
    project_id: str,
    analysis_type: Optional[str] = Query(None)
):
    """List all analyses for a project"""
    db = next(get_db())

    query = db.query(AnalysisResult).filter(AnalysisResult.project_id == project_id)

    if analysis_type:
        query = query.filter(AnalysisResult.analysis_type == analysis_type)

    analyses = query.order_by(AnalysisResult.created_at.desc()).all()

    # Strip large content fields for list response — only keep metadata.
    # Full content is only fetched when explicitly requested via GET /api/analyses/{id}.
    _CONTENT_KEYS = frozenset({"content", "raw_output", "sections", "output"})

    def parse_result_lite(result):
        """Parse result JSON but strip large content fields to keep list payloads small."""
        if result is None:
            return None
        parsed = result
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except (json.JSONDecodeError, TypeError):
                return None
        if isinstance(parsed, dict):
            return {k: v for k, v in parsed.items() if k not in _CONTENT_KEYS}
        return None

    return [
        AnalysisResponse(
            analysis_id=a.id,
            project_id=a.project_id,
            analysis_type=a.analysis_type,
            model=a.model,
            status=a.status,
            result=parse_result_lite(a.result),
            token_count=a.token_count,
            cost=a.cost,
            quality_score=a.quality_score,
            error_message=a.error_message,
            created_at=a.created_at
        )
        for a in analyses
    ]


@router.get("/api/analyses/{analysis_id}", response_model=AnalysisResponse)
async def get_analysis(analysis_id: str):
    """Get specific analysis result"""
    db = next(get_db())

    analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    # Parse result from JSON string if needed
    result = analysis.result
    if result and isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            pass

    return AnalysisResponse(
        analysis_id=analysis.id,
        project_id=analysis.project_id,
        analysis_type=analysis.analysis_type,
        model=analysis.model,
        status=analysis.status,
        result=result,
        token_count=analysis.token_count,
        cost=analysis.cost,
        quality_score=analysis.quality_score,
        error_message=analysis.error_message,
        created_at=analysis.created_at,
        progress=analysis_progress.get(analysis.id)
    )


@router.get("/api/analyses/{analysis_id}/progress", response_model=ProgressResponse)
async def get_analysis_progress(analysis_id: str):
    """Get real-time progress of an analysis generation"""
    progress = analysis_progress.get(analysis_id)

    if not progress:
        # Check if analysis exists and is complete
        db = next(get_db())
        analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
        if not analysis:
            raise HTTPException(status_code=404, detail="Analysis not found")

        if analysis.status == "complete":
            return ProgressResponse(
                analysis_id=analysis_id,
                status="complete",
                current_step=10,
                total_steps=10,
                current_section="complete",
                completed_sections=["all sections"],
                percent_complete=100.0,
                message="Analysis complete!",
                eta_seconds=0
            )
        elif analysis.status == "partial":
            # Partial completion - document is downloadable
            return ProgressResponse(
                analysis_id=analysis_id,
                status="partial",
                current_step=0,
                total_steps=0,
                current_section="partial_complete",
                completed_sections=[],
                percent_complete=0.0,
                message=f"Partial completion: {analysis.error_message or 'Some sections generated'}",
                eta_seconds=None
            )
        elif analysis.status == "failed":
            return ProgressResponse(
                analysis_id=analysis_id,
                status="failed",
                current_step=0,
                total_steps=0,
                current_section="failed",
                completed_sections=[],
                percent_complete=0.0,
                message=f"Analysis failed: {analysis.error_message or 'Unknown error'}",
                eta_seconds=None
            )
        else:
            return ProgressResponse(
                analysis_id=analysis_id,
                status="pending",
                current_step=0,
                total_steps=0,
                current_section="waiting",
                completed_sections=[],
                percent_complete=0.0,
                message="Analysis pending...",
                eta_seconds=None
            )

    return ProgressResponse(
        analysis_id=analysis_id,
        status=progress['status'],
        current_step=progress['current_step'],
        total_steps=progress['total_steps'],
        current_section=progress['current_section'],
        completed_sections=progress['completed_sections'],
        percent_complete=progress['percent_complete'],
        message=progress['message'],
        eta_seconds=progress.get('eta_seconds')
    )


@router.post("/api/analyses/{analysis_id}/regenerate", response_model=AnalysisResponse)
async def regenerate_analysis(
    analysis_id: str,
    model: Optional[str] = Query("gpt-4"),
    quality_loop: bool = Query(True),
    max_runs: int = Query(5),
    target_score: float = Query(90.0),
    audience: Optional[str] = Query(None),
):
    """Regenerate an analysis — carries forward SME feedback and quality loop settings."""
    db = next(get_db())

    old_analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
    if not old_analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    # Carry the stored SME feedback forward explicitly so the new run uses it
    sme_feedback = old_analysis.sme_feedback or ""

    request = AnalysisRequest(
        project_id=old_analysis.project_id,
        analysis_type=old_analysis.analysis_type,
        model=model or old_analysis.model or "gpt-4o",
        sme_feedback=sme_feedback,
        options={
            "quality_loop": quality_loop,
            "max_runs": max_runs,
            "target_score": target_score,
            "audience": audience,
        },
    )

    return await run_analysis(request)


@router.get("/api/analyses/{analysis_id}/download")
async def download_analysis(
    analysis_id: str,
    format: str = Query("word", regex="^(word|markdown|html)$")
):
    """Download analysis in Word, Markdown, or HTML format"""
    db = next(get_db())

    analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    if analysis.status not in ("complete", "partial"):
        raise HTTPException(status_code=400, detail="Analysis not yet available for download")

    # Fetch project name using the same session (no second connection)
    project_for_dl = db.query(Project).filter(Project.id == analysis.project_id).first()
    safe_project_name = re.sub(r'[^\w]', '_', (project_for_dl.name if project_for_dl else "Project"))
    type_upper = analysis.analysis_type.upper()
    date_str = datetime.now().strftime("%Y%m%d")
    base_name = f"{safe_project_name}_{type_upper}_v1.0_{date_str}"

    # Capture result/type before closing DB (run_in_executor runs in thread — DB session must be done)
    result_content  = analysis.result
    analysis_type   = analysis.analysis_type
    project_id_val  = analysis.project_id
    db.close()

    # Run export in thread pool — use get_running_loop() (Python 3.10+ safe)
    loop = asyncio.get_running_loop()
    try:
        if format == "word":
            file_bytes = await loop.run_in_executor(
                None, export_service.to_word,
                result_content, analysis_type, project_id_val
            )
            filename = f"{base_name}.docx"
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

        elif format == "markdown":
            file_bytes = await loop.run_in_executor(
                None, export_service.to_markdown,
                result_content, analysis_type
            )
            filename = f"{base_name}.md"
            media_type = "text/markdown"

        else:  # html
            file_bytes = await loop.run_in_executor(
                None, export_service.to_html,
                result_content, analysis_type, project_id_val
            )
            filename = f"{base_name}.html"
            media_type = "text/html"

        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=media_type,
            # Quote filename so browsers handle spaces/special chars correctly
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    except Exception as e:
        logger.error(f"Export error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


@router.get("/api/projects/{project_id}/analyses/{analysis_id}/stream")
async def stream_analysis_events(project_id: str, analysis_id: str):
    """Stream agent events for a running analysis via Server-Sent Events."""
    if not SSE_AVAILABLE:
        raise HTTPException(status_code=501, detail="SSE not available (install sse-starlette)")

    async def event_generator():
        # Wait for queue to be created (analysis may not have started yet)
        for _ in range(30):
            if analysis_id in sse_queues:
                break
            await asyncio.sleep(0.5)

        queue = sse_queues.get(analysis_id)
        if not queue:
            yield {"data": json.dumps({"type": "error", "message": "Analysis not found or not running"})}
            return

        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield {"data": json.dumps(event)}
                if event.get("type") in ("complete", "error"):
                    break
            except asyncio.TimeoutError:
                yield {"data": json.dumps({"type": "ping"})}
                # Check if analysis is done
                db = next(get_db())
                analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
                if analysis and analysis.status in ("complete", "failed", "partial"):
                    break

    return EventSourceResponse(event_generator())


@router.post("/api/projects/{project_id}/analyses/{analysis_id}/feedback")
async def submit_sme_feedback(
    project_id: str,
    analysis_id: str,
    body: SMEFeedbackRequest,
):
    """
    Submit SME feedback for a generated artifact.
    This feedback is automatically injected as context for the next generation of the same artifact type.
    """
    db = next(get_db())

    analysis = db.query(AnalysisResult).filter(
        AnalysisResult.id == analysis_id,
        AnalysisResult.project_id == project_id,
    ).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    # Store feedback on the analysis record
    try:
        analysis.sme_feedback = body.feedback
        if body.rating is not None:
            existing = json.loads(analysis.result) if isinstance(analysis.result, str) else (analysis.result or {})
            existing["sme_rating"] = body.rating
            analysis.result = json.dumps(existing)
        db.commit()
        logger.info(f"SME feedback saved for analysis {analysis_id}")
    except Exception as e:
        logger.error(f"Error saving SME feedback: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    return {
        "message": "Feedback saved. It will be used as context for next generation.",
        "analysis_id": analysis_id,
        "feedback_length": len(body.feedback),
    }


@router.get("/api/analyses/{analysis_id}/versions")
async def get_artifact_versions(analysis_id: str):
    """Get all quality loop versions for an artifact."""
    db = next(get_db())
    versions = db.query(ArtifactVersion).filter(
        ArtifactVersion.analysis_id == analysis_id
    ).order_by(ArtifactVersion.version_num).all()
    return [
        {
            "id": v.id,
            "version_num": v.version_num,
            "model_used": v.model_used,
            "temperature": v.temperature,
            "strategy": v.strategy,
            "quality_score": v.quality_score,
            "judge_score": v.judge_score,
            "grounding_score": v.grounding_score,
            "token_count": v.token_count,
            "cost": v.cost,
            "is_best": v.is_best,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ]


@router.get("/api/analyses/{analysis_id}/versions/{version_num}/content")
async def get_artifact_version_content(analysis_id: str, version_num: int):
    """Get full content of a specific artifact version."""
    db = next(get_db())
    version = db.query(ArtifactVersion).filter(
        ArtifactVersion.analysis_id == analysis_id,
        ArtifactVersion.version_num == version_num,
    ).first()
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    return {"version_num": version_num, "content": version.content, "quality_score": version.quality_score}


@router.get("/api/analyses/{analysis_id}/diff")
async def get_version_diff(analysis_id: str, v1: int = 1, v2: int = 2):
    """Get unified diff between two artifact versions."""
    db = next(get_db())
    ver1 = db.query(ArtifactVersion).filter(
        ArtifactVersion.analysis_id == analysis_id, ArtifactVersion.version_num == v1
    ).first()
    ver2 = db.query(ArtifactVersion).filter(
        ArtifactVersion.analysis_id == analysis_id, ArtifactVersion.version_num == v2
    ).first()
    if not ver1 or not ver2:
        raise HTTPException(status_code=404, detail="One or both versions not found")
    diff_lines = list(difflib.unified_diff(
        (ver1.content or "").splitlines(keepends=True),
        (ver2.content or "").splitlines(keepends=True),
        fromfile=f"v{v1} ({ver1.strategy})",
        tofile=f"v{v2} ({ver2.strategy})",
    ))
    return {
        "diff": "".join(diff_lines),   # frontend expects a single string
        "diff_lines": diff_lines,       # kept for backwards compat
        "v1_score": ver1.quality_score,
        "v2_score": ver2.quality_score,
        "v1_strategy": ver1.strategy,
        "v2_strategy": ver2.strategy,
    }


@router.post("/api/analyses/{analysis_id}/rollback")
async def rollback_artifact_version(analysis_id: str, body: dict):
    """Roll back an artifact to a specific version."""
    version_num = body.get("version_num")
    if not version_num:
        raise HTTPException(status_code=400, detail="version_num required")
    db = next(get_db())
    version = db.query(ArtifactVersion).filter(
        ArtifactVersion.analysis_id == analysis_id,
        ArtifactVersion.version_num == version_num,
    ).first()
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    # Update best flag
    db.query(ArtifactVersion).filter(ArtifactVersion.analysis_id == analysis_id).update({"is_best": False})
    version.is_best = True
    # Copy version content back to analysis result
    try:
        existing = json.loads(analysis.result) if isinstance(analysis.result, str) else {}
        existing["raw_output"] = version.content
        analysis.result = json.dumps(existing)
    except Exception:
        analysis.result = json.dumps({"raw_output": version.content or ""})
    analysis.quality_score = version.quality_score
    analysis.grounding_score = version.grounding_score
    db.commit()
    return {"message": f"Rolled back to version {version_num}", "quality_score": version.quality_score}


@router.get("/api/analyses/{analysis_id}/comments")
async def get_comments(analysis_id: str):
    db = next(get_db())
    comments = db.query(ArtifactComment).filter(
        ArtifactComment.analysis_id == analysis_id
    ).order_by(ArtifactComment.created_at).all()
    return [
        {
            "id": c.id, "analysis_id": c.analysis_id, "parent_id": c.parent_id,
            "author": c.author, "body": c.body,
            "selection_start": c.selection_start, "selection_end": c.selection_end,
            "selection_text": c.selection_text, "resolved": c.resolved,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in comments
    ]


@router.post("/api/analyses/{analysis_id}/comments")
async def add_comment(analysis_id: str, req: CommentRequest):
    db = next(get_db())
    analysis = db.query(AnalysisResult).filter(AnalysisResult.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    comment = ArtifactComment(
        id=str(uuid.uuid4()),
        analysis_id=analysis_id,
        project_id=analysis.project_id,
        parent_id=req.parent_id,
        author=req.author,
        body=req.body,
        selection_start=req.selection_start,
        selection_end=req.selection_end,
        selection_text=req.selection_text[:1000] if req.selection_text else None,
        resolved=False,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return {"id": comment.id, "message": "Comment added"}


@router.patch("/api/analyses/{analysis_id}/comments/{comment_id}")
async def update_comment(analysis_id: str, comment_id: str, body: dict):
    db = next(get_db())
    comment = db.query(ArtifactComment).filter(ArtifactComment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if "resolved" in body:
        comment.resolved = body["resolved"]
    if "body" in body:
        comment.body = body["body"]
    comment.updated_at = datetime.utcnow()
    db.commit()
    return {"message": "Comment updated"}


@router.delete("/api/analyses/{analysis_id}/comments/{comment_id}")
async def delete_comment(analysis_id: str, comment_id: str):
    db = next(get_db())
    comment = db.query(ArtifactComment).filter(ArtifactComment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    db.delete(comment)
    db.commit()
    return {"message": "Comment deleted"}
