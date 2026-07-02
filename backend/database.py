"""
Enhanced Database Module with Complete Feature Support
Supports SQLite, PostgreSQL, MySQL, and SQL Server
Now includes: deliverable status, model tracking, token/cost, quality scores, insights, diagrams
"""

import os
from typing import Optional, Dict, Any
from sqlalchemy import create_engine, Column, String, Integer, Float, Text, DateTime, Boolean, ForeignKey, JSON, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

Base = declarative_base()


class DatabaseConfig:
    """Multi-database configuration handler"""
    
    @staticmethod
    def get_connection_string() -> str:
        """Get database connection string based on DB_TYPE environment variable"""
        db_type = os.getenv("DB_TYPE", "sqlite").lower()
        
        if db_type == "sqlite":
            db_file = os.getenv("SQLITE_DB_FILE", "ckfe.db")
            return f"sqlite:///{db_file}"
            
        elif db_type == "postgresql":
            host = os.getenv("POSTGRES_HOST", "localhost")
            port = os.getenv("POSTGRES_PORT", "5432")
            db = os.getenv("POSTGRES_DB", "ckfe")
            user = os.getenv("POSTGRES_USER", "postgres")
            password = os.getenv("POSTGRES_PASSWORD", "")
            return f"postgresql://{user}:{password}@{host}:{port}/{db}"
            
        elif db_type == "mysql":
            host = os.getenv("MYSQL_HOST", "localhost")
            port = os.getenv("MYSQL_PORT", "3306")
            db = os.getenv("MYSQL_DB", "ckfe")
            user = os.getenv("MYSQL_USER", "root")
            password = os.getenv("MYSQL_PASSWORD", "")
            return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db}"
            
        elif db_type == "mssql":
            host = os.getenv("MSSQL_HOST", "localhost")
            port = os.getenv("MSSQL_PORT", "1433")
            db = os.getenv("MSSQL_DB", "ckfe")
            user = os.getenv("MSSQL_USER", "sa")
            password = os.getenv("MSSQL_PASSWORD", "")
            return f"mssql+pyodbc://{user}:{password}@{host}:{port}/{db}?driver=ODBC+Driver+17+for+SQL+Server"
            
        else:
            raise ValueError(f"Unsupported database type: {db_type}")


# Models
class Project(Base):
    """Project model with enhanced metadata"""
    __tablename__ = "projects"
    
    id = Column(String(36), primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    domain = Column(String(100))
    tags = Column(String(500))
    environment = Column(String(50))
    
    # Source information
    source_type = Column(String(50))  # files, zip, github
    scm_provider = Column(String(50))  # github, gitlab, bitbucket
    scm_repo = Column(String(500))
    scm_branch = Column(String(100))
    
    # Status and metrics
    status = Column(String(50), default="pending")  # pending, processing, ready, error
    file_count = Column(Integer, default=0)
    total_lines = Column(Integer, default=0)
    total_size_bytes = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Content hash for drift detection
    content_hash = Column(String(64), nullable=True)

    # Relationships
    chunks = relationship("DocumentChunk", back_populates="project", cascade="all, delete-orphan")
    analyses = relationship("AnalysisResult", back_populates="project", cascade="all, delete-orphan")
    deliverables = relationship("Deliverable", back_populates="project", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="project", cascade="all, delete-orphan")
    knowledge_base = relationship("KnowledgeBase", back_populates="project", cascade="all, delete-orphan")
    insights = relationship("Insight", back_populates="project", cascade="all, delete-orphan")
    diagrams = relationship("Diagram", back_populates="project", cascade="all, delete-orphan")


class DocumentChunk(Base):
    """Code document chunks for RAG"""
    __tablename__ = "document_chunks"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)

    # Content
    content = Column(Text, nullable=False)
    file_path = Column(String(500))
    file_type = Column(String(50))
    language = Column(String(50))
    chunk_index = Column(Integer)
    
    # Metadata
    chunk_metadata = Column(JSON)
    embedding_id = Column(String(100))
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="chunks")


