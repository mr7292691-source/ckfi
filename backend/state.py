"""
Shared runtime state for Code Knowledge Fabric Engine.

Module-level singletons that are safe to import from any router.
All mutable dicts here are intentionally process-global (single-worker server).
"""

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# ── Thread pool ──────────────────────────────────────────────────────────────
# 8 workers: quality-loop runs are long-blocking; need headroom for parallel artifacts
executor = ThreadPoolExecutor(max_workers=8)

# ── Parallel-generation guard ─────────────────────────────────────────────────
# Cap at 2 simultaneous artifact generations to prevent SQLite contention and
# LLM rate-limit exhaustion when many artifacts are triggered at once.
generation_semaphore = threading.Semaphore(2)

# ── Progress tracking per analysis ID ────────────────────────────────────────
analysis_progress: Dict[str, Dict[str, Any]] = {}

# ── SSE event queues: analysis_id → asyncio.Queue ────────────────────────────
sse_queues: Dict[str, asyncio.Queue] = {}

# ── Upload processing log: project_id → list of log lines (capped at 200) ────
upload_logs: Dict[str, List[str]] = {}


def upload_log(project_id: str, msg: str) -> None:
    """Append a timestamped line to the in-memory upload log for a project."""
    ts = datetime.utcnow().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    logger.info(f"[UPLOAD:{project_id[:8]}] {msg}")
    buf = upload_logs.setdefault(project_id, [])
    buf.append(line)
    if len(buf) > 200:
        buf.pop(0)
