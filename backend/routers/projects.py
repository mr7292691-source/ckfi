"""Project management routes."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from starlette.datastructures import UploadFile as StarletteUploadFile

from database import (
    AnalysisResult, ChatMessage, DocumentChunk, KnowledgeBase, Project, get_db
)
from document_parser import parse_document_bytes
from ingest import UPLOAD_DIR, ingest_files_sync
from models import ProjectResponse
from services import rag_service
from state import upload_logs

logger = logging.getLogger(__name__)

router = APIRouter()

MEDIA_DIR = Path("media")


@router.post("/api/projects", response_model=ProjectResponse)
async def create_project(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Create a new project with file upload or GitHub integration"""
    # Parse multipart form manually to avoid Pydantic v2 list-coercion issues
    form = await request.form()

    name: str = form.get("name", "")
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    description: Optional[str] = form.get("description") or None
    domain: Optional[str] = form.get("domain") or None
    tags: Optional[str] = form.get("tags") or None
    environment: Optional[str] = form.get("environment") or None
    source_type: str = form.get("source_type", "files")
    scm_provider: Optional[str] = form.get("scm_provider") or None
    scm_repo: Optional[str] = form.get("scm_repo") or None
    scm_branch: Optional[str] = form.get("scm_branch") or None
    scm_token: Optional[str] = form.get("scm_token") or None
    indexing_mode: str = form.get("indexing_mode", "initial")
    _idb = form.get("include_db_introspection", "false")
    include_db_introspection: bool = str(_idb).lower() in ("true", "1", "yes")
    _iui = form.get("include_ui_parsing", "false")
    include_ui_parsing: bool = str(_iui).lower() in ("true", "1", "yes")
    ad_hoc_content: Optional[str] = form.get("ad_hoc_content") or None

    # Collect files (handles 0, 1, or many with the same key)
    files: List = [v for v in form.getlist("files") if isinstance(v, StarletteUploadFile)]
    supporting_files: List = [v for v in form.getlist("supporting_files") if isinstance(v, StarletteUploadFile)]
    supporting_types: List[str] = [str(v) for v in form.getlist("supporting_types")]
    supporting_priorities: List[str] = [str(v) for v in form.getlist("supporting_priorities")]
    db = next(get_db())

    project_id = str(uuid.uuid4())

    # Parse tags
    tag_list = tags.split(",") if tags else []

    # Create project
    project = Project(
        id=project_id,
        name=name,
        description=description,
        domain=domain,
        tags=tags,  # Store as comma-separated string
        environment=environment,
        source_type=source_type,
        scm_provider=scm_provider,
        scm_repo=scm_repo,
        scm_branch=scm_branch,
        status="pending",
        file_count=0,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )

    db.add(project)
    db.commit()

    logger.info(f"Create project - files: {files}, type: {type(files)}, bool: {bool(files)}, source_type: {source_type}")
    if files:
        for f in files:
            logger.info(f"  File: {f.filename}, size: {f.size}")

    # Store ad-hoc content as knowledge base entry
    if ad_hoc_content and ad_hoc_content.strip():
        knowledge_entry = KnowledgeBase(
            id=str(uuid.uuid4()),
            project_id=project_id,
            title="Ad-hoc Business Context",
            content=ad_hoc_content,
            doc_type="business_context",
            priority=100,  # High priority
            source="user_input",
            created_at=datetime.utcnow()
        )
        db.add(knowledge_entry)
        db.commit()
        logger.info(f"Stored ad-hoc content for project {project_id}")

    # Process supporting documents
    supporting_doc_contents = []
    if supporting_files:
        types_list = supporting_types or []
        priorities_list = supporting_priorities or []

        VIDEO_EXTS = {'.mp4', '.mov', '.avi', '.webm', '.mkv', '.m4v'}
        DOC_EXTS = {'.pptx', '.ppt', '.pdf', '.docx', '.doc', '.xlsx', '.xls'}

        for idx, sup_file in enumerate(supporting_files):
            content = await sup_file.read()
            doc_type = types_list[idx] if idx < len(types_list) else "general"
            priority = priorities_list[idx] if idx < len(priorities_list) else "medium"
            priority_map = {"low": 10, "medium": 50, "high": 100}
            priority_num = priority_map.get(priority, 50)

            fname = sup_file.filename or ""
            ext = Path(fname).suffix.lower()

            if ext in VIDEO_EXTS:
                # Store video in media directory; add a reference entry in knowledge base
                stored_fn = f"{project_id}_{fname}"
                media_dest = MEDIA_DIR / stored_fn
                media_dest.write_bytes(content)
                media_url = f"/media/{stored_fn}"
                content_text = (
                    f"[Video Recording: {fname}]\n"
                    f"URL: {media_url}\n"
                    f"Size: {len(content):,} bytes\n"
                    f"Type: Video demo / user recording"
                )
                logger.info(f"Stored video {fname} → {media_dest}")
            elif ext in DOC_EXTS:
                # Extract text from binary document using document parser
                try:
                    chunks = parse_document_bytes(content, fname)
                    if chunks:
                        content_text = "\n\n".join(
                            c.get('content', '') for c in chunks if c.get('content')
                        )
                        if not content_text.strip():
                            content_text = f"[{ext.upper()} file: {fname} — no extractable text]"
                    else:
                        content_text = f"[{ext.upper()} file: {fname} — no content extracted]"
                except Exception as ex:
                    logger.warning(f"Could not extract text from {fname}: {ex}")
                    content_text = f"[{ext.upper()} file: {fname} — extraction failed]"
            else:
                # Plain text / code file
                try:
                    content_text = content.decode('utf-8')
                except UnicodeDecodeError:
                    content_text = f"[Binary file: {fname}]"

            knowledge_entry = KnowledgeBase(
                id=str(uuid.uuid4()),
                project_id=project_id,
                title=fname,
                content=content_text,
                doc_type=doc_type,
                priority=priority_num,
                source=f"uploaded:{fname}",
                created_at=datetime.utcnow()
            )
            db.add(knowledge_entry)

            supporting_doc_contents.append({
                'filename': fname,
                'content': content,
                'doc_type': doc_type,
                'priority': priority
            })
            logger.info(f"Stored supporting doc {fname} ({doc_type}, {priority})")

        db.commit()

    # Process files — read content before background task since UploadFile closes after request
    if files or (source_type == "github" and scm_repo):
        file_contents = []
        rejected_files = []
        duplicate_files = []

        if files:
            from upload_guard import preflight, record_upload
            import json as _json
            upload_token = request.headers.get("X-Upload-Token")
            duplicate_actions_raw = form.get("duplicate_actions") or ""
            duplicate_actions: dict = {}
            if duplicate_actions_raw:
                try:
                    duplicate_actions = _json.loads(duplicate_actions_raw)
                except Exception:
                    pass

            for file in files:
                content = await file.read()
                fname = file.filename or "unknown"
                action = duplicate_actions.get(fname)

                result = preflight(
                    filename=fname,
                    content=content,
                    project_id=project_id,
                    db=db,
                    upload_token=upload_token,
                    duplicate_action=action,
                )

                if not result["allowed"]:
                    if result.get("code") == "duplicate_pending":
                        duplicate_files.append({
                            "filename": fname,
                            "duplicate": result["duplicate"],
                        })
                    else:
                        rejected_files.append({
                            "filename": fname,
                            "reason": result.get("reason", "rejected"),
                            "code": result.get("code"),
                        })
                    logger.info(f"[CREATE] File {fname}: {result.get('code','rejected')} — {result.get('reason','')}")
                    continue

                file_contents.append({
                    'filename': fname,
                    'content': content,
                    'file_hash': result["file_hash"],
                    'quality_score': result.get("quality_score"),
                })
                try:
                    record_upload(project_id, fname, result["file_hash"], len(content), db,
                                  quality_score=result.get("quality_score"))
                except Exception as re:
                    logger.warning(f"Could not record upload for {fname}: {re}")
                logger.info(f"[CREATE] Accepted {fname} ({len(content)} bytes)")

        if not file_contents and not (source_type == "github" and scm_repo):
            # All files rejected or duplicate — delete project and raise
            db.delete(project)
            db.commit()
            if duplicate_files:
                raise HTTPException(status_code=409, detail={
                    "message": "Duplicate files detected",
                    "duplicate_files": duplicate_files,
                    "rejected_files": rejected_files,
                })
            raise HTTPException(status_code=400, detail={
                "message": "All files were rejected",
                "rejected_files": rejected_files,
            })

        background_tasks.add_task(
            ingest_files_sync,
            project_id=project_id,
            file_contents=file_contents,
            source_type=source_type,
            rag_service=rag_service,
            scm_repo=scm_repo,
            scm_branch=scm_branch,
            scm_token=scm_token,
            indexing_mode=indexing_mode
        )
    else:
        # No files — mark ready immediately
        project.status = "ready"
        db.commit()

    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        domain=project.domain,
        tags=project.tags.split(",") if project.tags else [],
        environment=project.environment,
        source_type=project.source_type,
        scm_provider=project.scm_provider,
        scm_repo=project.scm_repo,
        scm_branch=project.scm_branch,
        status=project.status,
        file_count=project.file_count,
        created_at=project.created_at,
        updated_at=project.updated_at
    )