class AnalysisResult(Base):
    """Legacy analysis results table - kept for backward compatibility"""
    __tablename__ = "analysis_results"

    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)

    analysis_type = Column(String(100))  # brd, frd, user_stories, test_cases, migration_plan
    model = Column(String(100))  # Model used for analysis
    result = Column(Text)
    status = Column(String(50), index=True)
    error_message = Column(Text)
    token_count = Column(Integer)  # Token usage tracking
    cost = Column(Float)  # Cost tracking
    quality_score = Column(Float)  # Quality score
    sme_feedback = Column(Text, nullable=True)  # SME feedback for next generation

    # Quality loop tracking
    quality_loop_runs = Column(Integer, default=0)
    best_version_id = Column(String(36), nullable=True)
    grounding_score = Column(Float, nullable=True)
    citation_count = Column(Integer, nullable=True)
    source_hash = Column(String(64), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    project = relationship("Project", back_populates="analyses")
    versions = relationship("ArtifactVersion", back_populates="analysis", cascade="all, delete-orphan")
    comments = relationship("ArtifactComment", back_populates="analysis", cascade="all, delete-orphan")


class ArtifactVersion(Base):
    """Stores each quality loop run version of an artifact"""
    __tablename__ = "artifact_versions"

    id = Column(String(36), primary_key=True)
    analysis_id = Column(String(36), ForeignKey("analysis_results.id"), nullable=False)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    version_num = Column(Integer, nullable=False)
    model_used = Column(String(100))
    temperature = Column(Float, default=0.7)
    strategy = Column(String(50), default="baseline")
    content = Column(Text)
    quality_score = Column(Float, default=0.0)
    judge_score = Column(Float, default=0.0)
    grounding_score = Column(Float, default=0.0)
    judge_feedback = Column(JSON)
    token_count = Column(Integer, default=0)
    cost = Column(Float, default=0.0)
    is_best = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    analysis = relationship("AnalysisResult", back_populates="versions")


class ArtifactComment(Base):
    """Threaded comments/annotations on artifact sections"""
    __tablename__ = "artifact_comments"

    id = Column(String(36), primary_key=True)
    analysis_id = Column(String(36), ForeignKey("analysis_results.id"), nullable=False)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    parent_id = Column(String(36), nullable=True)
    author = Column(String(100), default="SME")
    body = Column(Text, nullable=False)
    selection_start = Column(Integer, nullable=True)
    selection_end = Column(Integer, nullable=True)
    selection_text = Column(String(1000), nullable=True)
    resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    analysis = relationship("AnalysisResult", back_populates="comments")


class Deliverable(Base):
    """Enhanced deliverable model with full status tracking"""
    __tablename__ = "deliverables"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    
    # Deliverable details
    name = Column(String(255), nullable=False)
    deliverable_type = Column(String(100), nullable=False)  # brd, frd, reverse-eng, tdd, db-analysis, user-stories, test-cases, migration-plan
    description = Column(Text)
    
    # Status tracking
    status = Column(String(50), default="pending")  # pending, in-progress, complete, error
    
    # Model and cost tracking
    model_version = Column(String(100))  # gpt-4.1, gpt-4.1-mini, gpt-4o
    token_count = Column(Integer)
    prompt_tokens = Column(Integer)
    completion_tokens = Column(Integer)
    cost = Column(Float)
    
    # Quality metrics
    quality_score = Column(Float)  # 0-100
    completeness_score = Column(Float)  # 0-100
    accuracy_score = Column(Float)  # 0-100
    
    # Content
    content = Column(Text)  # JSON or markdown content
    content_format = Column(String(50))  # json, markdown, html
    
    # Error tracking
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_generated_at = Column(DateTime)
    
    # Relationships
    project = relationship("Project", back_populates="deliverables")


class ChatMessage(Base):
    """Enhanced chat messages with mode support"""
    __tablename__ = "chat_messages"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    
    role = Column(String(50), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    
    # Mode tracking
    mode = Column(String(50))  # code, db, system, general
    
    # Metadata
    chat_metadata = Column(JSON)
    sources = Column(JSON)  # Source files referenced
    token_count = Column(Integer)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="chat_messages")


class KnowledgeBase(Base):
    """Supporting knowledge articles"""
    __tablename__ = "knowledge_base"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    
    title = Column(String(500))
    content = Column(Text)
    doc_type = Column(String(100))
    priority = Column(Integer, default=0)
    source = Column(String(500))
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="knowledge_base")


