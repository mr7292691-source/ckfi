"""Chat routes."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from database import ChatMessage, Project, get_db
from models import ChatRequest, ChatResponse
from services import rag_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Chat with AI about the codebase - supports code/db/system modes"""
    db = next(get_db())

    # Verify project exists
    project = db.query(Project).filter(Project.id == request.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status != "ready":
        raise HTTPException(
            status_code=400,
            detail=f"Project is not ready. Current status: {project.status}"
        )

    # Get chat history for context
    history = db.query(ChatMessage).filter(
        ChatMessage.project_id == request.project_id
    ).order_by(ChatMessage.created_at.desc()).limit(10).all()

    chat_history = [
        {"role": msg.role, "content": msg.content}
        for msg in reversed(history)
    ]

    # Generate response with mode
    response = rag_service.generate_response(
        project_id=request.project_id,
        query=request.message,
        mode=request.mode,  # NEW: code, db, or system
        chat_history=chat_history
    )

    # Store messages
    user_msg = ChatMessage(
        id=str(uuid.uuid4()),
        project_id=request.project_id,
        role="user",
        content=request.message,
        mode=request.mode,  # NEW
        chat_metadata=request.context or {},
        created_at=datetime.utcnow()
    )

    # Convert numpy floats to Python floats for JSON serialization
    def _sanitize_sources(sources):
        result = []
        for s in sources:
            result.append({k: float(v) if hasattr(v, '__float__') and not isinstance(v, str) else v
                           for k, v in s.items()})
        return result

    assistant_msg = ChatMessage(
        id=str(uuid.uuid4()),
        project_id=request.project_id,
        role="assistant",
        content=response['response'],
        mode=request.mode,  # NEW
        chat_metadata={
            'sources': _sanitize_sources(response.get('sources', [])),
            'suggestions': response.get('suggestions', [])
        },
        created_at=datetime.utcnow()
    )

    db.add(user_msg)
    db.add(assistant_msg)
    db.commit()

    return ChatResponse(
        response=response['response'],
        sources=response.get('sources', []),
        suggestions=response.get('suggestions', []),
        mode=request.mode
    )


@router.get("/api/projects/{project_id}/chat-history")
async def get_chat_history(
    project_id: str,
    limit: int = Query(50, ge=1, le=500)
):
    """Get chat history for a project"""
    db = next(get_db())

    messages = db.query(ChatMessage).filter(
        ChatMessage.project_id == project_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()

    return [
        {
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "mode": msg.mode,  # NEW
            "metadata": msg.chat_metadata if hasattr(msg, 'chat_metadata') else {},
            "created_at": msg.created_at.isoformat()
        }
        for msg in reversed(messages)
    ]
