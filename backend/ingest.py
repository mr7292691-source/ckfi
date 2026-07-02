"""
File ingestion pipeline for Code Knowledge Fabric Engine.

Handles parsing uploaded files, ZIP archives, and GitHub repos,
then persisting chunks to the database and building the RAG index.
"""

import json
import logging
import os
import shutil
import tempfile
import uuid
import zipfile as _zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import UploadFile

from code_analyzer import CodeAnalyzer, GitHubIntegration
from cobol_parser import parse_cobol_bytes
from database import DocumentChunk, Project, UploadedFile, get_db
from document_parser import is_document, parse_document_bytes
from tandem_parser import parse_tandem_bytes
from state import upload_log

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


# ── Utilities ─────────────────────────────────────────────────────────────────

def safe_metadata(raw: Any) -> Dict:
    """Return a JSON-serialisable copy of a metadata dict."""
    try:
        return json.loads(json.dumps(raw if isinstance(raw, dict) else {}, default=str))
    except Exception:
        return {}


# ── File routing ──────────────────────────────────────────────────────────────

def process_file_bytes(
    content: bytes,
    filename: str,
    analyzer: CodeAnalyzer,
) -> List[Dict[str, Any]]:
    """Route a single file's bytes to the right parser and return document chunks."""
    ext = Path(filename).suffix.lower()

    if ext in ('.cob', '.cbl', '.cpy', '.cobol', '.cob2'):
        chunks = parse_cobol_bytes(content, filename)
        logger.info(f"COBOL parser: {len(chunks)} chunks from {filename}")
        return chunks

    if ext in ('.tal', '.tacl', '.macro', '.g'):
        chunks = parse_tandem_bytes(content, filename)
        logger.info(f"Tandem parser: {len(chunks)} chunks from {filename}")
        return chunks

    if is_document(filename):
        chunks = parse_document_bytes(content, filename)
        logger.info(f"Document parser: {len(chunks)} chunks from {filename}")
        return chunks

    content_text = content.decode('utf-8', errors='ignore')
    if not content_text.strip():
        return []
    metadata = analyzer._extract_metadata(content_text, filename, ext)
    chunks = analyzer._chunk_content(content_text, filename, metadata)
    logger.info(f"Code analyzer: {len(chunks)} chunks from {filename}")
    return chunks


# ── DB + RAG persistence ──────────────────────────────────────────────────────

def store_and_index_chunks(
    project_id: str,
    all_chunks: List[Dict[str, Any]],
    indexing_mode: str,
    db: Any,
    project: Any,
    rag_service: Any,
) -> int:
    """Persist chunks to DB and trigger RAG indexing. Returns unique file count."""
    if not all_chunks:
        logger.warning(f"No chunks to store for project {project_id}")
        return 0

    stored = 0
    BATCH = 200
    for i in range(0, len(all_chunks), BATCH):
        batch = all_chunks[i: i + BATCH]
        for chunk_data in batch:
            try:
                chunk = DocumentChunk(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    content=chunk_data.get('content', ''),
                    file_path=chunk_data.get('file_path', ''),
                    file_type=chunk_data.get(
                        'file_type',
                        Path(chunk_data.get('file_path', '') or '').suffix
                    ),
                    language=chunk_data.get('language'),
                    chunk_index=chunk_data.get('chunk_index', 0),
                    chunk_metadata=safe_metadata(chunk_data.get('metadata', {})),
                    created_at=datetime.utcnow(),
                )
                db.add(chunk)
                stored += 1
            except Exception as ce:
                logger.warning(f"Skipping chunk from {chunk_data.get('file_path', '?')}: {ce}")
        try:
            db.commit()
        except Exception as dbe:
            logger.error(f"DB commit error for batch {i // BATCH}: {dbe}", exc_info=True)
            db.rollback()

    logger.info(f"Stored {stored}/{len(all_chunks)} chunks for project {project_id}")

    unique_files = db.query(DocumentChunk.file_path).filter(
        DocumentChunk.project_id == project_id
    ).distinct().count()

    if stored > 0:
        db_chunks = db.query(DocumentChunk).filter(
            DocumentChunk.project_id == project_id
        ).all()
        doc_texts = [
            {
                'content': d.content,
                'file_path': d.file_path,
                'file_name': Path(d.file_path or '').name,
                'language': d.language or '',
                'category': (d.chunk_metadata or {}).get('category', ''),
                'chunk_index': d.chunk_index or 0,
            }
            for d in db_chunks
        ]
        try:
            append_mode = indexing_mode == "append"
            rag_service.add_documents(project_id, doc_texts, append=append_mode)
            logger.info(f"RAG indexing complete: {len(doc_texts)} docs for project {project_id}")
        except Exception as re:
            logger.error(f"RAG indexing failed (DB chunks saved): {re}", exc_info=True)

    return unique_files


# ── Background ingestion task ─────────────────────────────────────────────────

