"""
Agent Studio — Tool Calling Framework
=====================================

A registry-pattern tool framework that lets a custom agent invoke a configurable
set of tools during execution. The design goals:

  • **Registry pattern** — tools self-register via the ``@tool`` decorator; the
    registry is the single source of truth for names, JSON schemas and handlers.
  • **Per-agent gating** — an agent may only invoke tools listed in its
    ``allowed_tools``. The registry enforces this on every call.
  • **Provider-agnostic schemas** — :meth:`ToolRegistry.openai_tools` emits the
    OpenAI/LiteLLM ``tools`` array so the existing LLM provider can do native
    function-calling; nothing here is OpenAI-specific beyond that adapter.
  • **Extensible** — new tools are one decorated function. Multi-agent setups
    (manager → workers) can share the same registry.

Built-in sample tools are intentionally safe and grounded in the existing
platform (RAG search, read-only DB introspection, report generation). They serve
as reference implementations; replace/extend with real integrations (Jira, log
search, etc.) as needed.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ToolContext:
    """Runtime context handed to every tool handler.

    Carries the identifiers a tool may need without giving it broad access. A
    tool decides for itself which fields it requires.
    """
    agent_id: Optional[str] = None
    project_id: Optional[str] = None
    user_id: Optional[str] = None
    extras: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolResult:
    ok: bool
    output: Any
    error: Optional[str] = None

    def to_payload(self) -> str:
        """Serialise for feeding back into the LLM as a tool message."""
        if self.ok:
            return json.dumps({"ok": True, "result": self.output}, default=str)[:8000]
        return json.dumps({"ok": False, "error": self.error})[:2000]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, Any]        # JSON Schema for the arguments object
    handler: Callable[[Dict[str, Any], ToolContext], Any]
    requires_project: bool = False    # if True, tool is only usable with a project_id

    def openai_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """Process-global registry of agent tools."""

    def __init__(self) -> None:
        self._tools: Dict[str, ToolSpec] = {}

    # ── Registration ───────────────────────────────────────────────────────────

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            logger.debug(f"Tool '{spec.name}' re-registered (overwriting)")
        self._tools[spec.name] = spec

    def tool(
        self,
        name: str,
        description: str,
        parameters: Dict[str, Any],
        requires_project: bool = False,
    ):
        """Decorator form of :meth:`register`."""
        def _wrap(fn: Callable[[Dict[str, Any], ToolContext], Any]):
            self.register(ToolSpec(name, description, parameters, fn, requires_project))
            return fn
        return _wrap

    # ── Introspection ──────────────────────────────────────────────────────────

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def names(self) -> List[str]:
        return sorted(self._tools.keys())

    def list_specs(self, allowed: Optional[List[str]] = None) -> List[ToolSpec]:
        specs = [self._tools[n] for n in self.names()]
        if allowed is not None:
            allowed_set = set(allowed)
            specs = [s for s in specs if s.name in allowed_set]
        return specs

    def openai_tools(self, allowed: List[str], has_project: bool = False) -> List[Dict[str, Any]]:
        """Return the OpenAI ``tools`` array for the agent's allowed + usable tools."""
        out = []
        for spec in self.list_specs(allowed):
            if spec.requires_project and not has_project:
                continue
            out.append(spec.openai_schema())
        return out

    # ── Execution (with per-agent gating) ──────────────────────────────────────

    def execute(
        self,
        name: str,
        arguments: Dict[str, Any],
        context: ToolContext,
        allowed: List[str],
    ) -> ToolResult:
        """Execute a tool, enforcing that ``name`` is in the agent's allow-list."""
        if name not in set(allowed or []):
            return ToolResult(ok=False, output=None, error=f"Tool '{name}' is not permitted for this agent.")
        spec = self._tools.get(name)
        if spec is None:
            return ToolResult(ok=False, output=None, error=f"Unknown tool '{name}'.")
        if spec.requires_project and not context.project_id:
            return ToolResult(ok=False, output=None, error=f"Tool '{name}' requires a project context.")
        try:
            result = spec.handler(arguments or {}, context)
            return ToolResult(ok=True, output=result)
        except Exception as e:  # pragma: no cover - defensive
            logger.warning(f"Tool '{name}' raised: {e}", exc_info=True)
            return ToolResult(ok=False, output=None, error=str(e))

    # ── DB seeding ─────────────────────────────────────────────────────────────

    def seed_db(self, db) -> None:
        """Upsert registered tool definitions into the agent_tools table so the
        UI can list/configure them. Idempotent."""
        try:
            from database import AgentTool
            for spec in self.list_specs():
                existing = db.query(AgentTool).filter(AgentTool.name == spec.name).first()
                if existing:
                    existing.description = spec.description
                    existing.input_schema = spec.parameters
                else:
                    db.add(AgentTool(
                        name=spec.name,
                        description=spec.description,
                        input_schema=spec.parameters,
                    ))
            db.commit()
            logger.info(f"Agent tools seeded: {', '.join(self.names())}")
        except Exception as e:
            logger.warning(f"Tool seeding failed: {e}")
            try:
                db.rollback()
            except Exception:
                pass