@router.get("/api/projects", response_model=List[ProjectResponse])
async def list_projects(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[str] = Query(None)
):
    """List all projects with pagination"""
    db = next(get_db())

    query = db.query(Project)

    if status:
        query = query.filter(Project.status == status)

    # Sort by newest first
    projects = query.order_by(Project.created_at.desc()).offset(skip).limit(limit).all()

    return [
        ProjectResponse(
            id=p.id,
            name=p.name,
            description=p.description,
            domain=p.domain,
            tags=p.tags.split(",") if p.tags else [],
            environment=p.environment,
            source_type=p.source_type,
            scm_provider=p.scm_provider,
            scm_repo=p.scm_repo,
            scm_branch=p.scm_branch,
            status=p.status,
            file_count=p.file_count,
            created_at=p.created_at,
            updated_at=p.updated_at
        )
        for p in projects
    ]


@router.get("/api/projects/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str):
    """Get project details"""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        domain=project.domain,
        tags=project.tags.split(",") if project.tags else [],
        environment=project.environment,
        source_type=project.source_type,
        scm_provider=project.scm_provider,
        scm_repo=project.scm_repo,
        scm_branch=project.scm_branch,
        status=project.status,
        file_count=project.file_count,
        created_at=project.created_at,
        updated_at=project.updated_at
    )


