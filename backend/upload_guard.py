"""
Upload Guard — centralised validation for file uploads.

Enforces:
  1. Token-based access control (X-Upload-Token header)
  2. File size limits
  3. File type whitelist
  4. SHA-256 duplicate detection (same project + cross-project)
  5. LLM content quality gate (optional, configurable threshold)
"""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Configuration from env ────────────────────────────────────────────────────

UPLOAD_TOKEN         = os.getenv("UPLOAD_TOKEN", "").strip()
MAX_UPLOAD_SIZE_MB   = float(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))
QUALITY_THRESHOLD    = float(os.getenv("UPLOAD_QUALITY_THRESHOLD", "0"))
_ALLOWED_RAW         = os.getenv("ALLOWED_UPLOAD_EXTENSIONS", "").strip()

# Default allowed extensions (combined code + document set)
_DEFAULT_EXTENSIONS = {
    # Documents
    ".pdf", ".docx", ".doc", ".pptx", ".ppt", ".rtf", ".txt", ".log", ".transcript", ".md", ".rst",
    # Code — compiled languages
    ".py", ".java", ".kt", ".scala", ".cs", ".vb", ".go", ".rs", ".swift", ".c", ".h", ".cpp", ".hpp",
    # Code — web
    ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".php", ".rb",
    # Code — legacy
    ".cob", ".cbl", ".cpy", ".cobol", ".cob2", ".tal", ".tacl", ".macro",
    ".rpg", ".rpgle", ".sqlrpgle", ".clle", ".clp", ".jcl", ".pli", ".pl1", ".abap",
    # Config/data
    ".json", ".yaml", ".yml", ".xml", ".toml", ".ini", ".conf", ".properties", ".env",
    # SQL
    ".sql", ".ddl", ".dml", ".prc", ".pkb", ".pks",
    # Scripts
    ".sh", ".bash", ".ps1", ".bat", ".cmd",
    # Infrastructure
    ".tf", ".bicep",
    # Archives
    ".zip",
}

ALLOWED_EXTENSIONS = (
    {f".{e.strip().lstrip('.')}" for e in _ALLOWED_RAW.split(",") if e.strip()}
    if _ALLOWED_RAW else _DEFAULT_EXTENSIONS
)

MAX_UPLOAD_BYTES = int(MAX_UPLOAD_SIZE_MB * 1024 * 1024)


# ── Result dataclasses (plain dicts for simplicity) ───────────────────────────

def _ok(**kwargs) -> Dict[str, Any]:
    return {"allowed": True, **kwargs}

def _reject(reason: str, code: str = "rejected") -> Dict[str, Any]:
    return {"allowed": False, "reason": reason, "code": code}


# ── Token auth ────────────────────────────────────────────────────────────────

def check_upload_token(token: Optional[str]) -> Dict[str, Any]:
    """Return ok/reject based on X-Upload-Token header value."""
    if not UPLOAD_TOKEN:
        return _ok()   # auth disabled
    if not token:
        return _reject("Upload token required. Set X-Upload-Token header.", "unauthorized")
    if token.strip() != UPLOAD_TOKEN:
        return _reject("Invalid upload token.", "unauthorized")
    return _ok()


# ── File size + type ──────────────────────────────────────────────────────────