class GitHubIntegration(Base):
    """GitHub integration tracking"""
    __tablename__ = "github_integrations"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    
    repo_url = Column(String(500))
    branch = Column(String(100))
    access_token = Column(String(500))  # Encrypted in production
    
    last_sync = Column(DateTime)
    sync_status = Column(String(50))
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Insight(Base):
    """Code insights and recommendations"""
    __tablename__ = "insights"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    
    # Insight details
    insight_type = Column(String(100))  # code-hotspot, db-optimization, modernization, security, performance
    category = Column(String(100))  # complexity, optimization, architecture, security
    severity = Column(String(50))  # low, medium, high, critical
    
    title = Column(String(500))
    description = Column(Text)
    recommendation = Column(Text)
    impact = Column(Text)
    
    # Metrics
    complexity_score = Column(Float)
    priority_score = Column(Integer)
    
    # Context
    file_path = Column(String(500))
    line_start = Column(Integer)
    line_end = Column(Integer)
    
    # Status
    status = Column(String(50), default="active")  # active, resolved, ignored
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="insights")


class Diagram(Base):
    """Generated diagrams"""
    __tablename__ = "diagrams"
    
    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    
    # Diagram details
    diagram_type = Column(String(100))  # architecture, er-diagram, sequence, class, component, wireframe
    title = Column(String(500))
    description = Column(Text)
    
    # Content
    content = Column(Text)  # Mermaid syntax, SVG, or other format
    content_format = Column(String(50))  # mermaid, svg, png, plantuml
    
    # Generation details
    model_version = Column(String(100))
    prompt = Column(Text)
    
    # Status
    status = Column(String(50), default="pending")  # pending, generating, complete, error
    error_message = Column(Text)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="diagrams")


class CustomAgent(Base):
    """User-defined custom agent templates for Agent Studio."""
    __tablename__ = "custom_agents"

    id               = Column(String(36), primary_key=True)
    name             = Column(String(255), nullable=False)
    description      = Column(Text)
    objective        = Column(Text, nullable=False)
    is_template      = Column(Boolean, default=False)   # True = shipped built-in
    is_shared        = Column(Boolean, default=False)   # True = visible to all users
    created_by       = Column(String(100), default="user")

    # LLM-generated agent config
    system_prompt       = Column(Text, nullable=False, default="")
    sections            = Column(JSON)          # List[str] — output sections
    specialist_prompt   = Column(Text, nullable=False, default="")
    judge_criteria      = Column(Text)
    rag_keywords        = Column(JSON)          # List[str]
    rag_strategy        = Column(String(50), default="hybrid")
    pipeline_shape      = Column(String(20), default="full")   # direct | focused | full | dynamic
    pipeline_steps      = Column(JSON)                         # List[{name,icon,role,system_prompt,task}] for dynamic agents
    allowed_tools       = Column(JSON, default=[])             # List of enabled tools for this agent
    model               = Column(String(100), default="gpt-4.1")
    temperature         = Column(Float, default=0.2)
    max_tokens          = Column(Integer, default=4000)
    status              = Column(String(20), default="active")  # active | disabled

    # Provenance
    model_used_for_generation = Column(String(100))

    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    runs = relationship("AgentRun", back_populates="custom_agent", cascade="all, delete-orphan")
    documents = relationship("AgentDocument", back_populates="custom_agent", cascade="all, delete-orphan")