@router.delete("/api/projects/{project_id}")
async def delete_project(project_id: str):
    """Delete a project and all associated data"""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Delete associated data
    db.query(DocumentChunk).filter(DocumentChunk.project_id == project_id).delete()
    db.query(AnalysisResult).filter(AnalysisResult.project_id == project_id).delete()
    db.query(ChatMessage).filter(ChatMessage.project_id == project_id).delete()
    db.query(KnowledgeBase).filter(KnowledgeBase.project_id == project_id).delete()

    # Delete project
    db.delete(project)
    db.commit()

    # Cleanup RAG vector store
    rag_service.delete_project(project_id)

    return {"message": "Project deleted successfully"}


@router.post("/api/projects/{project_id}/files")
async def add_files_to_project(
    project_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """
    Add additional files to an existing project (Append/Incremental Mode).
    This adds new documents to the existing knowledge base without replacing it.
    """
    form = await request.form()
    files: List = [v for v in form.getlist("files") if isinstance(v, StarletteUploadFile)]
    ad_hoc_content: Optional[str] = form.get("ad_hoc_content") or None
    supporting_files: List = [v for v in form.getlist("supporting_files") if isinstance(v, StarletteUploadFile)]
    supporting_types: List[str] = [str(v) for v in form.getlist("supporting_types")]
    supporting_priorities: List[str] = [str(v) for v in form.getlist("supporting_priorities")]

    db = next(get_db())

    # Verify project exists
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    # Store additional ad-hoc content
    if ad_hoc_content and ad_hoc_content.strip():
        knowledge_entry = KnowledgeBase(
            id=str(uuid.uuid4()),
            project_id=project_id,
            title="Ad-hoc Business Context (Appended)",
            content=ad_hoc_content,
            doc_type="business_context",
            priority=100,
            source="user_input_append",
            created_at=datetime.utcnow()
        )
        db.add(knowledge_entry)
        db.commit()
        logger.info(f"Stored additional ad-hoc content for project {project_id}")

    # Process additional supporting documents
    if supporting_files:
        types_list = supporting_types or []
        priorities_list = supporting_priorities or []

        VIDEO_EXTS = {'.mp4', '.mov', '.avi', '.webm', '.mkv', '.m4v'}
        DOC_EXTS = {'.pptx', '.ppt', '.pdf', '.docx', '.doc', '.xlsx', '.xls'}

        for idx, sup_file in enumerate(supporting_files):
            content = await sup_file.read()
            doc_type = types_list[idx] if idx < len(types_list) else "general"
            priority = priorities_list[idx] if idx < len(priorities_list) else "medium"
            priority_map = {"low": 10, "medium": 50, "high": 100}
            priority_num = priority_map.get(priority, 50)

            fname = sup_file.filename or ""
            ext = Path(fname).suffix.lower()

            if ext in VIDEO_EXTS:
                stored_fn = f"{project_id}_{fname}"
                media_dest = MEDIA_DIR / stored_fn
                media_dest.write_bytes(content)
                content_text = (
                    f"[Video Recording: {fname}]\n"
                    f"URL: /media/{stored_fn}\n"
                    f"Size: {len(content):,} bytes"
                )
                logger.info(f"Stored video {fname} → {media_dest}")
            elif ext in DOC_EXTS:
                try:
                    chunks = parse_document_bytes(content, fname)
                    content_text = "\n\n".join(
                        c.get('content', '') for c in chunks if c.get('content')
                    ) if chunks else f"[{ext.upper()} file: {fname} — no content extracted]"
                except Exception as ex:
                    logger.warning(f"Could not extract text from {fname}: {ex}")
                    content_text = f"[{ext.upper()} file: {fname} — extraction failed]"
            else:
                try:
                    content_text = content.decode('utf-8')
                except UnicodeDecodeError:
                    content_text = f"[Binary file: {fname}]"

            knowledge_entry = KnowledgeBase(
                id=str(uuid.uuid4()),
                project_id=project_id,
                title=fname,
                content=content_text,
                doc_type=doc_type,
                priority=priority_num,
                source=f"uploaded_append:{fname}",
                created_at=datetime.utcnow()
            )
            db.add(knowledge_entry)
            logger.info(f"Stored supporting doc {fname} ({doc_type}, {priority}) for append")

        db.commit()

    # ── Upload guard: token auth, size/type, duplicate detection ────────────────
    from upload_guard import preflight, record_upload
    upload_token = request.headers.get("X-Upload-Token")
    duplicate_actions: dict = {}  # filename → action (skip|replace|version)
    raw_actions_str = form.get("duplicate_actions") or ""
    if raw_actions_str:
        import json as _json
        try:
            duplicate_actions = _json.loads(raw_actions_str)
        except Exception:
            pass

    file_contents = []
    rejected_files = []
    duplicate_files = []
    accepted_hashes = {}  # filename → hash for recording after ingest

    for file in files:
        content = await file.read()
        fname = file.filename or "unknown"
        action = duplicate_actions.get(fname)

        result = preflight(
            filename=fname,
            content=content,
            project_id=project_id,
            db=db,
            upload_token=upload_token,
            duplicate_action=action,
        )

        if not result["allowed"]:
            if result.get("code") == "duplicate_pending":
                duplicate_files.append({
                    "filename": fname,
                    "duplicate": result["duplicate"],
                })
                logger.info(f"Duplicate pending user decision: {fname}")
            else:
                rejected_files.append({
                    "filename": fname,
                    "reason": result.get("reason", "rejected"),
                    "code": result.get("code"),
                })
                logger.info(f"File rejected: {fname} — {result.get('reason')}")
            continue

        file_contents.append({
            'filename': fname,
            'content': content,
            'file_hash': result["file_hash"],
            'quality_score': result.get("quality_score"),
        })
        accepted_hashes[fname] = (result["file_hash"], len(content), result.get("quality_score"))
        logger.info(f"Accepted: {fname} ({len(content)} bytes, hash={result['file_hash'][:8]}…)")

    # If all files are duplicates awaiting decisions, return without processing
    if duplicate_files and not file_contents:
        return {
            "message": "Duplicate files detected — user action required",
            "project_id": project_id,
            "duplicate_files": duplicate_files,
            "rejected_files": rejected_files,
            "files_queued": 0,
        }

    if not file_contents and not duplicate_files:
        if rejected_files:
            raise HTTPException(status_code=400, detail={
                "message": "All files were rejected",
                "rejected_files": rejected_files,
            })
        raise HTTPException(status_code=400, detail="No valid files to upload")

    # Record accepted files in uploaded_files table (before background ingest)
    for fname, (fhash, fsize, qscore) in accepted_hashes.items():
        try:
            record_upload(project_id, fname, fhash, fsize, db, quality_score=qscore)
        except Exception as e:
            logger.warning(f"Could not record upload for {fname}: {e}")

    # Process files in background with append mode
    background_tasks.add_task(
        ingest_files_sync,
        project_id=project_id,
        file_contents=file_contents,
        source_type="files",
        rag_service=rag_service,
        scm_repo=None,
        scm_branch=None,
        scm_token=None,
        indexing_mode="append"
    )

    return {
        "message": f"Adding {len(file_contents)} file(s) to project",
        "project_id": project_id,
        "files_queued": len(file_contents),
        "rejected_files": rejected_files,
        "duplicate_files": duplicate_files,
    }


@router.get("/api/projects/{project_id}/tech-stack")
async def get_tech_stack(project_id: str):
    """Deep tech stack analysis: LOC per language (%), cyclomatic complexity, integrations, entry points."""
    from services import tech_stack_service
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.project_id == project_id
    ).all()

    if not chunks:
        return {
            "languages": [],
            "total_lines": 0,
            "total_files": 0,
            "complexity": {"average": 0, "distribution": {"low": 0, "medium": 0, "high": 0, "critical": 0}, "total_files": 0, "hotspots": []},
            "integrations": [],
            "entry_points": [],
        }

    result = tech_stack_service.analyze(chunks)
    return result


