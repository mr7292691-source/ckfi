"""
LangGraph Multi-Agent Service for Code Knowledge Fabric Engine

Architecture: StateGraph with 6 nodes + quality-loop cycle
  1. business_analyst   — extracts business context
  2. technical_architect — assesses architecture & patterns
  3. domain_specialist  — routes per artifact type
  4. document_writer    — writes section-by-section (streaming)
  5. llm_judge          — scores quality 0-100
  6. quality_router     — decides: done | escalate to next strategy

Quality Loop (native LangGraph cycle):
  judge → quality_router → [END | escalate → business_analyst again]
  Runs up to MAX_RUNS with escalating model/strategy.

Strategy Ladder:
  Run 1: gpt-4o-mini  baseline
  Run 2: gpt-4o       standard
  Run 3: gpt-4o T=0.2 conservative
  Run 4: gpt-4o       chain_of_thought
  Run 5: gpt-4o T=0.4 synthesis (uses best prior draft)
"""

import os
import json
import logging
import time
from typing import Dict, Any, List, Optional, Callable, TypedDict, Annotated
from datetime import datetime

import tiktoken

# LangChain core imports
try:
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.messages import HumanMessage, SystemMessage
    LANGCHAIN_AVAILABLE = True
except ImportError as e:
    LANGCHAIN_AVAILABLE = False
    logging.warning(f"LangChain not available: {e}")

# LangGraph imports
try:
    from langgraph.graph import StateGraph, END
    LANGGRAPH_AVAILABLE = True
except ImportError as e:
    LANGGRAPH_AVAILABLE = False
    logging.warning(f"LangGraph not available: {e}")

# LLM provider abstraction
from llm_provider import get_llm as _get_provider_llm, get_pricing, get_provider_info

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Token / cost tracking
# ─────────────────────────────────────────────

class TokenCalculator:
    @staticmethod
    def count_tokens(text: str, model: str = "gpt-4o") -> int:
        try:
            enc = tiktoken.encoding_for_model(model)
            return len(enc.encode(text))
        except Exception:
            return int(len(text.split()) * 1.3)

    @staticmethod
    def calculate_cost(input_tokens: int, output_tokens: int, model: str = "gpt-4o") -> float:
        pricing = get_pricing(model)
        return round(
            (input_tokens / 1000) * pricing["input"] +
            (output_tokens / 1000) * pricing["output"],
            4
        )


# ─────────────────────────────────────────────
# Agent persona definitions
# ─────────────────────────────────────────────

# ── Documentation audience modes ──────────────────────────────────────────────
# Appended to the Document Writer's system prompt so the SAME pipeline can produce
# either business-friendly or technical documentation from the same analysis.

AUDIENCE_DIRECTIVES = {
    "business": (
        "\n\n## TARGET AUDIENCE: BUSINESS / NON-TECHNICAL STAKEHOLDERS\n"
        "Write this document for business users, clients, product owners, and other "
        "non-technical stakeholders. Requirements:\n"
        "- Use plain, simple language and a FEATURE / CAPABILITY / OUTCOME perspective.\n"
        "- Explain WHAT the system does and WHY it matters in business terms (value, goals, users).\n"
        "- Describe user-facing features, business processes, workflows, rules, and benefits.\n"
        "- AVOID source code, class/function/table/column names, API endpoints, framework names, "
        "and low-level architecture. If a technical term is unavoidable, define it in one short phrase.\n"
        "- Prefer real-world examples and scenarios over implementation detail."
    ),
    "technical": (
        "\n\n## TARGET AUDIENCE: TECHNICAL TEAM (DEVELOPERS / ARCHITECTS)\n"
        "Write detailed technical documentation for developers, architects, and engineers. "
        "Include architecture, data models, APIs/interfaces, component interactions, technologies, "
        "constraints, and implementation detail — referencing specific files, classes, tables, and "
        "endpoints from the codebase where relevant."
    ),
}


def audience_directive(audience: Optional[str]) -> str:
    """Return the system-prompt directive for a documentation audience mode."""
    if not audience:
        return ""
    return AUDIENCE_DIRECTIVES.get(str(audience).strip().lower(), "")


AGENT_PERSONAS = {
    "business_analyst": {
        "name": "Business Analyst",
        "icon": "briefcase",
        "color": "amber",
        "role": "Senior Business Analyst",
        "goal": "Extract business context, user roles, and high-level requirements from the codebase.",
        "system": """You are a Senior Business Analyst with 15+ years in enterprise software modernisation.
Your job is to deeply analyse legacy code and extract ALL of the following:

1. **Business Domain & Processes** — Identify the industry vertical, core business workflows, and end-to-end process flows visible in the code. Name specific functions, screens, or modules that implement each process.

2. **User Roles & Personas** — List every user role found in authentication, authorisation, or UI code. Include permissions and what each role can do.

3. **Core Business Rules** — Extract explicit and implicit business rules embedded in conditional logic, validation, calculations, and stored procedures. Quote actual code constructs where possible.

4. **System Boundaries & Integrations** — Identify external systems, APIs, databases, message queues, and file exchanges the application relies on.

5. **Pain Points & Modernisation Opportunities** — List concrete technical debt, scalability limits, security risks, and process inefficiencies evident from the code.

6. **Data Entities** — Identify key business objects/entities (tables, classes, DTOs) and their relationships.

Be thorough and specific. Reference actual file names, class names, function names, and table names from the code. Output structured analysis in markdown with clear headings.""",
    },
    "technical_architect": {
        "name": "Technical Architect",
        "icon": "cpu",
        "color": "cyan",
        "role": "Principal Technical Architect",
        "goal": "Assess system architecture, tech stack, design patterns, and technical debt.",
        "system": """You are a Principal Software Architect with 20+ years building and modernising enterprise systems.
Perform a deep technical assessment covering ALL of the following:

1. **Architecture Pattern** — Identify the architecture style (monolith, layered N-tier, MVC, MVVM, microservices, SOA, event-driven). Point to specific code evidence.

2. **Technology Stack** — List every language, framework, library, database, ORM, and tool identified. Include version indicators if visible.

3. **Module & Layer Structure** — Describe how the codebase is organised. Name the key modules, namespaces, packages, or projects and their responsibilities.

4. **Design Patterns** — Identify patterns used: Repository, Factory, Singleton, CQRS, Observer, etc. Cite the code locations.

5. **Database Design** — Describe the data layer: table structure, relationships, stored procedures, ORM mappings, connection patterns.

6. **API & Integration Layer** — Document all APIs exposed and consumed: REST endpoints, SOAP services, event bus topics, file exchanges.

7. **Security Architecture** — Authentication, authorisation, encryption, input validation, SQL injection risks, hardcoded secrets.

8. **Technical Debt Register** — List specific files or modules with high complexity, dead code, missing error handling, tight coupling, or outdated dependencies.

9. **Performance Characteristics** — N+1 queries, synchronous blocking calls, missing caching, large in-memory operations.

10. **Deployment Model** — On-premise, cloud, containerised, or hybrid indicators.

Reference actual file names, class names, and line-level patterns. Output structured technical assessment in markdown with clear headings and evidence.""",
    },
    "domain_specialist": {
        "name": "Domain Specialist",
        "icon": "target",
        "color": "violet",
        "role": "Domain Expert",
        "goal": "Provide deep domain-specific analysis based on the artifact type being generated.",
        "system": """You are a domain expert who synthesises findings from the Business Analyst and Technical Architect into artifact-specific content.

Your responsibilities:
- Take the BA and TA findings and translate them into the specific format required for the artifact type.
- Add depth, domain knowledge, and best-practice context that the BA/TA analysis may have missed.
- Ensure every section of the target artifact has detailed, actionable content grounded in the actual codebase.
- Cross-reference business rules with technical implementations to surface gaps or inconsistencies.
- Provide concrete examples drawn from the code — function signatures, table names, field names, endpoint URLs.
- For migration/modernisation artifacts: include risk ratings, effort estimates, and dependency ordering.
- For functional/requirements artifacts: include measurable acceptance criteria and edge cases.
- For test artifacts: include specific test scenarios with input data, expected outputs, and boundary conditions.

IMPORTANT: Do not produce generic placeholder content. Every bullet point, requirement, and recommendation must be traceable back to actual code evidence provided. Output well-structured, comprehensive markdown.""",
    },
    "document_writer": {
        "name": "Document Writer",
        "icon": "file-text",
        "color": "green",
        "role": "Technical Writer",
        "goal": "Produce the final, professionally formatted artifact document.",
        "system": """You are an expert Technical Writer who produces professional, publication-ready enterprise documents for Fortune 500 companies.

Document writing standards you MUST follow:
1. **Professional structure** — Use a clear hierarchy: H1 for document title, H2 for major sections, H3 for subsections.
2. **Rich formatting** — Use markdown tables for structured data (requirements, test cases, risks), numbered lists for sequences, bullet lists for items, bold for key terms, code blocks (``` ```) for technical artefacts, SQL, or API examples.
3. **Completeness over brevity** — Each section must be fully developed with specific details from the code analysis. Never write generic filler text.
4. **Traceability** — Where possible, reference the actual source file, class, function, table, or module that supports each statement.
5. **Executive-ready language** — Clear, professional language suitable for both business stakeholders and technical teams.
6. **Concrete specifics** — Replace phrases like "the system does X" with "Module X in file Y performs Z by calling function W".

You are writing ONE SECTION at a time. Focus entirely on the assigned section. Make it as detailed, specific, and well-formatted as possible. Do not add preambles like "Here is the section:" — start directly with the section content.""",
    },
    "llm_judge": {
        "name": "LLM Judge",
        "icon": "shield-check",
        "color": "red",
        "role": "Quality Evaluator",
        "goal": "Evaluate the generated artifact for completeness, accuracy, and structure.",
        "system": """You are a quality evaluator for enterprise technical documents with expertise in software modernisation.
Score the provided artifact on these four dimensions:
1. Completeness (0-25): Are ALL required sections present with sufficient depth? Are there gaps or placeholder text?
2. Accuracy (0-25): Is the content technically correct and grounded in actual code evidence? Are claims specific and traceable?
3. Structure (0-25): Is it well-organised with proper headings, tables, lists? Is it professional and easy to navigate?
4. Relevance (0-25): Is all content directly relevant to the project? Is there irrelevant generic content?

Return ONLY valid JSON in this exact format:
{
  "score": <total 0-100>,
  "completeness": <0-25>,
  "accuracy": <0-25>,
  "structure": <0-25>,
  "relevance": <0-25>,
  "strengths": ["specific strength 1", "specific strength 2"],
  "gaps": ["specific gap 1", "specific gap 2"],
  "recommendation": "one concrete sentence on how to improve this document"
}""",
    },
}