# ── Global registry singleton ──────────────────────────────────────────────────

registry = ToolRegistry()


# ── Built-in sample tools ───────────────────────────────────────────────────────
# Each is a reference implementation grounded in existing platform capabilities.

@registry.tool(
    name="search_code",
    description="Semantic + keyword search over the indexed project's source code and "
                "documents. Use to find relevant files, functions, or snippets.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to search for."},
            "k": {"type": "integer", "description": "Max results (1-10).", "default": 5},
        },
        "required": ["query"],
    },
    requires_project=True,
)
def _search_code(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from services import rag_service
    k = max(1, min(int(args.get("k", 5)), 10))
    results = rag_service.search(ctx.project_id, str(args["query"]), mode="code", k=k)
    return [
        {
            "file": r.get("metadata", {}).get("file_path", ""),
            "language": r.get("metadata", {}).get("language", ""),
            "snippet": (r.get("content", "") or "")[:600],
            "score": round(float(r.get("score", 0.0)), 3),
        }
        for r in results
    ]


@registry.tool(
    name="search_logs",
    description="Search the project's documents/logs for a term (e.g. error codes, "
                "event names). Returns matching passages.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Term or phrase to find."},
            "k": {"type": "integer", "description": "Max results (1-10).", "default": 5},
        },
        "required": ["query"],
    },
    requires_project=True,
)
def _search_logs(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from services import rag_service
    k = max(1, min(int(args.get("k", 5)), 10))
    results = rag_service.search(ctx.project_id, str(args["query"]), mode="system", k=k)
    return [
        {"file": r.get("metadata", {}).get("file_path", ""), "passage": (r.get("content", "") or "")[:500]}
        for r in results
    ]


@registry.tool(
    name="query_database",
    description="Read-only introspection of the application's database schema. "
                "Lists tables or describes the columns of a specific table. "
                "Does NOT execute arbitrary SQL.",
    parameters={
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": ["list_tables", "describe_table"]},
            "table": {"type": "string", "description": "Required for describe_table."},
        },
        "required": ["operation"],
    },
)
def _query_database(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from sqlalchemy import inspect
    from database import get_engine
    inspector = inspect(get_engine())
    op = args.get("operation")
    if op == "list_tables":
        return {"tables": sorted(inspector.get_table_names())}
    if op == "describe_table":
        table = args.get("table")
        if not table:
            raise ValueError("'table' is required for describe_table")
        if table not in inspector.get_table_names():
            raise ValueError(f"Unknown table '{table}'")
        cols = inspector.get_columns(table)
        return {
            "table": table,
            "columns": [{"name": c["name"], "type": str(c["type"]), "nullable": bool(c.get("nullable", True))} for c in cols],
        }
    raise ValueError(f"Unsupported operation '{op}'")


@registry.tool(
    name="generate_report",
    description="Render a structured markdown report from a title and a list of "
                "sections. Use as the final step to format findings for the user.",
    parameters={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "sections": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "heading": {"type": "string"},
                        "body": {"type": "string"},
                    },
                    "required": ["heading", "body"],
                },
            },
        },
        "required": ["title", "sections"],
    },
)
def _generate_report(args: Dict[str, Any], ctx: ToolContext) -> Any:
    title = str(args.get("title", "Report"))
    lines = [f"# {title}", ""]
    for sec in args.get("sections", []) or []:
        lines.append(f"## {sec.get('heading', 'Section')}")
        lines.append(str(sec.get("body", "")).strip())
        lines.append("")
    return {"markdown": "\n".join(lines)}


@registry.tool(
    name="create_work_item",
    description="Record a follow-up work item (task/issue) surfaced during analysis. "
                "Returns a generated work-item reference. Stub integration — wire to "
                "Jira/Azure Boards by replacing the handler body.",
    parameters={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "description": {"type": "string"},
            "priority": {"type": "string", "enum": ["low", "medium", "high", "critical"], "default": "medium"},
        },
        "required": ["title"],
    },
)
def _create_work_item(args: Dict[str, Any], ctx: ToolContext) -> Any:
    import uuid as _uuid
    ref = f"WI-{_uuid.uuid4().hex[:8].upper()}"
    item = {
        "ref": ref,
        "title": str(args.get("title", "")),
        "description": str(args.get("description", "")),
        "priority": args.get("priority", "medium"),
        "created_by_agent": ctx.agent_id,
        "status": "open",
    }
    logger.info(f"create_work_item: {ref} ({item['priority']}) — {item['title']}")
    return item
