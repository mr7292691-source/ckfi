"""Pydantic models for Agent Studio — isolated to avoid conflicts with models.py."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── Pipeline step (one agent in a dynamic pipeline) ───────────────────────────

class PipelineStep(BaseModel):
    name: str
    icon: str = "🤖"
    role: str = ""
    system_prompt: str
    task: str


# ── Request models ─────────────────────────────────────────────────────────────

class GenerateAgentRequest(BaseModel):
    """Request body for the meta-prompt LLM call."""
    objective: str
    model: str = "gpt-4o"


class CustomAgentCreate(BaseModel):
    name: str
    description: Optional[str] = None
    objective: str
    system_prompt: str          # writer's persona (for dynamic) or primary persona
    sections: List[str]         # output sections
    specialist_prompt: str = ""
    judge_criteria: Optional[str] = None
    rag_keywords: List[str] = Field(default_factory=list)
    rag_strategy: str = "hybrid"
    pipeline_shape: str = "dynamic"
    pipeline_steps: Optional[List[Dict[str, Any]]] = None   # list of PipelineStep dicts
    allowed_tools: List[str] = Field(default_factory=list)
    model: str = "gpt-4.1"
    temperature: float = 0.2
    max_tokens: int = 4000
    status: str = "active"
    is_shared: bool = False


class CustomAgentUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    objective: Optional[str] = None
    system_prompt: Optional[str] = None
    sections: Optional[List[str]] = None
    specialist_prompt: Optional[str] = None
    judge_criteria: Optional[str] = None
    rag_keywords: Optional[List[str]] = None
    rag_strategy: Optional[str] = None
    pipeline_shape: Optional[str] = None
    pipeline_steps: Optional[List[Dict[str, Any]]] = None
    allowed_tools: Optional[List[str]] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    status: Optional[str] = None
    is_shared: Optional[bool] = None


class CustomAgentRunRequest(BaseModel):
    project_id: str
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    allowed_tools: Optional[List[str]] = None
    options: Optional[Dict[str, Any]] = None
    task_query: Optional[str] = None


class ChatTurn(BaseModel):
    """A prior conversation turn for multi-turn memory."""
    role: str            # "user" | "assistant"
    content: str


class AgentExportRequest(BaseModel):
    """Export arbitrary agent-generated content (e.g. a chat reply) to a file."""
    content: str = Field(..., min_length=1)
    title: str = "Agent Response"
    format: str = "pdf"          # pdf | word | txt | md


class AgentExecuteRequest(BaseModel):
    """Unified execution request — standalone query→response or project pipeline."""
    query: str = Field(..., min_length=1, max_length=8000)
    mode: str = "standalone"                 # standalone | pipeline
    project_id: Optional[str] = None         # optional grounding (required for pipeline)
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    allowed_tools: Optional[List[str]] = None
    kb_k: int = 5
    history: Optional[List[ChatTurn]] = None  # prior turns for conversation memory
    options: Optional[Dict[str, Any]] = None  # pipeline-only knobs (quality_loop, etc.)


# ── Response models ────────────────────────────────────────────────────────────

class CustomAgentDraft(BaseModel):
    """Returned from /generate — not yet persisted, ready for user review."""
    agent_name: str = ""        # concise, meaningful suggested name
    agent_description: str = ""  # one-line suggested description
    system_prompt: str          # writer persona
    sections: List[str]         # output sections
    specialist_prompt: str = ""
    judge_criteria: str = ""
    rag_keywords: List[str]
    rag_strategy: str = "hybrid"
    pipeline_shape: str = "dynamic"
    pipeline_steps: List[Dict[str, Any]] = Field(default_factory=list)   # the dynamic agents
    allowed_tools: List[str] = Field(default_factory=list)
    generation_model: str
    objective: str


class CustomAgentResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    objective: str
    is_template: bool
    is_shared: bool
    system_prompt: str
    sections: List[str]
    specialist_prompt: str
    judge_criteria: Optional[str]
    rag_keywords: List[str]
    rag_strategy: str
    pipeline_shape: str = "dynamic"
    pipeline_steps: Optional[List[Dict[str, Any]]] = None
    allowed_tools: List[str] = Field(default_factory=list)
    model: str = "gpt-4.1"
    temperature: float = 0.2
    max_tokens: int = 4000
    status: str = "active"
    model_used_for_generation: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AgentRunResponse(BaseModel):
    id: str
    custom_agent_id: str
    analysis_id: str
    project_id: str
    status: str
    created_at: datetime
    agent_name: Optional[str] = None
    agent_description: Optional[str] = None
    judge_score: Optional[float] = None
    analysis_status: Optional[str] = None
    model_used: Optional[str] = None

    class Config:
        from_attributes = True


class AgentDocumentResponse(BaseModel):
    id: str
    custom_agent_id: str
    project_id: Optional[str] = None
    file_name: str
    file_type: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    chunk_count: int = 0
    index_status: str = "pending"
    created_at: datetime

    class Config:
        from_attributes = True


class AgentToolResponse(BaseModel):
    name: str
    description: Optional[str] = None
    input_schema: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AgentExecuteResponse(BaseModel):
    """Result of a unified agent execution."""
    execution_id: str
    agent_id: str
    mode: str
    status: str                              # complete | failed | blocked
    response: Optional[str] = None           # populated for standalone mode
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    tools_used: List[Dict[str, Any]] = Field(default_factory=list)
    token_count: Optional[int] = None
    cost: Optional[float] = None
    latency_ms: Optional[int] = None
    model: Optional[str] = None
    analysis_id: Optional[str] = None        # populated for async pipeline mode
    error_message: Optional[str] = None
    created_at: datetime


class AgentExecutionResponse(BaseModel):
    """A single row of standalone execution history."""
    id: str
    custom_agent_id: str
    user_id: str
    project_id: Optional[str] = None
    mode: str
    query: str
    response: Optional[str] = None
    status: str
    tools_used: List[Dict[str, Any]] = Field(default_factory=list)
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    token_count: Optional[int] = None
    cost: Optional[float] = None
    latency_ms: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True