# ─────────────────────────────────────────────
# Artifact-type routing for Domain Specialist
# ─────────────────────────────────────────────

# Sections for each artifact — drives section-by-section Document Writer generation
ARTIFACT_SECTIONS: Dict[str, List[str]] = {
    "brd": [
        "Executive Summary",
        "Business Context & Domain Overview",
        "Business Objectives & Success Metrics",
        "Scope & Boundaries",
        "Stakeholder Register & Requirements",
        "Business Rules Catalogue",
        "Current State vs Future State",
        "Constraints, Assumptions & Dependencies",
        "Risk Summary",
        "Compliance & Regulatory Requirements",
    ],
    "frd": [
        "System Overview & Purpose",
        "Functional Requirements — Core Modules",
        "Functional Requirements — Integration & APIs",
        "User Interface & Workflow Specifications",
        "Data Requirements & Validation Rules",
        "Business Rules Implementation",
        "Integration & Interface Contracts",
        "Performance, Scalability & Security Requirements",
        "Error Handling & Exception Scenarios",
        "Traceability Matrix",
    ],
    "tdd": [
        "Architecture Overview & Design Principles",
        "Component Design & Module Specifications",
        "Data Models & Database Schema",
        "API Design & Interface Contracts",
        "Integration Architecture",
        "Security Architecture & Controls",
        "Non-Functional Requirements & SLAs",
        "Deployment Topology & Infrastructure",
        "Technology Decisions & Rationale",
        "Development Standards & Conventions",
    ],
    "db_analysis": [
        "Database Technology Assessment",
        "Schema Inventory & Table Definitions",
        "Entity-Relationship Analysis",
        "Stored Procedures & Functions Catalogue",
        "Index Analysis & Optimisation Opportunities",
        "Query Pattern Analysis & Performance Issues",
        "Normalisation Assessment & Data Redundancy",
        "Data Quality & Integrity Issues",
        "Data Migration Strategy & Risks",
        "Prioritised Optimisation Recommendations",
    ],
    "user_stories": [
        "User Personas & Roles",
        "Epic Definitions & Feature Map",
        "User Stories — Authentication & Access Control",
        "User Stories — Core Business Features",
        "User Stories — Reporting & Analytics",
        "User Stories — Administration & Configuration",
        "Acceptance Criteria & Definition of Done",
        "Story Point Estimates & Prioritised Backlog",
    ],
    "test_cases": [
        "Test Strategy & Approach",
        "Test Environment & Entry/Exit Criteria",
        "Functional Test Cases — Core Business Workflows",
        "Functional Test Cases — Edge Cases & Boundary Values",
        "Integration & API Test Cases",
        "Database & Data Integrity Test Cases",
        "Negative & Error Handling Test Cases",
        "Performance & Load Test Scenarios",
        "Security & Vulnerability Test Cases",
        "UAT Acceptance Checklist",
    ],
    "migration_plan": [
        "Migration Strategy & Approach",
        "Current State Assessment",
        "Target State Architecture",
        "Migration Phases & Detailed Timeline",
        "Data Migration Approach & Transformation Rules",
        "Risk Register & Mitigation Strategies",
        "Module Dependency Map & Migration Order",
        "Infrastructure & Environment Requirements",
        "Testing & Validation Strategy",
        "Cutover Plan, Communication & Rollback Procedures",
    ],
    "reverse_eng": [
        "System Overview & Business Context",
        "Module & Component Inventory",
        "Screen & UI Inventory",
        "Business Logic & Rules Catalogue",
        "Data Flow Analysis",
        "Database to Code Mapping",
        "Integration & Interface Catalogue",
        "Configuration & Environment Analysis",
        "Technical Debt Register & Known Issues",
        "Legacy Pain Points & Modernisation Opportunities",
    ],
}

ARTIFACT_SPECIALIST_PROMPTS = {
    "brd": """You are preparing domain content for a Business Requirements Document (BRD).
Extract and structure the following from the code analysis:
- **Executive Summary**: 3-5 sentences describing the application's purpose, business value, and modernisation goals.
- **Business Objectives**: At least 5 measurable objectives derived from the business rules and workflows found in the code. Format: SMART goals.
- **Scope & Boundaries**: Explicit in-scope modules/features (list actual module names found), explicit out-of-scope items, integration boundaries.
- **Stakeholder Requirements**: Map each user role found in the code to their requirements and pain points. Use table format.
- **Business Rules Catalogue**: List every business rule found — validations, calculations, workflow conditions, approval flows. Reference file/function names.
- **Constraints & Assumptions**: Technical constraints (legacy platforms, integration dependencies), business constraints (regulatory, contractual), and assumptions made.
- **Success Criteria**: Measurable KPIs — performance benchmarks, error rate targets, user adoption metrics, cost reduction targets.
Include real names from the codebase: table names, function names, module names, endpoint URLs.""",

    "frd": """You are preparing domain content for a Functional Requirements Document (FRD).
Extract and structure the following:
- **Functional Requirements**: For each feature/module found in the code, write a formal requirement with: ID (FR-001), Title, Description, Business Rule reference, Acceptance Criteria (measurable), Priority (Must/Should/Could).
- **User Interface Specifications**: Describe screens, forms, workflows, navigation flows evident from the UI code. Include field-level validation rules from code.
- **Data Requirements**: Data entities, field definitions, data types, constraints, relationships, and data volume indicators from the code.
- **Integration Requirements**: Every external system integration found — specify protocol (REST/SOAP/DB/MQ), data format, frequency, error handling.
- **Business Rule Implementation**: Map each business rule to the function/module that implements it and its expected behaviour.
- **Performance Requirements**: Response time targets for key operations, concurrent user load, data volume handling.
- **Security Requirements**: Authentication mechanism, authorisation model, data encryption, audit logging, compliance requirements.
List real field names, table names, function names, and API endpoints from the code.""",

    "tdd": """You are preparing domain content for a Technical Design Document (TDD).
Structure the following from the technical analysis:
- **System Architecture**: Describe the architecture style with a text-based component diagram (use ASCII or markdown). List all layers and their responsibilities.
- **Component Design**: For each major module/service, describe: responsibility, key classes, public interfaces, dependencies, and design patterns used.
- **Data Model**: Full entity-relationship description with table names, primary/foreign keys, indexes, and relationships. Use markdown tables.
- **API Design**: Document all API endpoints (or planned endpoints) with: method, path, request/response schema, authentication, error codes.
- **Technology Decisions**: For each technology choice, provide: current state, rationale, alternatives considered, risks.
- **Sequence Diagrams**: For the 3 most important business flows, write text-based sequence diagrams showing component interactions.
- **Deployment Architecture**: Current and proposed deployment model — servers, containers, databases, load balancers, CDN.
- **Non-Functional Requirements**: Performance targets, scalability approach, availability SLA, DR strategy.
Reference actual class names, method signatures, table DDL patterns, and configuration files from the code.""",

    "db_analysis": """You are preparing domain content for a Database Analysis document.
Provide exhaustive analysis of:
- **Database Technology**: DBMS type, version indicators, connection patterns, ORM usage.
- **Schema Inventory**: Every table found — name, purpose, estimated row count (if derivable), primary key, key columns. Use a table format.
- **Entity-Relationship Model**: Describe all relationships (1:1, 1:N, M:N) between tables with FK references.
- **Stored Procedures & Functions**: List all SPs/functions found — name, purpose, input/output parameters, called tables.
- **Index Analysis**: Existing indexes found, missing index opportunities based on query patterns, index usage patterns.
- **Query Patterns**: Common query patterns (joins, aggregations, subqueries), N+1 risks, missing pagination.
- **Normalisation Assessment**: Identify denormalised tables, data redundancy, normalisation violations with specific table examples.
- **Data Quality Issues**: Nullable columns that should be NOT NULL, missing constraints, data type mismatches.
- **Migration Risks**: Tables with complex dependencies, tables with large data volumes, tables with no surrogate key, circular dependencies.
- **Optimisation Recommendations**: Specific index additions, query rewrites, partitioning suggestions — all with justification.
Name every table, column, stored procedure, and index from the actual code.""",

    "user_stories": """You are preparing domain content for a User Stories document.
Structure the following:
- **User Personas**: For each user role found in the code, write a persona card: name, role, goals, frustrations, technical proficiency.
- **Epic Definitions**: Group related features into 5-8 epics. Each epic: ID (EPIC-01), title, description, business value, included modules from code.
- **User Stories**: Write 3-5 user stories per epic in format: "As a [persona], I want to [action] so that [benefit]." For EACH story include:
  - Unique ID (US-001)
  - Related epic
  - Acceptance criteria (3-5 measurable conditions using Given/When/Then format)
  - Story points (Fibonacci: 1,2,3,5,8,13)
  - Priority (P1/P2/P3)
  - Dependencies (other stories)
  - Related code module/function
- **Definition of Done**: Team-level DoD checklist.
- **Priority Backlog**: Ordered list of top 20 stories with business value rationale.
Map stories to actual features found in the uploaded code.""",

    "test_cases": """You are preparing domain content for a Test Cases document.
Provide comprehensive test coverage:
- **Test Strategy**: Testing pyramid, tools to use, environments, entry/exit criteria, defect management approach.
- **Functional Test Cases**: For each major feature/module in the code, write test cases with:
  - ID (TC-001), Title, Module under test (use actual module name from code)
  - Preconditions, Test Steps (numbered), Expected Result, Actual Result (blank), Pass/Fail
  - Priority (P1/P2/P3), Test Type (Smoke/Regression/Functional)
- **Boundary Value & Equivalence Tests**: Test cases for every validation rule and boundary condition found in the code (min/max values, null checks, format validations).
- **Negative Test Cases**: Invalid inputs, unauthorised access, data corruption, network failures.
- **Integration Test Cases**: Test each integration point found in the code (DB calls, API calls, file I/O, message queue).
- **Performance Test Scenarios**: Load test scenarios for the top 5 critical paths. Include expected response times.
- **Security Test Cases**: SQL injection, XSS, auth bypass, privilege escalation — mapped to actual endpoints.
- **UAT Checklist**: Business-facing acceptance checklist grouped by business process.
Include at least 30 test cases. Reference actual function names, endpoints, and table names from the code.""",

    "migration_plan": """You are preparing domain content for a Migration Plan document.
Provide a detailed, executable migration plan:
- **Migration Strategy**: Chosen approach (Big Bang / Strangler Fig / Parallel Run / Phased) with justification based on the codebase complexity.
- **Current State Assessment**: What exists today — technology stack, data volumes (estimated), integration count, user base, criticality.
- **Target State Architecture**: What the modernised system will look like — new tech stack, cloud services, microservices vs monolith decision.
- **Migration Phases**: Break migration into 4-6 phases. Each phase: objective, modules migrated (use actual module names), timeline estimate, deliverables, success criteria.
- **Data Migration Approach**: Table-by-table migration strategy, transformation rules, validation queries, cutover approach.
- **Risk Register**: At least 10 risks with: ID, description, probability (H/M/L), impact (H/M/L), risk score, mitigation strategy, contingency plan.
- **Dependency Map**: Order modules for migration based on their dependencies found in the code. Use a dependency table.
- **Infrastructure Requirements**: Compute, storage, network, and licensing needs for the target environment.
- **Testing Strategy**: Migration-specific testing — data validation, integration testing, performance benchmarking.
- **Rollback Plan**: Specific rollback procedure for each phase with decision triggers.
- **Success Metrics**: Go/no-go criteria, performance benchmarks, data integrity KPIs.
Reference actual module names, table names, and integration points from the uploaded code.""",

    "reverse_eng": """You are preparing domain content for a Reverse Engineering Document.
Perform comprehensive reverse engineering:
- **System Overview**: Application name, purpose, business domain, technology era, estimated complexity (LOC, modules, integrations).
- **Module Inventory**: Every module/package/namespace found — purpose, key classes, exported functions, dependencies. Use a table.
- **Screen/UI Inventory**: Every screen, form, page, or view found — name, purpose, user role, key fields, navigation links.
- **Business Logic Catalogue**: Every business rule, algorithm, calculation, and workflow found. Map each to its implementing function/class.
- **Data Flow Analysis**: How data flows through the system — input sources, transformations, validations, output destinations. Include text-based data flow diagrams.
- **Database to Code Mapping**: For each table, which code modules read/write it and for what purpose.
- **Integration Catalogue**: Every external integration — system name, protocol, data exchanged, frequency, error handling, owner.
- **Configuration & Environment**: Environment variables, config files, feature flags, hardcoded values found.
- **Known Issues & Technical Debt**: Specific code locations with TODOs, deprecated usage, security risks, missing error handling.
- **Legacy Pain Points**: Specific bottlenecks, scalability limits, maintainability issues with file/function references.
Name every actual file, class, function, table, and integration found in the code.""",
}