def check_file(filename: str, size_bytes: int) -> Dict[str, Any]:
    """Validate file extension and size."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return _reject(
            f"File type '{ext}' is not allowed. Permitted: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            "unsupported_type"
        )
    if size_bytes > MAX_UPLOAD_BYTES:
        mb = size_bytes / (1024 * 1024)
        return _reject(
            f"File '{filename}' is {mb:.1f} MB, exceeds limit of {MAX_UPLOAD_SIZE_MB} MB.",
            "too_large"
        )
    return _ok()


# ── SHA-256 hash ──────────────────────────────────────────────────────────────

def compute_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def check_duplicate(
    file_hash: str,
    project_id: str,
    filename: str,
    db: Any,
) -> Dict[str, Any]:
    """
    Check for duplicates by SHA-256 hash (primary) and by file path (fallback
    for files uploaded before hash tracking was introduced).
    Returns allowed=True always — caller decides the action (skip/replace/version).
    """
    from database import DocumentChunk, UploadedFile

    # Primary: hash match in uploaded_files for same project
    existing = db.query(UploadedFile).filter(
        UploadedFile.project_id == project_id,
        UploadedFile.file_hash == file_hash,
        UploadedFile.status != "replaced",
    ).first()

    if existing:
        return {
            "allowed": True,
            "duplicate": {
                "scope": "same_project",
                "existing_file": existing.file_name,
                "existing_version": existing.version,
                "uploaded_at": existing.created_at.isoformat() if existing.created_at else None,
                "file_hash": file_hash,
            }
        }

    # Fallback: same filename already indexed in DocumentChunk for this project
    # (catches files uploaded before hash tracking was added)
    chunk_match = db.query(DocumentChunk).filter(
        DocumentChunk.project_id == project_id,
        DocumentChunk.file_path == filename,
    ).first()

    if chunk_match:
        return {
            "allowed": True,
            "duplicate": {
                "scope": "same_project",
                "existing_file": filename,
                "existing_version": 1,
                "uploaded_at": chunk_match.created_at.isoformat() if chunk_match.created_at else None,
                "file_hash": file_hash,
                "detected_by": "filename",
            }
        }

    # Cross-project: same hash in a different project (warning only)
    cross = db.query(UploadedFile).filter(
        UploadedFile.file_hash == file_hash,
        UploadedFile.project_id != project_id,
        UploadedFile.status != "replaced",
    ).first()

    if cross:
        return {
            "allowed": True,
            "duplicate": {
                "scope": "cross_project",
                "existing_file": cross.file_name,
                "other_project_id": cross.project_id,
                "file_hash": file_hash,
                "warning": "This exact file exists in another project.",
            }
        }

    return {"allowed": True, "duplicate": None}


def record_upload(
    project_id: str,
    filename: str,
    file_hash: str,
    file_size: int,
    db: Any,
    version: int = 1,
    status: str = "indexed",
    quality_score: Optional[float] = None,
) -> Any:
    """Persist an UploadedFile record after successful ingest."""
    import uuid
    from datetime import datetime
    from database import UploadedFile

    record = UploadedFile(
        id=str(uuid.uuid4()),
        project_id=project_id,
        file_name=filename,
        file_path=filename,
        file_hash=file_hash,
        file_size=file_size,
        file_type=Path(filename).suffix.lower(),
        version=version,
        status=status,
        quality_score=quality_score,
        created_at=datetime.utcnow(),
    )
    db.add(record)
    db.commit()
    return record


def mark_replaced(file_hash: str, project_id: str, db: Any) -> None:
    """Mark existing file as replaced (for Replace duplicate action)."""
    from database import UploadedFile
    existing = db.query(UploadedFile).filter(
        UploadedFile.project_id == project_id,
        UploadedFile.file_hash == file_hash,
        UploadedFile.status == "indexed",
    ).all()
    for rec in existing:
        rec.status = "replaced"
    db.commit()


# ── LLM quality gate ──────────────────────────────────────────────────────────

def check_quality(content: bytes, filename: str) -> Dict[str, Any]:
    """
    Run a lightweight LLM pass to score document quality (0-100).
    Returns allowed=False if score < QUALITY_THRESHOLD.
    Only runs if UPLOAD_QUALITY_THRESHOLD > 0.
    """
    if QUALITY_THRESHOLD <= 0:
        return _ok(quality_score=None)

    try:
        from llm_provider import get_llm
        from langchain_core.messages import HumanMessage

        # Use up to 3000 chars of content for quality assessment
        ext = Path(filename).suffix.lower()
        if ext in ('.pdf', '.docx', '.doc'):
            sample = content[:5000].decode('utf-8', errors='ignore')
        else:
            sample = content[:3000].decode('utf-8', errors='ignore')

        llm = get_llm(model="gpt-4o-mini", temperature=0.0, timeout=30)
        prompt = f"""Rate the quality and relevance of this document for a knowledge base on a scale of 0-100.