@router.get("/api/projects/{project_id}/files")
async def list_project_files(project_id: str):
    """List all unique files indexed for a project."""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Use SQL aggregation — avoids loading all chunk content into Python memory
    from sqlalchemy import func
    rows = db.query(
        DocumentChunk.file_path,
        DocumentChunk.language,
        func.count(DocumentChunk.id).label("chunk_count"),
        func.sum(func.length(DocumentChunk.content)).label("total_chars"),
        func.min(DocumentChunk.created_at).label("uploaded_at"),
    ).filter(
        DocumentChunk.project_id == project_id
    ).group_by(
        DocumentChunk.file_path, DocumentChunk.language
    ).all()

    SUPPORTING_EXTS = {
        "pdf", "docx", "doc", "pptx", "ppt", "xlsx", "xls",
        "md", "rst", "adoc", "txt", "rtf", "log", "transcript",
        "png", "jpg", "jpeg", "gif", "svg", "bmp", "tiff",
    }

    file_map = {}
    for row in rows:
        fp = row.file_path or "unknown"
        if fp in file_map:
            # same file split across multiple languages (rare) — merge
            file_map[fp]["chunk_count"] += row.chunk_count
            file_map[fp]["size_bytes"]  += int(row.total_chars or 0)
            continue
        ext = Path(fp).suffix.lstrip(".").lower() if fp else ""
        category = "Supporting Document" if ext in SUPPORTING_EXTS else "Code"
        # Estimate line count: avg ~80 chars/line
        size_bytes = int(row.total_chars or 0)
        line_count = max(1, size_bytes // 80)
        file_map[fp] = {
            "file_path":   fp,
            "file_name":   Path(fp).name if fp else "unknown",
            "language":    row.language or "unknown",
            "file_type":   Path(fp).suffix if fp else "",
            "category":    category,
            "chunk_count": row.chunk_count,
            "line_count":  line_count,
            "size_bytes":  size_bytes,
            "uploaded_at": row.uploaded_at.isoformat() if row.uploaded_at else None,
        }

    files = sorted(file_map.values(), key=lambda x: x["file_name"])
    return {"files": files, "total_files": len(files)}


@router.get("/api/projects/{project_id}/processing-log")
async def get_processing_log(project_id: str):
    """Return the live upload/processing log lines for a project."""
    db = next(get_db())
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    lines = upload_logs.get(project_id, [])
    return {
        "project_id": project_id,
        "status": project.status,
        "file_count": project.file_count,
        "lines": lines,
    }


@router.post("/api/projects/{project_id}/reindex")
async def reindex_project(project_id: str, background_tasks: BackgroundTasks):
    """Re-run RAG indexing from chunks already stored in the DB (no re-upload needed)."""
    db = next(get_db())
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    chunks = db.query(DocumentChunk).filter(DocumentChunk.project_id == project_id).all()
    if not chunks:
        return {"message": "No chunks in DB — please upload files first", "chunks": 0}

    doc_texts = [
        {
            "content": d.content,
            "file_path": d.file_path,
            "file_name": Path(d.file_path or "").name,
            "language": d.language or "",
            "category": (d.chunk_metadata or {}).get("category", ""),
            "chunk_index": d.chunk_index or 0,
        }
        for d in chunks
    ]

    def _do_reindex():
        try:
            rag_service.add_documents(project_id, doc_texts, append=False)
            logger.info(f"Reindex complete for project {project_id}: {len(doc_texts)} docs")
        except Exception as e:
            logger.error(f"Reindex failed for project {project_id}: {e}", exc_info=True)

    background_tasks.add_task(_do_reindex)
    return {"message": f"Reindexing {len(chunks)} chunks in the background", "chunks": len(chunks)}
