"""Media upload and management routes."""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from models import MediaItemResponse

logger = logging.getLogger(__name__)

router = APIRouter()

MEDIA_DIR = Path("media")
MEDIA_DIR.mkdir(exist_ok=True)

ALLOWED_MEDIA_EXTENSIONS = {
    # Videos
    '.mp4', '.mov', '.avi', '.webm', '.mkv', '.m4v',
    # Presentations
    '.pptx', '.ppt', '.pdf',
    # Documents
    '.docx', '.doc',
}


def _media_type_from_ext(ext: str) -> str:
    if ext in {'.mp4', '.mov', '.avi', '.webm', '.mkv', '.m4v'}:
        return 'video'
    if ext in {'.pptx', '.ppt'}:
        return 'presentation'
    return 'document'


def _mime_from_ext(ext: str) -> str:
    mapping = {
        '.mp4': 'video/mp4', '.mov': 'video/quicktime', '.avi': 'video/x-msvideo',
        '.webm': 'video/webm', '.mkv': 'video/x-matroska', '.m4v': 'video/x-m4v',
        '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        '.ppt': 'application/vnd.ms-powerpoint',
        '.pdf': 'application/pdf',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.doc': 'application/msword',
    }
    return mapping.get(ext, 'application/octet-stream')


def _read_media_manifest() -> List[Dict[str, Any]]:
    manifest_path = MEDIA_DIR / "_manifest.json"
    if manifest_path.exists():
        try:
            with open(manifest_path, 'r') as f:
                return json.load(f)
        except Exception:
            return []
    return []


def _write_media_manifest(items: List[Dict[str, Any]]):
    manifest_path = MEDIA_DIR / "_manifest.json"
    with open(manifest_path, 'w') as f:
        json.dump(items, f, indent=2)


@router.get("/api/media", response_model=List[MediaItemResponse])
async def list_media():
    """List all uploaded media files (videos, presentations, documents)"""
    items = _read_media_manifest()
    # Filter to files that still exist on disk
    valid = [i for i in items if (MEDIA_DIR / i['filename']).exists()]
    if len(valid) != len(items):
        _write_media_manifest(valid)
    return [MediaItemResponse(**i) for i in valid]


@router.post("/api/media/upload", response_model=MediaItemResponse)
async def upload_media(
    file: UploadFile = File(...),
    description: Optional[str] = Form(None)
):
    """Upload a video demo or presentation file"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}"
        )

    # Generate unique filename to avoid collisions
    unique_id = str(uuid.uuid4())[:8]
    safe_stem = re.sub(r'[^\w\-]', '_', Path(file.filename).stem)[:60]
    stored_filename = f"{unique_id}_{safe_stem}{ext}"

    # Save to disk
    dest = MEDIA_DIR / stored_filename
    content = await file.read()
    with open(dest, 'wb') as f:
        f.write(content)

    media_item = {
        "filename": stored_filename,
        "original_name": file.filename,
        "media_type": _media_type_from_ext(ext),
        "mime_type": _mime_from_ext(ext),
        "size_bytes": len(content),
        "url": f"/media/{stored_filename}",
        "uploaded_at": datetime.utcnow().isoformat(),
        "description": description or "",
    }

    # Append to manifest
    items = _read_media_manifest()
    items.append(media_item)
    _write_media_manifest(items)

    logger.info(f"Media uploaded: {stored_filename} ({len(content)} bytes)")
    return MediaItemResponse(**media_item)


@router.delete("/api/media/{filename}")
async def delete_media(filename: str):
    """Delete an uploaded media file"""
    # Validate filename (no path traversal)
    if '/' in filename or '\\' in filename or '..' in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    file_path = MEDIA_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    file_path.unlink()

    # Remove from manifest
    items = _read_media_manifest()
    items = [i for i in items if i['filename'] != filename]
    _write_media_manifest(items)

    return {"message": "File deleted successfully"}
