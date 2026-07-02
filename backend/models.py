"""
Pydantic request/response models for Code Knowledge Fabric Engine.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


# ── Project ───────────────────────────────────────────────────────────────────

class ProjectResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    domain: Optional[str]
    tags: Optional[List[str]]
    environment: Optional[str]
    source_type: Optional[str]
    scm_provider: Optional[str]
    scm_repo: Optional[str]
    scm_branch: Optional[str]
    status: str
    file_count: int
    created_at: datetime
    updated_at: datetime


# ── Chat ──────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    project_id: str
    message: str
    mode: str = "system"  # code | db | system
    context: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    response: str
    sources: List[Dict[str, Any]]
    suggestions: Optional[List[str]] = None
    mode: str


# ── Analysis ──────────────────────────────────────────────────────────────────

class AnalysisRequest(BaseModel):
    project_id: str
    analysis_type: str  # brd, frd, user_stories, test_cases, migration_plan, reverse_eng, tdd, db_analysis
    model: str = "gpt-4o"
    options: Optional[Dict[str, Any]] = None
    sme_feedback: Optional[str] = None


class SMEFeedbackRequest(BaseModel):
    feedback: str
    rating: Optional[int] = None  # 1–5 stars


class AnalysisResponse(BaseModel):
    analysis_id: str
    project_id: str
    analysis_type: str
    model: str
    status: str
    result: Optional[Dict[str, Any]]
    token_count: Optional[int]
    cost: Optional[float]
    quality_score: Optional[float]
    error_message: Optional[str]
    created_at: datetime
    progress: Optional[Dict[str, Any]] = None


class ProgressResponse(BaseModel):
    analysis_id: str
    status: str
    current_step: int
    total_steps: int
    current_section: str
    completed_sections: List[str]
    percent_complete: float
    message: str
    eta_seconds: Optional[int] = None


class DeliverableStatusUpdate(BaseModel):
    status: str  # pending | in-progress | complete | failed
    model: Optional[str] = None
    token_count: Optional[int] = None
    cost: Optional[float] = None
    quality_score: Optional[float] = None


# ── Insights ──────────────────────────────────────────────────────────────────

class InsightsResponse(BaseModel):
    code_hotspots: List[Dict[str, Any]]
    db_optimizations: List[Dict[str, Any]]
    modernization_recommendations: List[Dict[str, Any]]
    tech_stack_analysis: Dict[str, Any]


# ── Media ─────────────────────────────────────────────────────────────────────

class MediaItemResponse(BaseModel):
    filename: str
    original_name: str
    media_type: str  # video | presentation | document
    mime_type: str
    size_bytes: int
    url: str
    uploaded_at: str
    description: Optional[str] = None


# ── Annotations ──────────────────────────────────────────────────────────────

class CommentRequest(BaseModel):
    author: str = "SME"
    body: str
    selection_start: Optional[int] = None
    selection_end: Optional[int] = None
    selection_text: Optional[str] = None
    parent_id: Optional[str] = None