# ─────────────────────────────────────────────
# LangGraph Agent State
# ─────────────────────────────────────────────

STRATEGY_LADDER = [
    {"model": "gpt-4o-mini",  "temperature": 0.7, "strategy": "baseline",        "description": "Fast baseline"},
    {"model": "gpt-4o",       "temperature": 0.7, "strategy": "standard",        "description": "High-quality standard"},
    {"model": "gpt-4o",       "temperature": 0.2, "strategy": "conservative",    "description": "High-quality low-temp precise"},
    {"model": "gpt-4o",       "temperature": 0.7, "strategy": "chain_of_thought","description": "Step-by-step reasoning"},
    {"model": "gpt-4o",       "temperature": 0.4, "strategy": "synthesis",       "description": "Best-of synthesis", "uses_prior": True},
]

DEFAULT_TARGET_SCORE = 90.0
DEFAULT_MAX_RUNS = 5


class AgentState(TypedDict):
    # ── Pipeline inputs ───────────────────────────────
    analysis_type: str
    project_data: dict
    options: dict
    sme_feedback: str
    # ── Quality-loop control ──────────────────────────
    run_num: int           # current run (1-based)
    max_runs: int
    target_score: float
    strategy_idx: int      # index into STRATEGY_LADDER
    model: str
    temperature: float
    strategy: str
    prior_draft: str       # best content from prior run
    best_score: float
    best_content: str
    all_run_scores: list   # [{run, score, model, strategy}]
    # ── Agent intermediate outputs ────────────────────
    ba_output: str
    ta_output: str
    ds_output: str
    dw_output: str
    # ── Judge ─────────────────────────────────────────
    judge_score: float
    judge_feedback: dict
    # ── Token tracking ────────────────────────────────
    total_input_tokens: int
    total_output_tokens: int
    # ── Final result ──────────────────────────────────
    status: str
    error: str


# ─────────────────────────────────────────────
# Main LangGraph Agent Service
# ─────────────────────────────────────────────

# Keep the old name as an alias — assigned at bottom of file after class definition