File: {filename}
Content sample:
---
{sample}
---

Respond with ONLY a JSON object: {{"score": <0-100>, "reason": "<one sentence>"}}

Score guide:
- 90-100: High-quality technical document with clear, substantive content
- 70-89: Useful document with good content, minor issues
- 50-69: Average quality, some useful content mixed with noise
- 30-49: Low quality, mostly boilerplate, templates, or irrelevant content
- 0-29: Junk, empty, corrupt, or completely irrelevant"""

        import json, re
        response = llm.invoke([HumanMessage(content=prompt)])
        raw = (response.content if hasattr(response, 'content') else str(response)).strip()
        raw = re.sub(r'^```(?:json)?\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        data = json.loads(raw)
        score = float(data.get("score", 50))
        reason = data.get("reason", "")

        logger.info(f"Quality gate: {filename} scored {score:.0f}/100 — {reason}")

        if score < QUALITY_THRESHOLD:
            return _reject(
                f"Document quality score {score:.0f}/100 is below threshold {QUALITY_THRESHOLD:.0f}. {reason}",
                "quality_rejected"
            )
        return _ok(quality_score=score, quality_reason=reason)

    except Exception as e:
        logger.warning(f"Quality gate failed for {filename}: {e} — allowing upload")
        return _ok(quality_score=None)


# ── Combined pre-flight check ─────────────────────────────────────────────────

def preflight(
    filename: str,
    content: bytes,
    project_id: str,
    db: Any,
    upload_token: Optional[str] = None,
    duplicate_action: Optional[str] = None,   # skip | replace | version | None
) -> Dict[str, Any]:
    """
    Run all checks for a single file. Returns a result dict:
      {
        allowed: bool,
        reason: str (if not allowed),
        code: str (if not allowed),
        file_hash: str,
        duplicate: dict | None,
        quality_score: float | None,
        action_taken: str | None   # skip | replace | version
      }
    """
    # 1. Token auth
    auth = check_upload_token(upload_token)
    if not auth["allowed"]:
        return auth

    # 2. File type + size
    file_check = check_file(filename, len(content))
    if not file_check["allowed"]:
        return file_check

    # 3. Hash + duplicate detection
    file_hash = compute_hash(content)
    dup_result = check_duplicate(file_hash, project_id, filename, db)
    duplicate = dup_result.get("duplicate")

    # Handle duplicate based on caller-supplied action
    if duplicate and duplicate["scope"] == "same_project":
        action = (duplicate_action or "").lower()
        if action == "skip":
            return {"allowed": False, "reason": f"Skipped — file already exists as '{duplicate['existing_file']}'",
                    "code": "duplicate_skipped", "file_hash": file_hash, "duplicate": duplicate}
        elif action == "replace":
            mark_replaced(file_hash, project_id, db)
            # Also delete old chunks from DB + re-index will happen via ingest
            from database import DocumentChunk
            db.query(DocumentChunk).filter(
                DocumentChunk.project_id == project_id,
                DocumentChunk.file_path == duplicate["existing_file"],
            ).delete(synchronize_session=False)
            db.commit()
            logger.info(f"Replace: deleted old chunks for {duplicate['existing_file']} in project {project_id}")
            return {"allowed": True, "file_hash": file_hash, "duplicate": duplicate,
                    "action_taken": "replace", "quality_score": None}
        elif action == "version":
            # Will be indexed alongside the old version
            return {"allowed": True, "file_hash": file_hash, "duplicate": duplicate,
                    "action_taken": "version", "quality_score": None}
        else:
            # No action specified — return duplicate info so UI can ask
            return {"allowed": False, "reason": "duplicate", "code": "duplicate_pending",
                    "file_hash": file_hash, "duplicate": duplicate}

    # 4. Quality gate
    quality = check_quality(content, filename)
    if not quality["allowed"]:
        return {**quality, "file_hash": file_hash, "duplicate": None}

    return {
        "allowed": True,
        "file_hash": file_hash,
        "duplicate": duplicate,   # may be cross-project warning
        "quality_score": quality.get("quality_score"),
        "action_taken": None,
    }
