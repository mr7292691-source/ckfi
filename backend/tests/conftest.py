"""Shared pytest fixtures for the AI Agents test suite.

Runs fully offline: a throwaway SQLite DB, no real LLM/embedding calls. Tests
that exercise the LLM monkeypatch ``llm_provider.get_llm``.
"""
import os
import sys
import tempfile

# ── Isolate the test environment BEFORE importing app modules ──────────────────
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["DB_TYPE"] = "sqlite"
_tmp_db = os.path.join(tempfile.gettempdir(), "ckfe_agents_test.db")
if os.path.exists(_tmp_db):
    try:
        os.remove(_tmp_db)
    except OSError:
        pass
os.environ["SQLITE_DB_FILE"] = _tmp_db
os.environ["AGENT_DEFAULT_ROLE"] = "admin"
os.environ["AGENT_BLOCK_INJECTION"] = "true"

# Ensure the backend package root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def db_initialised():
    from database import init_db
    init_db()
    return True


@pytest.fixture()
def db_session(db_initialised):
    from database import get_session
    db = get_session()
    try:
        yield db
    finally:
        db.close()