class AgentDocument(Base):
    """Knowledge documents uploaded directly to an AI Agent."""
    __tablename__ = "agent_documents"

    id = Column(String(36), primary_key=True)
    custom_agent_id = Column(String(36), ForeignKey("custom_agents.id"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=True, index=True)
    file_name = Column(String(500))
    file_type = Column(String(50))
    content = Column(Text)
    metadata_ = Column("metadata", JSON)
    # Vector-store indexing state (populated by AgentKnowledgeBase)
    chunk_count   = Column(Integer, default=0)            # number of embedded chunks
    index_status  = Column(String(20), default="pending")  # pending | indexed | failed
    vector_store  = Column(String(30))                    # faiss | chroma | azure_search
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    custom_agent = relationship("CustomAgent", back_populates="documents")


class AgentTool(Base):
    """Tool definitions available to AI agents."""
    __tablename__ = "agent_tools"

    name = Column(String(100), primary_key=True)
    description = Column(Text)
    input_schema = Column(JSON, default={})
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class AgentRun(Base):
    """Links a CustomAgent execution to an AnalysisResult."""
    __tablename__ = "agent_runs"

    id              = Column(String(36), primary_key=True)
    custom_agent_id = Column(String(36), ForeignKey("custom_agents.id"), nullable=False, index=True)
    analysis_id     = Column(String(36), ForeignKey("analysis_results.id"), nullable=False, index=True)
    project_id      = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    status          = Column(String(50), default="pending")
    created_at      = Column(DateTime, default=datetime.utcnow)

    # Relationships
    custom_agent = relationship("CustomAgent", back_populates="runs")


class AgentExecution(Base):
    """
    Standalone agent execution history (agent_execution_history).

    Records every direct query→response run of a custom agent through the
    unified execution engine — independent of the heavy project pipeline.
    """
    __tablename__ = "agent_execution_history"

    id              = Column(String(36), primary_key=True)
    custom_agent_id = Column(String(36), ForeignKey("custom_agents.id"), nullable=False, index=True)
    user_id         = Column(String(100), default="anonymous", index=True)
    project_id      = Column(String(36), ForeignKey("projects.id"), nullable=True, index=True)
    mode            = Column(String(20), default="standalone")  # standalone | pipeline
    query           = Column(Text)
    response        = Column(Text)
    status          = Column(String(20), default="complete")    # complete | failed | blocked
    tools_used      = Column(JSON, default=[])                   # list of {name, args, ok}
    sources         = Column(JSON, default=[])                   # retrieved chunk citations
    token_count     = Column(Integer)
    cost            = Column(Float)
    latency_ms      = Column(Integer)
    error_message   = Column(Text)
    created_at      = Column(DateTime, default=datetime.utcnow, index=True)


class AgentAuditLog(Base):
    """Append-only audit trail for all Agent Studio actions (security requirement)."""
    __tablename__ = "agent_audit_log"

    id            = Column(String(36), primary_key=True)
    user_id       = Column(String(100), default="anonymous", index=True)
    user_role     = Column(String(50))
    action        = Column(String(50), index=True)   # create | update | delete | execute | upload | ...
    resource_type = Column(String(50))               # agent | document | execution
    resource_id   = Column(String(36), index=True)
    detail        = Column(JSON, default={})
    ip_address    = Column(String(64))
    created_at    = Column(DateTime, default=datetime.utcnow, index=True)


class UploadedFile(Base):
    """Tracks every file uploaded to a project for duplicate detection."""
    __tablename__ = "uploaded_files"

    id          = Column(String(36), primary_key=True)
    project_id  = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    file_name   = Column(String(500), nullable=False)
    file_path   = Column(String(500))          # path relative to project
    file_hash   = Column(String(64), nullable=False, index=True)  # SHA-256 hex
    file_size   = Column(Integer)              # bytes
    file_type   = Column(String(50))           # extension
    version     = Column(Integer, default=1)   # increments on Replace
    status      = Column(String(20), default="indexed")  # indexed | replaced | versioned
    quality_score = Column(Float, nullable=True)         # LLM quality gate score
    created_at  = Column(DateTime, default=datetime.utcnow, index=True)


# Database setup
def get_engine():
    """Get SQLAlchemy engine with connection pooling"""
    connection_string = DatabaseConfig.get_connection_string()
    
    # Connection pool settings
    pool_size = int(os.getenv("DB_POOL_SIZE", "5"))
    max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "10"))
    
    if connection_string.startswith("sqlite"):
        # SQLite doesn't support connection pooling
        engine = create_engine(
            connection_string,
            connect_args={"check_same_thread": False, "timeout": 30},
            echo=False
        )
        # WAL mode allows parallel reads + one writer — prevents "database is locked"
        # under concurrent artifact generation threads.
        from sqlalchemy import event as sa_event
        @sa_event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")  # wait up to 30s before failing
            cur.close()
    else:
        engine = create_engine(
            connection_string,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_pre_ping=True,
            echo=False
        )
    
    return engine


def create_tables():
    """Create all database tables"""
    try:
        engine = get_engine()
        Base.metadata.create_all(engine)
        logger.info("Database tables created successfully")
        return True
    except Exception as e:
        logger.error(f"Error creating tables: {str(e)}")
        return False


def get_session():
    """Get database session"""
    engine = get_engine()
    Session = sessionmaker(bind=engine)
    return Session()


def get_db():
    """Dependency for FastAPI to get database session"""
    db = get_session()
    try:
        yield db
    finally:
        db.close()