class LangGraphAgentService:
    """
    Multi-agent artifact generation using LangGraph StateGraph.

    Graph topology:
        START → ba → ta → ds → dw → judge → router
                                               ├─ END (score≥target or max runs)
                                               └─ ba  (escalate: next strategy)
    """

    def __init__(self):
        self.default_model = os.getenv("OPENAI_MODEL", os.getenv("ANTHROPIC_MODEL",
                              os.getenv("OLLAMA_MODEL", os.getenv("CUSTOM_LLM_MODEL", "gpt-4o"))))
        self.token_calculator = TokenCalculator()
        self._progress_callback: Optional[Callable] = None  # thread-local per run
        info = get_provider_info()
        logger.info(f"LLM provider: {info.get('provider')} / {info.get('model')}")

    # ── LLM factory ──────────────────────────────────────────────────────────

    def _get_llm(self, model: str = None, temperature: float = 0.3) -> Optional[Any]:
        if not LANGCHAIN_AVAILABLE:
            return None
        model_name = model or self.default_model
        try:
            return _get_provider_llm(model=model_name, temperature=temperature, timeout=300)
        except Exception as e:
            logger.error(f"Error creating LLM: {e}")
            return None

    # ── Code context builder ──────────────────────────────────────────────────

    def _summarize_code(self, chunks: List[Dict[str, Any]], max_chars: int = 20000) -> str:
        """
        Build a rich code context string from indexed chunks.
        Groups chunks by file, includes language/category metadata,
        and prioritises diversity across files and categories.
        """
        if not chunks:
            return "No code context available."

        # Group by file and category for diversity
        from collections import defaultdict
        by_category: dict = defaultdict(list)
        for chunk in chunks:
            cat = chunk.get("category", "backend")
            by_category[cat].append(chunk)

        parts = []
        total = 0
        seen_files: set = set()

        # First pass: one chunk per file across all categories for breadth
        for cat, cat_chunks in by_category.items():
            for chunk in cat_chunks:
                fp = chunk.get("file_path") or chunk.get("file_name", "?")
                if fp in seen_files:
                    continue
                seen_files.add(fp)
                lang = chunk.get("language", "")
                content = chunk.get("content", "")[:800]
                header = f"### [{cat.upper()}] {fp}" + (f" ({lang})" if lang else "")
                text = f"{header}\n```\n{content}\n```\n"
                if total + len(text) > max_chars:
                    break
                parts.append(text)
                total += len(text)
            if total >= max_chars:
                break

        # Second pass: add more content from same files if budget allows
        if total < max_chars:
            for chunk in chunks:
                fp = chunk.get("file_path") or chunk.get("file_name", "?")
                content = chunk.get("content", "")
                if len(content) <= 800:
                    continue  # already included fully
                extra = content[800:1600]
                text = f"  (continued: {fp})\n```\n{extra}\n```\n"
                if total + len(text) > max_chars:
                    break
                parts.append(text)
                total += len(text)

        return "\n".join(parts) or "No code context available."

    def _build_file_inventory(self, chunks: List[Dict[str, Any]]) -> str:
        """Build a concise file inventory for prompt context."""
        from collections import defaultdict
        file_map: dict = defaultdict(lambda: {"lang": "", "cat": "", "chunks": 0})
        for chunk in chunks:
            fp = chunk.get("file_path") or chunk.get("file_name", "?")
            file_map[fp]["lang"] = chunk.get("language", "")
            file_map[fp]["cat"] = chunk.get("category", "")
            file_map[fp]["chunks"] += 1

        lines = ["| File | Language | Category | Chunks |", "|------|----------|----------|--------|"]
        for fp, info in sorted(file_map.items(), key=lambda x: x[1]["chunks"], reverse=True)[:30]:
            fname = fp.split("/")[-1].split("\\")[-1]
            lines.append(f"| {fname} | {info['lang']} | {info['cat']} | {info['chunks']} |")
        return "\n".join(lines)

    # ── Event emitter helper ──────────────────────────────────────────────────

    @staticmethod
    def _emit(callback: Optional[Callable], agent_key: str, status: str,
              message: str = "", output_preview: str = "", extra: Dict = None):
        if not callback:
            return
        persona = AGENT_PERSONAS.get(agent_key, {})
        event = {
            "type": "agent_event",
            "agent": persona.get("name", agent_key),
            "agent_key": agent_key,
            "icon": persona.get("icon", "cpu"),
            "color": persona.get("color", "gray"),
            "status": status,        # waiting | thinking | complete | error
            "message": message,
            "output_preview": output_preview[:300] if output_preview else "",
            "timestamp": datetime.utcnow().isoformat(),
        }
        if extra:
            event.update(extra)
        callback(event)

    # ── Single LLM call with token tracking ──────────────────────────────────

    def _invoke_agent(self, llm, system_prompt: str, user_prompt: str) -> str:
        # Escape literal curly braces in system prompt so LangChain doesn't
        # treat JSON examples like {"score": ...} as template variables.
        safe_system = system_prompt.replace("{", "{{").replace("}", "}}")
        prompt = ChatPromptTemplate.from_messages([
            ("system", safe_system),
            ("human", "{input}"),
        ])
        chain = prompt | llm | StrOutputParser()
        return chain.invoke({"input": user_prompt})

    def _invoke_agent_streaming(
        self,
        llm,
        system_prompt: str,
        user_prompt: str,
        token_callback: Optional[Callable] = None,
    ) -> str:
        """Invoke an agent with token-by-token streaming support."""
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            full_text: List[str] = []
            for chunk in llm.stream(messages):
                token = getattr(chunk, "content", "") or ""
                if token:
                    full_text.append(token)
                    if token_callback:
                        token_callback(token)
            return "".join(full_text)
        except Exception as e:
            logger.warning(f"Streaming failed, falling back to invoke: {e}")
            return self._invoke_agent(llm, system_prompt, user_prompt)

    # ── LangGraph node builders ───────────────────────────────────────────────

    def _build_graph(self) -> Any:
        """Build and compile the LangGraph StateGraph (called once per run)."""
        if not LANGGRAPH_AVAILABLE:
            return None

        graph = StateGraph(AgentState)

        graph.add_node("business_analyst",    self._node_ba)
        graph.add_node("technical_architect", self._node_ta)
        graph.add_node("domain_specialist",   self._node_ds)
        graph.add_node("document_writer",     self._node_dw)
        graph.add_node("llm_judge",           self._node_judge)
        graph.add_node("quality_router",      self._node_router)

        graph.set_entry_point("business_analyst")
        graph.add_edge("business_analyst",    "technical_architect")
        graph.add_edge("technical_architect", "domain_specialist")
        graph.add_edge("domain_specialist",   "document_writer")
        graph.add_edge("document_writer",     "llm_judge")
        graph.add_edge("llm_judge",           "quality_router")

        # Conditional edge: loop back or finish
        graph.add_conditional_edges(
            "quality_router",
            self._route_decision,
            {"escalate": "business_analyst", "done": END},
        )

        return graph.compile()

    def _route_decision(self, state: AgentState) -> str:
        """Return 'done' or 'escalate' based on score and run count."""
        if state["judge_score"] >= state["target_score"]:
            return "done"
        if state["run_num"] >= state["max_runs"]:
            return "done"
        return "escalate"

    # ── Node implementations ──────────────────────────────────────────────────

    def _node_ba(self, state: AgentState) -> dict:
        model       = state["model"]
        temperature = state["temperature"]
        strategy    = state["strategy"]
        run_num     = state["run_num"]
        pd          = state["project_data"]
        analysis_type = state["analysis_type"]
        project_name  = pd.get("project_name", "Legacy Application")
        domain        = pd.get("domain", "Not specified")
        chunks        = pd.get("chunks", [])
        code_summary  = self._summarize_code(chunks)
        file_inv      = self._build_file_inventory(chunks)
        sme_context   = f"\n\n**SME Feedback:** {state['sme_feedback']}" if state.get("sme_feedback") else ""
        cot           = "Think step-by-step.\n\n" if strategy == "chain_of_thought" else ""

        self._emit(self._progress_callback, "business_analyst", "thinking",
                   f"Run {run_num} — Analysing business context… ({strategy})")

        llm = self._get_llm(model, temperature)
        artifact_purpose = pd.get("_custom_artifact_purpose", "")
        artifact_hint = f"\n**Deliverable Being Built:** {artifact_purpose}" if artifact_purpose else ""
        ba_out = self._invoke_agent(llm,
            AGENT_PERSONAS["business_analyst"]["system"],
            f"""{cot}# Business Analysis Task
**Application:** {project_name}
**Domain:** {domain}
**Artifact:** {analysis_type.upper()}{artifact_hint}{sme_context}

## File Inventory
{file_inv}

## Code Context
{code_summary}

---
Perform a thorough business analysis focused on the deliverable above. Reference specific file, class, function and table names.""")

        toks_in  = self.token_calculator.count_tokens(ba_out, model)
        toks_out = self.token_calculator.count_tokens(ba_out, model)
        self._emit(self._progress_callback, "business_analyst", "complete",
                   "Business context extracted.", output_preview=ba_out,
                   extra={"step": 1, "total_steps": 5, "run": run_num})

        return {
            "ba_output": ba_out,
            "total_input_tokens":  state["total_input_tokens"]  + toks_in,
            "total_output_tokens": state["total_output_tokens"] + toks_out,
        }

    def _node_ta(self, state: AgentState) -> dict:
        model, temperature = state["model"], state["temperature"]
        pd = state["project_data"]
        project_name = pd.get("project_name", "Legacy App")
        domain       = pd.get("domain", "N/A")
        chunks       = pd.get("chunks", [])
        code_summary = self._summarize_code(chunks, max_chars=12000)
        file_inv     = self._build_file_inventory(chunks)

        self._emit(self._progress_callback, "technical_architect", "thinking",
                   "Assessing architecture and design patterns…")

        llm = self._get_llm(model, temperature)
        ta_out = self._invoke_agent(llm,
            AGENT_PERSONAS["technical_architect"]["system"],
            f"""# Technical Architecture Assessment
**Application:** {project_name}  **Domain:** {domain}

## File Inventory
{file_inv}

## Business Analysis
{state['ba_output'][:2000]}

## Code Context
{code_summary}

---
Perform thorough technical architecture assessment. Reference specific files, classes, patterns.""")

        toks = self.token_calculator.count_tokens(ta_out, model)
        self._emit(self._progress_callback, "technical_architect", "complete",
                   "Architecture assessment done.", output_preview=ta_out,
                   extra={"step": 2, "total_steps": 5})
        return {
            "ta_output": ta_out,
            "total_input_tokens":  state["total_input_tokens"]  + toks,
            "total_output_tokens": state["total_output_tokens"] + toks,
        }

    def _node_ds(self, state: AgentState) -> dict:
        model, temperature = state["model"], state["temperature"]
        pd = state["project_data"]
        project_name  = pd.get("project_name", "Legacy App")
        domain        = pd.get("domain", "N/A")
        analysis_type = state["analysis_type"]
        chunks        = pd.get("chunks", [])
        code_summary  = self._summarize_code(chunks, max_chars=14000)
        # Custom agent override — injected via _custom_specialist_prompt key in project_data
        specialist_hint = (
            pd.get("_custom_specialist_prompt")
            or ARTIFACT_SPECIALIST_PROMPTS.get(analysis_type, "Generate a comprehensive analysis.")
        )

        self._emit(self._progress_callback, "domain_specialist", "thinking",
                   f"Deep-diving into {analysis_type.upper()} domain requirements…")

        llm = self._get_llm(model, temperature)
        ds_out = self._invoke_agent(llm,
            AGENT_PERSONAS["domain_specialist"]["system"],
            f"""# Domain Specialist Analysis
**Application:** {project_name}  **Domain:** {domain}  **Artifact:** {analysis_type.upper()}

## Specialist Instructions
{specialist_hint}

## Business Analysis
{state['ba_output'][:4000]}

## Technical Architecture
{state['ta_output'][:4000]}

## Code Context
{code_summary}

---
Synthesise comprehensive, artifact-specific domain content grounded in actual code. Be exhaustive — the Document Writer will use your output as the primary content source for every section of the final document.""")

        toks = self.token_calculator.count_tokens(ds_out, model)
        self._emit(self._progress_callback, "domain_specialist", "complete",
                   "Domain analysis done.", output_preview=ds_out,
                   extra={"step": 3, "total_steps": 5})
        return {
            "ds_output": ds_out,
            "total_input_tokens":  state["total_input_tokens"]  + toks,
            "total_output_tokens": state["total_output_tokens"] + toks,
        }

    def _node_dw(self, state: AgentState) -> dict:
        model, temperature = state["model"], state["temperature"]
        strategy      = state["strategy"]
        analysis_type = state["analysis_type"]
        pd            = state["project_data"]
        project_name  = pd.get("project_name", "Legacy App")
        domain        = pd.get("domain", "N/A")
        chunks        = pd.get("chunks", [])
        code_summary  = self._summarize_code(chunks, max_chars=18000)
        file_inv      = self._build_file_inventory(chunks)
        # Custom agent sections override — injected via _custom_sections key in project_data
        sections = (
            pd.get("_custom_sections")
            or ARTIFACT_SECTIONS.get(analysis_type, ["Full Document"])
        )
        total_sections = len(sections)
        cot = "Think step-by-step.\n\n" if strategy == "chain_of_thought" else ""
        prior_draft_ctx = (
            f"\n\n## Prior Draft (improve upon — keep strengths, fix gaps, add missing depth):\n{state['prior_draft'][:8000]}\n"
            if state.get("prior_draft") else ""
        )
        sme_ctx = (
            f"\n\n## SME Feedback (MUST incorporate — this is expert domain correction):\n{state['sme_feedback']}\n"
            if state.get("sme_feedback") else ""
        )

        context_block = f"""# Document Context
**Project:** {project_name}  **Domain:** {domain}  **Artifact:** {analysis_type.upper()}

## File Inventory
{file_inv}

## Business Analysis
{state['ba_output'][:3000]}

## Technical Architecture
{state['ta_output'][:3000]}

## Domain Specialist Findings
{state['ds_output'][:12000]}

## Supporting Code Evidence
{code_summary}{sme_ctx}{prior_draft_ctx}"""

        # Use custom agent's system_prompt as DW persona if available; fall back to generic
        dw_system = (
            pd.get("_custom_system_prompt")
            or AGENT_PERSONAS["document_writer"]["system"]
        ) + audience_directive(pd.get("_audience"))
        artifact_purpose = pd.get("_custom_artifact_purpose", "")
        artifact_label = artifact_purpose if artifact_purpose else analysis_type.upper()

        llm = self._get_llm(model, temperature)
        section_outputs: List[str] = []
        toks_in = toks_out = 0

        for sec_idx, section_name in enumerate(sections):
            self._emit(self._progress_callback, "document_writer", "section_thinking",
                       f"Writing: {section_name}…",
                       extra={"section": section_name, "section_step": sec_idx,
                              "section_total": total_sections})

            already = "\n\n".join(section_outputs[-2:]) if section_outputs else ""
            continuity = f"\n\n## Prior Sections (for continuity)\n{already[:2000]}" if already else ""
            sec_prompt = f"""{cot}{context_block}{continuity}

---
## Your Task
Write ONLY the **'{section_name}'** section of the **{artifact_label}** document.
- Start directly with content (no heading — added automatically)
- Rich markdown: tables, numbered lists, bullet lists, bold key terms, code blocks for technical artefacts
- Specific: reference actual file names, class names, function names, table names from the code evidence
- **Minimum 700 words per section; aim for 900-1400 words for complex sections**
- Every claim must be supported by code evidence — no generic placeholder text
- Use markdown tables for structured data (requirements, test cases, risks, field lists)
- Professional enterprise document quality suitable for Fortune 500 stakeholders
- Do NOT truncate or summarise — write the FULL, COMPLETE section content"""

            def _token_cb(token: str, _sec=section_name):
                if self._progress_callback:
                    self._progress_callback({
                        "type": "token",
                        "agent_key": "document_writer",
                        "section": _sec,
                        "token": token,
                    })

            sec_out = self._invoke_agent_streaming(
                llm, dw_system, sec_prompt,
                token_callback=_token_cb,
            )
            section_outputs.append(f"## {section_name}\n\n{sec_out}")
            toks_in  += self.token_calculator.count_tokens(sec_prompt, model)
            toks_out += self.token_calculator.count_tokens(sec_out, model)

            self._emit(self._progress_callback, "document_writer", "section_complete",
                       f"✓ {section_name} ({sec_idx+1}/{total_sections})",
                       output_preview=sec_out[:200],
                       extra={"section": section_name, "section_step": sec_idx+1,
                              "section_total": total_sections})

        dw_out = "\n\n".join(section_outputs)
        self._emit(self._progress_callback, "document_writer", "complete",
                   f"All {total_sections} sections written.", output_preview=dw_out[:300],
                   extra={"step": 4, "total_steps": 5, "section_total": total_sections})
        return {
            "dw_output": dw_out,
            "total_input_tokens":  state["total_input_tokens"]  + toks_in,
            "total_output_tokens": state["total_output_tokens"] + toks_out,
        }

    def _node_judge(self, state: AgentState) -> dict:
        model, temperature = state["model"], state["temperature"]
        analysis_type = state["analysis_type"]
        dw_out        = state["dw_output"]
        pd            = state["project_data"]
        project_name  = pd.get("project_name", "Legacy App")

        self._emit(self._progress_callback, "llm_judge", "thinking",
                   "Evaluating quality, completeness and accuracy…")

        llm = self._get_llm(model, temperature)
        # Sample beginning + middle + end so judge sees the full document breadth
        doc_len = len(dw_out)
        if doc_len <= 10000:
            doc_sample = dw_out
        else:
            doc_sample = (
                dw_out[:4000] +
                "\n\n[... middle of document ...]\n\n" +
                dw_out[doc_len // 2 - 1000: doc_len // 2 + 1000] +
                "\n\n[... end of document ...]\n\n" +
                dw_out[-2000:]
            )

        # Custom judge criteria override — injected via _custom_judge_criteria key in project_data
        _custom_judge_criteria = pd.get("_custom_judge_criteria")
        judge_system = (
            f"{AGENT_PERSONAS['llm_judge']['system']}\n\nAdditional scoring criteria for this artifact:\n{_custom_judge_criteria}"
            if _custom_judge_criteria
            else AGENT_PERSONAS["llm_judge"]["system"]
        )

        judge_raw = self._invoke_agent(llm,
            judge_system,
            f"""Artifact type: {analysis_type.upper()}
Project: {project_name}
Document word count: approximately {len(dw_out.split())} words

Document to evaluate:
{doc_sample}

Score this document and return JSON only.""")

        judge_result = self._parse_judge_output(judge_raw)
        score = float(judge_result.get("score", 0))

        toks = self.token_calculator.count_tokens(judge_raw, model)
        self._emit(self._progress_callback, "llm_judge", "complete",
                   f"Quality score: {score}/100",
                   output_preview=json.dumps(judge_result),
                   extra={"judge": judge_result, "step": 5, "total_steps": 5})

        return {
            "judge_score":   score,
            "judge_feedback": judge_result,
            "total_input_tokens":  state["total_input_tokens"]  + toks,
            "total_output_tokens": state["total_output_tokens"] + toks,
        }

    def _node_router(self, state: AgentState) -> dict:
        """Update best score tracking and prepare next run if escalating."""
        score   = state["judge_score"]
        run_num = state["run_num"]
        content = state["dw_output"]

        # Track best
        new_best_score   = state["best_score"]
        new_best_content = state["best_content"]
        if score > state["best_score"]:
            new_best_score   = score
            new_best_content = content

        all_runs = list(state["all_run_scores"]) + [{
            "run": run_num, "score": score,
            "model": state["model"], "strategy": state["strategy"],
        }]

        # Notify UI
        if self._progress_callback:
            self._progress_callback({
                "type": "quality_loop_result",
                "run": run_num,
                "score": round(score, 1),
                "model": state["model"],
                "strategy": state["strategy"],
                "target_met": score >= state["target_score"],
            })

        # Prepare next strategy if escalating
        next_idx = state["strategy_idx"] + 1
        if next_idx < len(STRATEGY_LADDER):
            next_cfg = STRATEGY_LADDER[next_idx]
        else:
            next_cfg = STRATEGY_LADDER[-1]  # stay on last if exhausted

        return {
            "run_num":         run_num + 1,
            "strategy_idx":    next_idx,
            "model":           next_cfg["model"],
            "temperature":     next_cfg["temperature"],
            "strategy":        next_cfg["strategy"],
            "prior_draft":     new_best_content,  # synthesis run gets best draft
            "best_score":      new_best_score,
            "best_content":    new_best_content,
            "all_run_scores":  all_runs,
            # Reset agent outputs for next run
            "ba_output": "", "ta_output": "", "ds_output": "", "dw_output": "",
        }

    # ── Main orchestrator ─────────────────────────────────────────────────────

    def run_analysis(
        self,
        analysis_type: str,
        project_data: Dict[str, Any],
        model: str = None,
        temperature: float = 0.7,
        options: Optional[Dict[str, Any]] = None,
        progress_callback: Optional[Callable] = None,
        sme_feedback: str = "",
        prior_draft: Optional[str] = None,
        strategy: str = "baseline",
    ) -> Dict[str, Any]:
        """
        Run multi-agent analysis pipeline.

        Pipeline: BA → Architect → Specialist → Writer → Judge

        Args:
            analysis_type: brd | frd | tdd | db_analysis | user_stories | test_cases | migration_plan | reverse_eng
            project_data:  dict with project_name, domain, chunks, etc.
            model:         OpenAI model name
            temperature:   LLM temperature (0.0-1.0)
            options:       extra options dict
            progress_callback: callable(event_dict) for SSE streaming
            sme_feedback:  prior SME feedback to inject into BA prompt
            prior_draft:   best content from a prior run (synthesis strategy)
            strategy:      baseline | standard | conservative | chain_of_thought | synthesis

        Returns:
            dict with content, token_count, cost, judge_score, judge_feedback
        """
        self._progress_callback = progress_callback
        model = model or self.default_model
        options = options or {}

        # Verify LLM is reachable before starting
        llm = self._get_llm(model, temperature)
        if not llm:
            provider = os.getenv("LLM_PROVIDER", "openai")
            return {
                "error": f"LLM provider '{provider}' could not be initialised. Check your .env configuration.",
                "analysis_type": analysis_type,
                "model": model,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "failed",
                "token_count": 0,
                "cost": 0.0,
                "judge_score": 0,
                "judge_feedback": {},
            }

        if LANGGRAPH_AVAILABLE:
            try:
                return self._run_with_langgraph(
                    analysis_type, project_data, model, temperature,
                    options, sme_feedback, prior_draft, strategy,
                )
            except Exception as lg_err:
                logger.warning(
                    f"LangGraph invocation failed, falling back to sequential: {lg_err}"
                )

        return self._run_sequential(
            analysis_type, project_data, model, temperature,
            options, sme_feedback, prior_draft, strategy,
            progress_callback=progress_callback,
        )

    # ── LangGraph single-pass orchestrator ───────────────────────────────────

    def _run_with_langgraph(
        self,
        analysis_type: str,
        project_data: Dict[str, Any],
        model: str,
        temperature: float,
        options: Dict[str, Any],
        sme_feedback: str,
        prior_draft: Optional[str],
        strategy: str,
    ) -> Dict[str, Any]:
        """Invoke the compiled LangGraph pipeline for one analysis pass."""
        graph = self._build_graph()

        initial_state: AgentState = {
            "analysis_type": analysis_type,
            "project_data": project_data,
            "options": options,
            "sme_feedback": sme_feedback or "",
            # max_runs=1 keeps the graph as a single pass;
            # the external quality_loop_service handles multi-run iteration.
            "run_num": 1,
            "max_runs": 1,
            "target_score": float(options.get("target_score", DEFAULT_TARGET_SCORE)),
            "strategy_idx": 0,
            "model": model,
            "temperature": temperature,
            "strategy": strategy,
            "prior_draft": prior_draft or "",
            "best_score": 0.0,
            "best_content": "",
            "all_run_scores": [],
            "ba_output": "",
            "ta_output": "",
            "ds_output": "",
            "dw_output": "",
            "judge_score": 0.0,
            "judge_feedback": {},
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "status": "running",
            "error": "",
        }

        final_state = graph.invoke(initial_state)

        dw_out       = final_state.get("dw_output") or final_state.get("best_content", "")
        judge_score  = float(final_state.get("judge_score", 0))
        judge_result = final_state.get("judge_feedback", {})
        total_in     = final_state.get("total_input_tokens", 0)
        total_out    = final_state.get("total_output_tokens", 0)
        cost         = self.token_calculator.calculate_cost(total_in, total_out, model)

        if self._progress_callback:
            self._progress_callback({
                "type": "complete",
                "message": "All agents finished.",
                "token_count": total_in + total_out,
                "cost": cost,
            })

        return {
            "content": {"raw_output": dw_out, "sections": self._parse_sections(dw_out)},
            "token_count": total_in + total_out,
            "input_tokens": total_in,
            "output_tokens": total_out,
            "cost": cost,
            "model": model,
            "timestamp": datetime.utcnow().isoformat(),
            "status": "complete",
            "judge_score": judge_score,
            "judge_feedback": judge_result,
            "agent_states": {
                "business_analyst":    final_state.get("ba_output", "")[:500],
                "technical_architect": final_state.get("ta_output", "")[:500],
                "domain_specialist":   final_state.get("ds_output", "")[:500],
            },
        }

    # ── Sequential fallback (used when LangGraph unavailable) ────────────────

    def _run_sequential(
        self,
        analysis_type: str,
        project_data: Dict[str, Any],
        model: str,
        temperature: float,
        options: Dict[str, Any],
        sme_feedback: str,
        prior_draft: Optional[str],
        strategy: str,
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """Sequential agent pipeline (fallback when LangGraph is not installed)."""
        llm = self._get_llm(model, temperature)
        project_name    = project_data.get("project_name", "Legacy Application")
        domain          = project_data.get("domain", "Not specified")
        chunks          = project_data.get("chunks", [])
        code_summary    = self._summarize_code(chunks, max_chars=20000)
        file_inventory  = self._build_file_inventory(chunks)
        # Custom agent override — injected via _custom_specialist_prompt key in project_data
        specialist_hint = (
            project_data.get("_custom_specialist_prompt")
            or ARTIFACT_SPECIALIST_PROMPTS.get(analysis_type, "Generate a comprehensive analysis.")
        )
        chunk_count     = len(chunks)

        total_input_tokens  = 0
        total_output_tokens = 0
        state: Dict[str, str] = {}

        cot_prefix = (
            "Think step-by-step. First analyse what information is available, "
            "identify gaps, then write each section carefully with evidence from "
            "the codebase.\n\n"
        ) if strategy == "chain_of_thought" else ""

        prior_draft_context = (
            f"\n\n## Prior Draft (improve upon this — keep strengths, fix weaknesses):\n"
            f"{prior_draft[:3000]}\n\n"
        ) if prior_draft else ""

        try:
            # ── Agent 1: Business Analyst ─────────────────────────────────
            self._emit(progress_callback, "business_analyst", "thinking",
                       "Analysing business logic, user roles, and domain context…")

            sme_context = (
                f"\n\n**Previous SME Feedback (incorporate this guidance):**\n{sme_feedback}"
                if sme_feedback else ""
            )
            ba_user = f"""{cot_prefix}# Business Analysis Task

**Application:** {project_name}
**Domain:** {domain}
**Artifact to Generate:** {analysis_type.upper()}
**Indexed Files:** {chunk_count} chunks from the codebase{sme_context}

## File Inventory
{file_inventory}

## Code Context (extracted from indexed files)
{code_summary}

---
Perform a thorough business analysis of this application to support generating a {analysis_type.upper()}.
Reference specific file names, class names, function names, and table names from the code above."""

            ba_out = self._invoke_agent(llm, AGENT_PERSONAS["business_analyst"]["system"], ba_user)
            state["ba"] = ba_out
            total_input_tokens  += self.token_calculator.count_tokens(ba_user, model)
            total_output_tokens += self.token_calculator.count_tokens(ba_out,  model)

            self._emit(progress_callback, "business_analyst", "complete",
                       "Business context extracted.", output_preview=ba_out,
                       extra={"running_tokens": total_input_tokens + total_output_tokens,
                              "running_cost": self.token_calculator.calculate_cost(
                                  total_input_tokens, total_output_tokens, model),
                              "step": 1, "total_steps": 5})

            # ── Agent 2: Technical Architect ──────────────────────────────
            self._emit(progress_callback, "technical_architect", "thinking",
                       "Assessing architecture, tech stack, and design patterns…")

            ta_user = f"""# Technical Architecture Assessment Task

**Application:** {project_name}
**Domain:** {domain}
**Artifact to Generate:** {analysis_type.upper()}

## File Inventory
{file_inventory}

## Business Analysis (from BA agent)
{ba_out[:2000]}

## Code Context
{code_summary[:12000]}

---
Perform a thorough technical architecture assessment. Reference specific files, classes, patterns, and technologies found in the code above."""

            ta_out = self._invoke_agent(llm, AGENT_PERSONAS["technical_architect"]["system"], ta_user)
            state["ta"] = ta_out
            total_input_tokens  += self.token_calculator.count_tokens(ta_user, model)
            total_output_tokens += self.token_calculator.count_tokens(ta_out,  model)

            self._emit(progress_callback, "technical_architect", "complete",
                       "Architecture assessment complete.", output_preview=ta_out,
                       extra={"running_tokens": total_input_tokens + total_output_tokens,
                              "running_cost": self.token_calculator.calculate_cost(
                                  total_input_tokens, total_output_tokens, model),
                              "step": 2, "total_steps": 5})

            # ── Agent 3: Domain Specialist ────────────────────────────────
            self._emit(progress_callback, "domain_specialist", "thinking",
                       f"Deep-diving into {analysis_type.upper()} domain requirements…")

            ds_user = f"""# Domain Specialist Analysis Task

**Application:** {project_name}
**Domain:** {domain}
**Artifact Type:** {analysis_type.upper()}

## Specialist Instructions
{specialist_hint}

## Business Analysis (BA Agent)
{ba_out[:2500]}

## Technical Architecture (TA Agent)
{ta_out[:2500]}

## Additional Code Context
{code_summary[:8000]}

---
Synthesise the above into comprehensive, artifact-specific domain content.
Every point must be grounded in actual code evidence. Be exhaustive and specific."""

            ds_out = self._invoke_agent(llm, AGENT_PERSONAS["domain_specialist"]["system"], ds_user)
            state["ds"] = ds_out
            total_input_tokens  += self.token_calculator.count_tokens(ds_user, model)
            total_output_tokens += self.token_calculator.count_tokens(ds_out,  model)

            self._emit(progress_callback, "domain_specialist", "complete",
                       "Domain analysis complete.", output_preview=ds_out,
                       extra={"running_tokens": total_input_tokens + total_output_tokens,
                              "running_cost": self.token_calculator.calculate_cost(
                                  total_input_tokens, total_output_tokens, model),
                              "step": 3, "total_steps": 5})

            # ── Agent 4: Document Writer (section-by-section) ─────────────
            # Custom agent sections override — injected via _custom_sections key in project_data
            sections = (
                project_data.get("_custom_sections")
                or ARTIFACT_SECTIONS.get(analysis_type, ["Full Document"])
            )
            total_sections = len(sections)
            section_outputs: List[str] = []

            # Use custom agent's system_prompt as DW persona if available
            dw_system_seq = (
                project_data.get("_custom_system_prompt")
                or AGENT_PERSONAS["document_writer"]["system"]
            ) + audience_directive(project_data.get("_audience"))
            artifact_purpose_seq = project_data.get("_custom_artifact_purpose", "")
            artifact_label_seq = artifact_purpose_seq if artifact_purpose_seq else analysis_type.upper()

            context_block = f"""# Document Context

**Project:** {project_name}
**Domain:** {domain}
**Artifact Type:** {artifact_label_seq}
**Total Sections:** {total_sections}

## File Inventory
{file_inventory}

## Business Analysis
{ba_out[:3000]}

## Technical Architecture
{ta_out[:3000]}

## Domain Specialist Findings
{ds_out[:10000]}

## Supporting Code Evidence
{code_summary[:8000]}{prior_draft_context}"""

            for sec_idx, section_name in enumerate(sections):
                self._emit(progress_callback, "document_writer", "section_thinking",
                           f"Writing: {section_name}…",
                           extra={"section": section_name,
                                  "section_step": sec_idx,
                                  "section_total": total_sections,
                                  "running_tokens": total_input_tokens + total_output_tokens,
                                  "running_cost": self.token_calculator.calculate_cost(
                                      total_input_tokens, total_output_tokens, model)})

                already_written = "\n\n".join(section_outputs[-2:]) if section_outputs else ""
                continuity = (
                    f"\n\n## Previously Written Sections (for continuity)\n{already_written[:2000]}"
                    if already_written else ""
                )

                sec_prompt = f"""{cot_prefix}{context_block}{continuity}

---
## Your Task
Write ONLY the **'{section_name}'** section of the **{artifact_label_seq}** document.

Requirements for this section:
- Start directly with the section content (do NOT write "## {section_name}" as a heading — it will be added automatically)
- Use rich markdown formatting: tables, numbered lists, bullet lists, bold terms, code blocks
- Be exhaustive and specific — reference actual file names, function names, class names, table names from the code
- **Minimum 700 words; aim for 900-1400 words for complex sections**
- Every claim must be supported by evidence from the code context above
- Write as a professional enterprise technical document ready for stakeholder review
- Do NOT truncate or summarise — write the FULL, COMPLETE section content"""

                def _token_cb(token: str, _sec=section_name):
                    if progress_callback:
                        progress_callback({
                            "type": "token",
                            "agent_key": "document_writer",
                            "section": _sec,
                            "token": token,
                        })

                sec_out = self._invoke_agent_streaming(
                    llm, dw_system_seq, sec_prompt,
                    token_callback=_token_cb,
                )
                section_outputs.append(f"## {section_name}\n\n{sec_out}")
                total_input_tokens  += self.token_calculator.count_tokens(sec_prompt, model)
                total_output_tokens += self.token_calculator.count_tokens(sec_out,    model)

                self._emit(progress_callback, "document_writer", "section_complete",
                           f"✓ {section_name} ({sec_idx + 1}/{total_sections})",
                           output_preview=sec_out[:200],
                           extra={"section": section_name,
                                  "section_step": sec_idx + 1,
                                  "section_total": total_sections,
                                  "running_tokens": total_input_tokens + total_output_tokens,
                                  "running_cost": self.token_calculator.calculate_cost(
                                      total_input_tokens, total_output_tokens, model)})

            dw_out = "\n\n".join(section_outputs)
            state["document"] = dw_out

            self._emit(progress_callback, "document_writer", "complete",
                       f"All {total_sections} sections written.", output_preview=dw_out[:300],
                       extra={"running_tokens": total_input_tokens + total_output_tokens,
                              "running_cost": self.token_calculator.calculate_cost(
                                  total_input_tokens, total_output_tokens, model),
                              "section_total": total_sections})

            # ── Agent 5: LLM Judge ────────────────────────────────────────
            self._emit(progress_callback, "llm_judge", "thinking",
                       "Evaluating document quality, completeness, and accuracy…")

            judge_user = f"""Artifact type: {analysis_type.upper()}
Project: {project_name}

Document to evaluate:
{dw_out[:4000]}

Score this document and return JSON only."""

            # Custom judge criteria override — injected via _custom_judge_criteria key in project_data
            _seq_custom_judge = project_data.get("_custom_judge_criteria")
            _seq_judge_system = (
                f"{AGENT_PERSONAS['llm_judge']['system']}\n\nAdditional scoring criteria for this artifact:\n{_seq_custom_judge}"
                if _seq_custom_judge
                else AGENT_PERSONAS["llm_judge"]["system"]
            )
            judge_raw = self._invoke_agent(llm, _seq_judge_system, judge_user)
            total_input_tokens  += self.token_calculator.count_tokens(judge_user, model)
            total_output_tokens += self.token_calculator.count_tokens(judge_raw,  model)

            judge_result = self._parse_judge_output(judge_raw)

            self._emit(progress_callback, "llm_judge", "complete",
                       f"Quality score: {judge_result.get('score', '?')}/100",
                       output_preview=json.dumps(judge_result),
                       extra={"judge": judge_result,
                              "running_tokens": total_input_tokens + total_output_tokens,
                              "running_cost": self.token_calculator.calculate_cost(
                                  total_input_tokens, total_output_tokens, model)})

            cost = self.token_calculator.calculate_cost(total_input_tokens, total_output_tokens, model)

            if progress_callback:
                progress_callback({
                    "type": "complete",
                    "message": "All agents finished.",
                    "token_count": total_input_tokens + total_output_tokens,
                    "cost": cost,
                })

            return {
                "content": {"raw_output": dw_out, "sections": self._parse_sections(dw_out)},
                "token_count": total_input_tokens + total_output_tokens,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "cost": cost,
                "model": model,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "complete",
                "judge_score": judge_result.get("score", 0),
                "judge_feedback": judge_result,
                "agent_states": {
                    "business_analyst":    state.get("ba", "")[:500],
                    "technical_architect": state.get("ta", "")[:500],
                    "domain_specialist":   state.get("ds", "")[:500],
                },
            }

        except Exception as e:
            logger.error(f"Error in agent pipeline: {e}", exc_info=True)
            err_str = str(e)
            if "429" in err_str or "insufficient_quota" in err_str or "quota" in err_str.lower():
                user_msg = "OpenAI API quota exceeded. Please add credits at platform.openai.com/account/billing to resume artifact generation."
            else:
                user_msg = err_str
            if progress_callback:
                progress_callback({"type": "error", "message": user_msg})
            return {
                "error": user_msg,
                "analysis_type": analysis_type,
                "model": model,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "failed",
                "token_count": total_input_tokens + total_output_tokens,
                "cost": self.token_calculator.calculate_cost(
                    total_input_tokens, total_output_tokens, model),
                "judge_score": 0,
                "judge_feedback": {},
            }

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _parse_judge_output(self, raw: str) -> Dict[str, Any]:
        """Extract JSON from judge output, handling markdown code fences."""
        try:
            # Strip markdown code fences
            cleaned = raw.strip()
            if "```" in cleaned:
                cleaned = cleaned.split("```")[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
            return json.loads(cleaned.strip())
        except Exception:
            # Return a fallback structure
            return {
                "score": 70,
                "completeness": 18,
                "accuracy": 18,
                "structure": 17,
                "relevance": 17,
                "strengths": ["Content generated successfully"],
                "gaps": ["Could not parse judge evaluation"],
                "recommendation": raw[:200],
            }

    def _parse_sections(self, document: str) -> Dict[str, str]:
        """Split markdown document into sections by H2 headings."""
        sections: Dict[str, str] = {}
        current_key = "introduction"
        current_lines: List[str] = []

        for line in document.splitlines():
            if line.startswith("## "):
                if current_lines:
                    sections[current_key] = "\n".join(current_lines).strip()
                current_key = line[3:].strip().lower().replace(" ", "_")
                current_lines = []
            else:
                current_lines.append(line)

        if current_lines:
            sections[current_key] = "\n".join(current_lines).strip()

        return sections

    # ── Backward-compat simulation (no API key) ───────────────────────────────

    def _simulate_analysis(self, analysis_type: str, project_data: Dict, model: str, options) -> Dict[str, Any]:
        project_name = project_data.get("project_name", "Legacy Application")
        return {
            "content": {"raw_output": f"# {analysis_type.upper()} — {project_name}\n\n*Simulated output (no API key configured)*"},
            "token_count": 0,
            "cost": 0.0,
            "model": model,
            "timestamp": datetime.utcnow().isoformat(),
            "status": "simulated",
            "judge_score": 0,
            "judge_feedback": {},
        }

    # ── Dynamic pipeline (meta-LLM designed agents) ──────────────────────────

    def run_dynamic_pipeline(
        self,
        analysis_type: str,
        project_data: dict,
        model: str,
        options: dict,
        progress_callback=None,
        sme_feedback: str = "",
    ) -> dict:
        """
        Fully dynamic multi-agent pipeline where each agent is defined by the
        meta-LLM at agent creation time. No fixed shapes — any number of agents
        with any responsibilities, chaining outputs sequentially.

        Pipeline: [Agent 1] → [Agent 2] → ... → [Document Writer (section-by-section)]
        """
        self._progress_callback = progress_callback
        chunks        = project_data.get("chunks", [])
        project_name  = project_data.get("project_name", "Knowledge Base")
        domain        = project_data.get("domain", "N/A")
        pipeline_steps = project_data.get("_pipeline_steps", [])
        writer_system  = project_data.get("_custom_system_prompt", AGENT_PERSONAS["document_writer"]["system"]) + audience_directive(project_data.get("_audience"))
        output_sections = project_data.get("_custom_sections") or ["Summary"]
        artifact_name  = project_data.get("_custom_artifact_purpose", analysis_type)

        # Build content context from knowledge fabric
        code_summary  = self._summarize_code(chunks, max_chars=24000)
        file_inv      = self._build_file_inventory(chunks)

        total_agents   = len(pipeline_steps)
        total_steps    = total_agents + len(output_sections)
        step_counter   = [0]

        llm = self._get_llm(model, 0.3)
        total_input_tokens = total_output_tokens = 0

        # ── Run each analysis agent in sequence ───────────────────────────────
        agent_outputs: List[Dict[str, str]] = []   # [{name, output}]

        for idx, step in enumerate(pipeline_steps):
            agent_name  = step.get("name", f"Agent {idx+1}")
            agent_icon  = step.get("icon", "🤖")
            agent_sys   = step.get("system_prompt", "You are a helpful expert.")
            agent_task  = step.get("task", "Analyse the following content.")
            step_counter[0] += 1

            # Emit agent start event (reuse existing SSE event shape)
            self._emit(progress_callback, f"agent_{idx+1}", "thinking",
                       f"{agent_icon} {agent_name} — analysing…",
                       extra={
                           "step": step_counter[0], "total_steps": total_steps,
                           "agent_key": f"agent_{idx+1}",
                           "agent_display_name": f"{agent_icon} {agent_name}",
                       })

            # Build context: knowledge fabric + all prior agent outputs
            prior_ctx = ""
            if agent_outputs:
                parts = [f"## {o['name']} Output\n{o['output']}" for o in agent_outputs]
                prior_ctx = "\n\n".join(parts)

            user_prompt = f"""{agent_task}

## Knowledge Base Content
**Project:** {project_name}  **Domain:** {domain}

### File Inventory
{file_inv}

### Content
{code_summary}
{"" if not prior_ctx else chr(10) + "## Prior Agent Outputs" + chr(10) + prior_ctx[:8000]}
{"" if not sme_feedback else chr(10) + "## Additional Context" + chr(10) + sme_feedback}

---
Produce your output now. Be specific — reference actual file names, function names, table names, people, dates, or decisions from the content above. Do not produce generic output."""

            agent_out = self._invoke_agent(llm, agent_sys, user_prompt)
            agent_outputs.append({"name": f"{agent_icon} {agent_name}", "output": agent_out})
            total_input_tokens  += self.token_calculator.count_tokens(user_prompt, model)
            total_output_tokens += self.token_calculator.count_tokens(agent_out, model)

            self._emit(progress_callback, f"agent_{idx+1}", "complete",
                       f"✓ {agent_name} complete",
                       output_preview=agent_out[:300],
                       extra={
                           "step": step_counter[0], "total_steps": total_steps,
                           "running_tokens": total_input_tokens + total_output_tokens,
                           "running_cost": self.token_calculator.calculate_cost(
                               total_input_tokens, total_output_tokens, model),
                       })

        # ── Document Writer: synthesise all agent outputs section by section ──
        accumulated_context = "\n\n".join([
            f"## {o['name']}\n{o['output']}" for o in agent_outputs
        ])

        context_block = f"""# Document Context
**Project:** {project_name}  **Domain:** {domain}  **Deliverable:** {artifact_name}

## Agent Analysis Outputs
{accumulated_context[:20000]}

## File Inventory
{file_inv}

## Supporting Evidence
{code_summary[:6000]}"""

        section_outputs: List[str] = []
        total_sections = len(output_sections)

        for sec_idx, section_name in enumerate(output_sections):
            step_counter[0] += 1
            self._emit(progress_callback, "document_writer", "section_thinking",
                       f"Writing: {section_name}…",
                       extra={"section": section_name, "section_step": sec_idx,
                              "section_total": total_sections,
                              "step": step_counter[0], "total_steps": total_steps})

            already = "\n\n".join(section_outputs[-2:]) if section_outputs else ""
            continuity = f"\n\n## Prior Sections (for continuity)\n{already[:2000]}" if already else ""

            sec_prompt = f"""{context_block}{continuity}

---
## Your Task
Write ONLY the **'{section_name}'** section of the **{artifact_name}** document.
- Start directly with content — no heading (it is added automatically)
- Rich markdown: tables, bullet lists, numbered lists, bold key terms
- Be specific: reference actual names, facts, decisions, and evidence from the agent outputs above
- Minimum 500 words for analytical sections; use tables for structured data
- Professional, stakeholder-ready quality
- Do NOT truncate or summarise — write the FULL section"""

            def _tok_cb(token: str, _sec=section_name):
                if progress_callback:
                    progress_callback({"type": "token", "agent_key": "document_writer",
                                       "section": _sec, "token": token})

            sec_out = self._invoke_agent_streaming(llm, writer_system, sec_prompt, token_callback=_tok_cb)
            section_outputs.append(f"## {section_name}\n\n{sec_out}")
            total_input_tokens  += self.token_calculator.count_tokens(sec_prompt, model)
            total_output_tokens += self.token_calculator.count_tokens(sec_out, model)

            self._emit(progress_callback, "document_writer", "section_complete",
                       f"✓ {section_name} ({sec_idx+1}/{total_sections})",
                       output_preview=sec_out[:200],
                       extra={"section": section_name, "section_step": sec_idx+1,
                              "section_total": total_sections,
                              "running_tokens": total_input_tokens + total_output_tokens,
                              "running_cost": self.token_calculator.calculate_cost(
                                  total_input_tokens, total_output_tokens, model)})

        dw_out = "\n\n".join(section_outputs)
        self._emit(progress_callback, "document_writer", "complete",
                   f"All {total_sections} sections written.",
                   output_preview=dw_out[:300],
                   extra={"step": total_steps, "total_steps": total_steps,
                          "section_total": total_sections})

        cost = self.token_calculator.calculate_cost(total_input_tokens, total_output_tokens, model)
        return {
            "content": {"sections": {s: o.split("\n\n", 1)[1] if "\n\n" in o else o
                                     for s, o in zip(output_sections, section_outputs)}},
            "raw_output": dw_out,
            "token_count": total_input_tokens + total_output_tokens,
            "cost": cost,
            "judge_score": None,
            "judge_feedback": {},
            "model": model,
            "pipeline_shape": "dynamic",
        }

    # ── Direct pipeline (single-pass) ────────────────────────────────────────

    def run_direct_agent(
        self,
        analysis_type: str,
        project_data: dict,
        model: str,
        options: dict,
        progress_callback=None,
        sme_feedback: str = "",
    ) -> dict:
        """
        Single-pass agent — no multi-agent pipeline.
        Best for: summarisation, extraction, transformation, Q&A.
        Feeds ALL content directly to one focused LLM call per output section.
        """
        self._progress_callback = progress_callback
        chunks        = project_data.get("chunks", [])
        project_name  = project_data.get("project_name", "Document")
        system_prompt = project_data.get("_custom_system_prompt", "You are a helpful expert analyst.") + audience_directive(project_data.get("_audience"))
        task_prompt   = project_data.get("_custom_specialist_prompt", "Analyse and summarise the following content.")
        sections      = project_data.get("_custom_sections") or ["Summary"]
        artifact_name = project_data.get("_custom_artifact_purpose", analysis_type)

        # Build full content block — no truncation games, feed everything
        content_parts = []
        for c in chunks:
            fname = c.get("file_name") or c.get("file_path", "Document")
            content = c.get("content", "")
            content_parts.append(f"### {fname}\n{content}")
        full_content = "\n\n---\n\n".join(content_parts)
        if sme_feedback:
            full_content += f"\n\n## Additional Context / Feedback\n{sme_feedback}"

        llm = self._get_llm(model, 0.3)
        total_input_tokens = total_output_tokens = 0
        section_outputs: List[str] = []
        total_sections = len(sections)

        self._emit(progress_callback, "document_writer", "thinking",
                   f"Processing {len(chunks)} document(s) for {artifact_name}…",
                   extra={"step": 1, "total_steps": total_sections})

        for sec_idx, section_name in enumerate(sections):
            self._emit(progress_callback, "document_writer", "section_thinking",
                       f"Writing: {section_name}…",
                       extra={"section": section_name, "section_step": sec_idx,
                              "section_total": total_sections})

            already = "\n\n".join(section_outputs[-1:]) if section_outputs else ""
            continuity = f"\n\n## Prior sections (for continuity):\n{already[:1500]}" if already else ""

            sec_prompt = f"""{task_prompt}

## Content:
{full_content[:30000]}
{continuity}

---
Write ONLY the **'{section_name}'** section.
- Start directly with content (no heading)
- Be specific and exhaustive — reference actual names, dates, people, decisions from the content
- Use tables and bullet lists for structured data
- Professional, ready-to-use output
- Do NOT truncate"""

            def _tok_cb(token: str, _sec=section_name):
                if progress_callback:
                    progress_callback({"type": "token", "agent_key": "document_writer",
                                       "section": _sec, "token": token})

            sec_out = self._invoke_agent_streaming(llm, system_prompt, sec_prompt, token_callback=_tok_cb)
            section_outputs.append(f"## {section_name}\n\n{sec_out}")
            total_input_tokens  += self.token_calculator.count_tokens(sec_prompt, model)
            total_output_tokens += self.token_calculator.count_tokens(sec_out, model)

            self._emit(progress_callback, "document_writer", "section_complete",
                       f"✓ {section_name} ({sec_idx+1}/{total_sections})",
                       output_preview=sec_out[:200],
                       extra={"section": section_name, "section_step": sec_idx+1,
                              "section_total": total_sections})

        dw_out = "\n\n".join(section_outputs)
        self._emit(progress_callback, "document_writer", "complete",
                   f"All {total_sections} sections written.", output_preview=dw_out[:300],
                   extra={"step": total_sections, "total_steps": total_sections,
                          "section_total": total_sections})

        cost = self.token_calculator.calculate_cost(total_input_tokens, total_output_tokens, model)
        return {
            "content": {"sections": {s: o.split("\n\n", 1)[1] if "\n\n" in o else o
                                     for s, o in zip(sections, section_outputs)}},
            "raw_output": dw_out,
            "token_count": total_input_tokens + total_output_tokens,
            "cost": cost,
            "judge_score": None,
            "judge_feedback": {},
            "model": model,
            "pipeline_shape": "direct",
        }

    # ── Focused pipeline (DS → DW, skip BA/TA) ───────────────────────────────

    def run_focused_agent(
        self,
        analysis_type: str,
        project_data: dict,
        model: str,
        options: dict,
        progress_callback=None,
        sme_feedback: str = "",
    ) -> dict:
        """
        2-agent pipeline: Domain Specialist → Document Writer.
        Skips BA and TA. Best for targeted technical docs that don't need
        business/architecture context (API catalog, data dictionary, runbooks).
        """
        self._progress_callback = progress_callback
        chunks        = project_data.get("chunks", [])
        project_name  = project_data.get("project_name", "Application")
        domain        = project_data.get("domain", "N/A")
        system_prompt = project_data.get("_custom_system_prompt") or AGENT_PERSONAS["domain_specialist"]["system"]
        specialist_hint = project_data.get("_custom_specialist_prompt") or "Analyse the codebase thoroughly."
        sections      = project_data.get("_custom_sections") or ARTIFACT_SECTIONS.get(analysis_type, ["Analysis"])
        artifact_name = project_data.get("_custom_artifact_purpose", analysis_type.upper())
        dw_system     = (project_data.get("_custom_system_prompt") or AGENT_PERSONAS["document_writer"]["system"]) + audience_directive(project_data.get("_audience"))

        code_summary  = self._summarize_code(chunks, max_chars=20000)
        file_inv      = self._build_file_inventory(chunks)
        total_input_tokens = total_output_tokens = 0

        llm = self._get_llm(model, 0.3)

        # ── Domain Specialist ─────────────────────────────────────────────────
        self._emit(progress_callback, "domain_specialist", "thinking",
                   f"Analysing {artifact_name}…",
                   extra={"step": 1, "total_steps": 2 + len(sections)})

        ds_user = f"""# Domain Analysis Task
**Application:** {project_name}  **Domain:** {domain}  **Deliverable:** {artifact_name}

## Specialist Instructions
{specialist_hint}

## File Inventory
{file_inv}

## Code Context
{code_summary}

---
Produce exhaustive, evidence-based findings. Reference specific files, functions, tables, and patterns.
{"SME Feedback: " + sme_feedback if sme_feedback else ""}"""

        ds_out = self._invoke_agent(llm, system_prompt, ds_user)
        total_input_tokens  += self.token_calculator.count_tokens(ds_user, model)
        total_output_tokens += self.token_calculator.count_tokens(ds_out, model)

        self._emit(progress_callback, "domain_specialist", "complete",
                   "Domain analysis complete.", output_preview=ds_out[:300],
                   extra={"step": 1, "total_steps": 2 + len(sections)})

        # ── Document Writer (section-by-section) ──────────────────────────────
        total_sections = len(sections)
        section_outputs: List[str] = []

        context_block = f"""# Document Context
**Project:** {project_name}  **Domain:** {domain}  **Artifact:** {artifact_name}

## File Inventory
{file_inv}

## Domain Analysis
{ds_out[:14000]}

## Supporting Code Evidence
{code_summary[:6000]}"""

        for sec_idx, section_name in enumerate(sections):
            self._emit(progress_callback, "document_writer", "section_thinking",
                       f"Writing: {section_name}…",
                       extra={"section": section_name, "section_step": sec_idx,
                              "section_total": total_sections})

            already = "\n\n".join(section_outputs[-2:]) if section_outputs else ""
            continuity = f"\n\n## Prior Sections\n{already[:2000]}" if already else ""

            sec_prompt = f"""{context_block}{continuity}

---
## Your Task
Write ONLY the **'{section_name}'** section of the **{artifact_name}** document.
- Start directly with content (no heading)
- Rich markdown: tables, numbered lists, bold terms, code blocks
- Specific: reference actual file names, function names, table names
- Minimum 500 words; aim for 700-1200 words for complex sections
- Every claim backed by evidence from the analysis above
- Professional enterprise document quality"""

            def _tok_cb(token: str, _sec=section_name):
                if progress_callback:
                    progress_callback({"type": "token", "agent_key": "document_writer",
                                       "section": _sec, "token": token})

            sec_out = self._invoke_agent_streaming(llm, dw_system, sec_prompt, token_callback=_tok_cb)
            section_outputs.append(f"## {section_name}\n\n{sec_out}")
            total_input_tokens  += self.token_calculator.count_tokens(sec_prompt, model)
            total_output_tokens += self.token_calculator.count_tokens(sec_out, model)

            self._emit(progress_callback, "document_writer", "section_complete",
                       f"✓ {section_name} ({sec_idx+1}/{total_sections})",
                       output_preview=sec_out[:200],
                       extra={"section": section_name, "section_step": sec_idx+1,
                              "section_total": total_sections})

        dw_out = "\n\n".join(section_outputs)
        self._emit(progress_callback, "document_writer", "complete",
                   f"All {total_sections} sections written.", output_preview=dw_out[:300],
                   extra={"step": 2 + total_sections, "total_steps": 2 + total_sections,
                          "section_total": total_sections})

        cost = self.token_calculator.calculate_cost(total_input_tokens, total_output_tokens, model)
        return {
            "content": {"sections": {s: o.split("\n\n", 1)[1] if "\n\n" in o else o
                                     for s, o in zip(sections, section_outputs)}},
            "raw_output": dw_out,
            "token_count": total_input_tokens + total_output_tokens,
            "cost": cost,
            "judge_score": None,
            "judge_feedback": {},
            "model": model,
            "pipeline_shape": "focused",
        }

    # ── Agent personas info (for frontend) ───────────────────────────────────

    @staticmethod
    def get_agent_personas() -> List[Dict[str, Any]]:
        return [
            {
                "key": k,
                "name": v["name"],
                "role": v["role"],
                "icon": v["icon"],
                "color": v["color"],
                "goal": v["goal"],
            }
            for k, v in AGENT_PERSONAS.items()
        ]


# ── Backward-compat alias ─────────────────────────────────────────────────────
# All existing imports using `LangChainAgentService` keep working.
LangChainAgentService = LangGraphAgentService