def ingest_files_sync(
    project_id: str,
    file_contents: List[Dict[str, Any]],
    source_type: str,
    rag_service: Any,
    scm_repo: Optional[str] = None,
    scm_branch: Optional[str] = None,
    scm_token: Optional[str] = None,
    indexing_mode: str = "initial",
) -> None:
    """
    Synchronous background task: parse uploaded files and index them.
    Runs in a thread pool via ``state.executor``.
    """
    upload_log(project_id, f"Starting — {len(file_contents)} file(s), source={source_type}, mode={indexing_mode}")

    db = next(get_db())
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        upload_log(project_id, "ERROR: project not found in DB — aborting")
        return

    try:
        project.status = "processing"
        db.commit()
        upload_log(project_id, "Status → processing")

        analyzer = CodeAnalyzer()
        all_chunks: List[Dict[str, Any]] = []

        # ── GitHub ──────────────────────────────────────────────────────
        if source_type == "github" and scm_repo:
            upload_log(project_id, f"Cloning GitHub repo: {scm_repo} ({scm_branch or 'main'})")
            try:
                chunks = analyzer.analyze_github_repo(scm_repo, scm_branch, scm_token)
                all_chunks.extend(chunks)
                upload_log(project_id, f"GitHub clone done — {len(chunks)} chunks")
            except Exception as e:
                upload_log(project_id, f"ERROR cloning GitHub: {e}")
                raise

        # ── ZIP upload ───────────────────────────────────────────────────
        elif source_type == "zip" and file_contents:
            for file_data in file_contents:
                filename = file_data['filename']
                content: bytes = file_data['content']
                ext = Path(filename).suffix.lower()

                if ext == '.zip':
                    zip_path = UPLOAD_DIR / f"{project_id}_{filename}"
                    upload_log(project_id, f"Extracting ZIP: {filename} ({len(content):,} bytes)")
                    try:
                        with open(zip_path, "wb") as f:
                            f.write(content)

                        temp_dir = tempfile.mkdtemp(prefix="ckfe_zip_")
                        file_count_in_zip = 0
                        try:
                            with _zipfile.ZipFile(str(zip_path), 'r') as zf:
                                zf.extractall(temp_dir)

                            for root, dirs, files in os.walk(temp_dir):
                                dirs[:] = [d for d in dirs if d not in analyzer.IGNORE_DIRS]
                                for fname in files:
                                    fpath = os.path.join(root, fname)
                                    rel_name = os.path.relpath(fpath, temp_dir)
                                    try:
                                        fsize = os.path.getsize(fpath)
                                        if fsize > analyzer.MAX_FILE_SIZE:
                                            upload_log(project_id, f"  SKIP (too large): {rel_name} ({fsize:,} bytes)")
                                            continue
                                        with open(fpath, 'rb') as fh:
                                            fbytes = fh.read()
                                        chunks = process_file_bytes(fbytes, rel_name, analyzer)
                                        for c in chunks:
                                            c['file_path'] = rel_name
                                        if chunks:
                                            all_chunks.extend(chunks)
                                            file_count_in_zip += 1
                                            upload_log(project_id, f"  ✓ {rel_name} → {len(chunks)} chunk(s)")
                                    except Exception as fe:
                                        upload_log(project_id, f"  SKIP {rel_name}: {fe}")
                        finally:
                            shutil.rmtree(temp_dir, ignore_errors=True)
                        upload_log(project_id, f"ZIP done — {file_count_in_zip} files processed")
                    except Exception as ze:
                        upload_log(project_id, f"ERROR processing ZIP {filename}: {ze}")
                    finally:
                        if zip_path.exists():
                            zip_path.unlink(missing_ok=True)
                else:
                    try:
                        chunks = process_file_bytes(content, filename, analyzer)
                        all_chunks.extend(chunks)
                        upload_log(project_id, f"  ✓ {filename} → {len(chunks)} chunk(s)")
                    except Exception as fe:
                        upload_log(project_id, f"  SKIP {filename}: {fe}")

        # ── Individual files ─────────────────────────────────────────────
        else:
            import hashlib
            upload_log(project_id, f"Processing {len(file_contents)} individual file(s)")
            for file_data in file_contents:
                filename = file_data['filename']
                content: bytes = file_data['content']
                try:
                    chunks = process_file_bytes(content, filename, analyzer)
                    all_chunks.extend(chunks)
                    upload_log(project_id, f"  ✓ {filename} ({len(content):,} bytes) → {len(chunks)} chunk(s)")

                    # Record in uploaded_files for duplicate detection (idempotent)
                    file_hash = file_data.get('file_hash') or hashlib.sha256(content).hexdigest()
                    existing_rec = db.query(UploadedFile).filter(
                        UploadedFile.project_id == project_id,
                        UploadedFile.file_hash == file_hash,
                    ).first()
                    if not existing_rec:
                        rec = UploadedFile(
                            id=str(uuid.uuid4()),
                            project_id=project_id,
                            file_name=filename,
                            file_path=filename,
                            file_hash=file_hash,
                            file_size=len(content),
                            file_type=Path(filename).suffix.lower(),
                            version=1,
                            status="indexed",
                            quality_score=file_data.get('quality_score'),
                            created_at=datetime.utcnow(),
                        )
                        db.add(rec)
                        db.commit()

                except Exception as fe:
                    upload_log(project_id, f"  SKIP {filename}: {fe}")

        upload_log(project_id, f"Total chunks extracted: {len(all_chunks)}")
        upload_log(project_id, "Saving chunks to database…")

        unique_files = store_and_index_chunks(
            project_id, all_chunks, indexing_mode, db, project, rag_service
        )
        upload_log(project_id, f"Stored {len(all_chunks)} chunks from {unique_files} file(s)")
        upload_log(project_id, "Building FAISS vector index (OpenAI embeddings)…")

        project.file_count = unique_files
        project.status = "ready"
        project.updated_at = datetime.utcnow()
        db.commit()
        upload_log(project_id, f"✅ DONE — {unique_files} file(s) indexed and ready")

    except Exception as e:
        upload_log(project_id, f"❌ Fatal error: {e}")
        try:
            saved = db.query(DocumentChunk).filter(
                DocumentChunk.project_id == project_id
            ).count()
            project.file_count = saved
            project.status = "ready"
            db.commit()
        except Exception:
            pass