def run_migrations():
    """Apply any pending schema migrations for existing databases."""
    try:
        engine = get_engine()
        from sqlalchemy import text, inspect
        inspector = inspect(engine)

        with engine.connect() as conn:
            # ── analysis_results columns ──────────────────────────────────────
            existing_ar = {c["name"] for c in inspector.get_columns("analysis_results")}
            ar_migrations = [
                ("sme_feedback", "ALTER TABLE analysis_results ADD COLUMN sme_feedback TEXT"),
                ("quality_loop_runs", "ALTER TABLE analysis_results ADD COLUMN quality_loop_runs INTEGER DEFAULT 0"),
                ("best_version_id", "ALTER TABLE analysis_results ADD COLUMN best_version_id VARCHAR(36)"),
                ("grounding_score", "ALTER TABLE analysis_results ADD COLUMN grounding_score FLOAT"),
                ("citation_count", "ALTER TABLE analysis_results ADD COLUMN citation_count INTEGER"),
                ("source_hash", "ALTER TABLE analysis_results ADD COLUMN source_hash VARCHAR(64)"),
            ]
            for col, sql in ar_migrations:
                if col not in existing_ar:
                    try:
                        conn.execute(text(sql))
                        conn.commit()
                        logger.info(f"Migration: added {col} to analysis_results")
                    except Exception:
                        pass

            # ── projects columns ──────────────────────────────────────────────
            existing_proj = {c["name"] for c in inspector.get_columns("projects")}
            if "content_hash" not in existing_proj:
                try:
                    conn.execute(text("ALTER TABLE projects ADD COLUMN content_hash VARCHAR(64)"))
                    conn.commit()
                    logger.info("Migration: added content_hash to projects")
                except Exception:
                    pass

            # ── artifact_versions table ───────────────────────────────────────
            if "artifact_versions" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS artifact_versions (
                            id VARCHAR(36) PRIMARY KEY,
                            analysis_id VARCHAR(36),
                            project_id VARCHAR(36),
                            version_num INTEGER,
                            model_used VARCHAR(100),
                            temperature FLOAT DEFAULT 0.7,
                            strategy VARCHAR(50) DEFAULT 'baseline',
                            content TEXT,
                            quality_score FLOAT DEFAULT 0.0,
                            judge_score FLOAT DEFAULT 0.0,
                            grounding_score FLOAT DEFAULT 0.0,
                            judge_feedback TEXT,
                            token_count INTEGER DEFAULT 0,
                            cost FLOAT DEFAULT 0.0,
                            is_best INTEGER DEFAULT 0,
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created artifact_versions table")
                except Exception as e:
                    logger.warning(f"artifact_versions table migration: {e}")

            # ── artifact_comments table ───────────────────────────────────────
            if "artifact_comments" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS artifact_comments (
                            id VARCHAR(36) PRIMARY KEY,
                            analysis_id VARCHAR(36),
                            project_id VARCHAR(36),
                            parent_id VARCHAR(36),
                            author VARCHAR(100) DEFAULT 'SME',
                            body TEXT,
                            selection_start INTEGER,
                            selection_end INTEGER,
                            selection_text VARCHAR(1000),
                            resolved INTEGER DEFAULT 0,
                            created_at DATETIME,
                            updated_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created artifact_comments table")
                except Exception as e:
                    logger.warning(f"artifact_comments table migration: {e}")

            # ── custom_agents table ──────────────────────────────────────────
            if "custom_agents" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS custom_agents (
                            id VARCHAR(36) PRIMARY KEY,
                            name VARCHAR(255) NOT NULL,
                            description TEXT,
                            objective TEXT NOT NULL DEFAULT '',
                            is_template INTEGER DEFAULT 0,
                            is_shared INTEGER DEFAULT 0,
                            created_by VARCHAR(100) DEFAULT 'user',
                            system_prompt TEXT NOT NULL DEFAULT '',
                            sections TEXT,
                            specialist_prompt TEXT NOT NULL DEFAULT '',
                            judge_criteria TEXT,
                            rag_keywords TEXT,
                            rag_strategy VARCHAR(50) DEFAULT 'hybrid',
                            pipeline_shape VARCHAR(20) DEFAULT 'full',
                            pipeline_steps TEXT,
                            allowed_tools TEXT,
                            model VARCHAR(100) DEFAULT 'gpt-4.1',
                            temperature FLOAT DEFAULT 0.2,
                            max_tokens INTEGER DEFAULT 4000,
                            status VARCHAR(20) DEFAULT 'active',
                            model_used_for_generation VARCHAR(100),
                            created_at DATETIME,
                            updated_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created custom_agents table")
                except Exception as e:
                    logger.warning(f"custom_agents table migration: {e}")

            # ── pipeline_shape column (additive migration for existing DBs) ───
            try:
                conn.execute(text("ALTER TABLE custom_agents ADD COLUMN pipeline_shape VARCHAR(20) DEFAULT 'full'"))
                conn.commit()
                logger.info("Migration: added pipeline_shape column to custom_agents")
            except Exception:
                pass  # column already exists

            # ── pipeline_steps column (dynamic agent pipelines) ───────────────
            try:
                conn.execute(text("ALTER TABLE custom_agents ADD COLUMN pipeline_steps TEXT"))
                conn.commit()
                logger.info("Migration: added pipeline_steps column to custom_agents")
            except Exception:
                pass  # column already exists

            # ── allowed_tools column ──────────────────────────────────────────
            try:
                conn.execute(text("ALTER TABLE custom_agents ADD COLUMN allowed_tools TEXT"))
                conn.commit()
                logger.info("Migration: added allowed_tools column to custom_agents")
            except Exception:
                pass

            # ── model / temperature / max_tokens / status columns ─────────────
            for col_sql in [
                "ALTER TABLE custom_agents ADD COLUMN model VARCHAR(100) DEFAULT 'gpt-4.1'",
                "ALTER TABLE custom_agents ADD COLUMN temperature FLOAT DEFAULT 0.2",
                "ALTER TABLE custom_agents ADD COLUMN max_tokens INTEGER DEFAULT 4000",
                "ALTER TABLE custom_agents ADD COLUMN status VARCHAR(20) DEFAULT 'active'",
            ]:
                try:
                    conn.execute(text(col_sql))
                    conn.commit()
                    logger.info(f"Migration: added custom_agents column")
                except Exception:
                    pass

            # ── agent_documents table ────────────────────────────────────────
            if "agent_documents" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS agent_documents (
                            id VARCHAR(36) PRIMARY KEY,
                            custom_agent_id VARCHAR(36),
                            project_id VARCHAR(36),
                            file_name VARCHAR(500),
                            file_type VARCHAR(50),
                            content TEXT,
                            metadata TEXT,
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created agent_documents table")
                except Exception as e:
                    logger.warning(f"agent_documents table migration: {e}")

            # ── agent_tools table ────────────────────────────────────────────
            if "agent_tools" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS agent_tools (
                            name VARCHAR(100) PRIMARY KEY,
                            description TEXT,
                            input_schema TEXT,
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created agent_tools table")
                except Exception as e:
                    logger.warning(f"agent_tools table migration: {e}")

            # ── agent_runs table ──────────────────────────────────────────────
            if "agent_runs" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS agent_runs (
                            id VARCHAR(36) PRIMARY KEY,
                            custom_agent_id VARCHAR(36),
                            analysis_id VARCHAR(36),
                            project_id VARCHAR(36),
                            status VARCHAR(50) DEFAULT 'pending',
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created agent_runs table")
                except Exception as e:
                    logger.warning(f"agent_runs table migration: {e}")

            # ── agent_documents new columns (vector-store state) ──────────────
            if "agent_documents" in inspector.get_table_names():
                existing_ad = {c["name"] for c in inspector.get_columns("agent_documents")}
                ad_migrations = [
                    ("chunk_count",  "ALTER TABLE agent_documents ADD COLUMN chunk_count INTEGER DEFAULT 0"),
                    ("index_status", "ALTER TABLE agent_documents ADD COLUMN index_status VARCHAR(20) DEFAULT 'pending'"),
                    ("vector_store", "ALTER TABLE agent_documents ADD COLUMN vector_store VARCHAR(30)"),
                ]
                for col, sql in ad_migrations:
                    if col not in existing_ad:
                        try:
                            conn.execute(text(sql))
                            conn.commit()
                            logger.info(f"Migration: added {col} to agent_documents")
                        except Exception:
                            pass

            # ── agent_execution_history table (standalone runs) ───────────────
            if "agent_execution_history" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS agent_execution_history (
                            id VARCHAR(36) PRIMARY KEY,
                            custom_agent_id VARCHAR(36),
                            user_id VARCHAR(100) DEFAULT 'anonymous',
                            project_id VARCHAR(36),
                            mode VARCHAR(20) DEFAULT 'standalone',
                            query TEXT,
                            response TEXT,
                            status VARCHAR(20) DEFAULT 'complete',
                            tools_used TEXT,
                            sources TEXT,
                            token_count INTEGER,
                            cost REAL,
                            latency_ms INTEGER,
                            error_message TEXT,
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created agent_execution_history table")
                except Exception as e:
                    logger.warning(f"agent_execution_history table migration: {e}")

            # ── agent_audit_log table (security audit trail) ──────────────────
            if "agent_audit_log" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS agent_audit_log (
                            id VARCHAR(36) PRIMARY KEY,
                            user_id VARCHAR(100) DEFAULT 'anonymous',
                            user_role VARCHAR(50),
                            action VARCHAR(50),
                            resource_type VARCHAR(50),
                            resource_id VARCHAR(36),
                            detail TEXT,
                            ip_address VARCHAR(64),
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created agent_audit_log table")
                except Exception as e:
                    logger.warning(f"agent_audit_log table migration: {e}")

            # ── uploaded_files table (duplicate detection) ────────────────────
            if "uploaded_files" not in inspector.get_table_names():
                try:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS uploaded_files (
                            id VARCHAR(36) PRIMARY KEY,
                            project_id VARCHAR(36),
                            file_name VARCHAR(500),
                            file_path VARCHAR(500),
                            file_hash VARCHAR(64) NOT NULL,
                            file_size INTEGER,
                            file_type VARCHAR(50),
                            version INTEGER DEFAULT 1,
                            status VARCHAR(20) DEFAULT 'indexed',
                            quality_score REAL,
                            created_at DATETIME
                        )
                    """))
                    conn.commit()
                    logger.info("Migration: created uploaded_files table")
                except Exception as e:
                    logger.warning(f"uploaded_files migration: {e}")

            # ── performance indexes ───────────────────────────────────────────
            index_ddls = [
                ("idx_ar_status",      "CREATE INDEX IF NOT EXISTS idx_ar_status ON analysis_results(status)"),
                ("idx_ar_created_at",  "CREATE INDEX IF NOT EXISTS idx_ar_created_at ON analysis_results(created_at)"),
                ("idx_ar_project_id",  "CREATE INDEX IF NOT EXISTS idx_ar_project_id ON analysis_results(project_id)"),
                ("idx_ar_proj_status", "CREATE INDEX IF NOT EXISTS idx_ar_proj_status ON analysis_results(project_id, status)"),
                ("idx_proj_created",   "CREATE INDEX IF NOT EXISTS idx_proj_created ON projects(created_at)"),
                ("idx_chunk_project",  "CREATE INDEX IF NOT EXISTS idx_chunk_project ON document_chunks(project_id)"),
            ]
            for idx_name, idx_sql in index_ddls:
                try:
                    conn.execute(text(idx_sql))
                    conn.commit()
                except Exception:
                    pass  # index may already exist or DB doesn't support IF NOT EXISTS

    except Exception as e:
        logger.warning(f"Migration warning (may be harmless): {e}")


def init_db():
    """Initialize database with tables"""
    logger.info("Initializing database...")
    db_type = os.getenv("DB_TYPE", "sqlite")
    logger.info(f"Database type: {db_type}")

    success = create_tables()
    if success:
        run_migrations()
        logger.info("✅ Database initialized successfully!")
    else:
        logger.error("❌ Database initialization failed!")

    return success


def test_connection():
    """Test database connection"""
    try:
        engine = get_engine()
        with engine.connect() as connection:
            logger.info("✅ Database connection successful!")
            return True
    except Exception as e:
        logger.error(f"❌ Database connection failed: {str(e)}")
        return False


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Test connection
    print("\n🔌 Testing database connection...")
    test_connection()
    
    # Initialize database
    print("\n🏗️ Initializing database...")
    init_db()
    
    print("\n✅ Database setup complete!")
    print(f"Database type: {os.getenv('DB_TYPE', 'sqlite')}")
    print(f"Connection string: {DatabaseConfig.get_connection_string()}")
