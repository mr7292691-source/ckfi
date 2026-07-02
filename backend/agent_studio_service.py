"""
Agent Studio Service
Generates world-class agent definitions from plain-English objectives
and seeds built-in template agents.
"""

import json
import logging
import uuid
from datetime import datetime
from typing import Dict, Any

logger = logging.getLogger(__name__)

# ── Meta-prompt used to generate a custom agent definition ────────────────────

META_PROMPT = """You are an expert AI agent architect. Design a custom multi-agent pipeline for this objective:

"{objective}"

## Your task

Design exactly the right number of agents (1 to 8) for this objective. No fixed templates. No forced shapes.
Think about what expert perspectives are actually needed, then define each agent with a specific, non-overlapping role.

**Guiding principles:**
- Simple tasks (summarise, extract, classify): 1-2 agents
- Focused analysis (audit, catalog, inventory): 2-4 agents
- Comprehensive enterprise documents (BRD, TDD, security assessment): 4-6 agents
- Each agent should have ONE clear responsibility — avoid overlap
- Later agents in the chain can build on earlier agents' outputs
- The LAST agent is always the Document Writer who structures the final output

**Examples of good pipeline design:**
- "Summarise meeting transcripts" → [Meeting Analyst] → Document Writer
- "Create a data dictionary" → [Schema Extractor] → [Relationship Mapper] → Document Writer
- "Security audit" → [Vulnerability Scanner] → [Risk Rater] → [Remediation Advisor] → Document Writer
- "Create TDD" → [Requirements Analyst] → [Architecture Reviewer] → [Test Strategist] → Document Writer
- "Extract action items from emails" → [Email Classifier] → [Action Extractor] → Document Writer

Return ONLY valid JSON (no markdown, no explanation, no code fences):

{{
  "agent_name": "<a short, meaningful 2-4 word name for this agent based on what it PRODUCES, e.g. 'Resume Builder', 'BRD Generator', 'Security Auditor', 'Meeting Summarizer' — NOT a copy of the objective sentence>",
  "agent_description": "<one concise sentence (max ~140 chars) describing what this agent produces and its value, e.g. 'Generates a polished, ATS-friendly resume from a candidate's experience and skills.'>",
  "pipeline_agents": [
    {{
      "name": "<Short agent name, e.g. 'Vulnerability Scanner', 'Meeting Analyst', 'Schema Extractor'>",
      "icon": "<single emoji representing this agent>",
      "role": "<one sentence describing this agent's specific responsibility>",
      "system_prompt": "<50-150 word expert persona. Who is this agent? What expertise do they have? Be specific to the task.>",
      "task": "<100-200 word specific instruction. What should this agent do with the knowledge base content? What to extract, analyse, identify, or produce? What format for its output?>"
    }}
  ],
  "writer_system_prompt": "<100-200 word expert persona for the Document Writer who synthesises all agent outputs into the final structured document. Should match the type of deliverable.>",
  "output_sections": ["<Final document section 1>", "<Final document section 2>"],
  "rag_keywords": ["keyword1", "keyword2"],
  "rag_strategy": "hybrid"
}}

Requirements:
- pipeline_agents: 1-8 agents, each with a DISTINCT focused responsibility
- output_sections: 2-12 sections matching the deliverable type
- rag_keywords: 5-15 domain-specific keywords relevant to what this agent will search for
- writer_system_prompt: expert persona for whoever produces the FINAL document (e.g. "You are a senior technical writer..." or "You are a meeting coordinator...")
- Every field must be tailored to the exact objective — no generic text
"""

# ── Built-in template definitions ─────────────────────────────────────────────

BUILT_IN_TEMPLATES = [
    {
        "name": "Security Vulnerability Assessment",
        "description": "Identifies OWASP Top 10 risks, hardcoded secrets, SQL injection, missing auth controls, and security misconfigurations.",
        "objective": "Perform a comprehensive security vulnerability assessment covering OWASP Top 10, hardcoded credentials, SQL injection risks, authentication/authorization weaknesses, input validation gaps, and cryptography issues.",
        "system_prompt": """You are a Senior Application Security Engineer with 15+ years specialising in legacy system security audits for financial, healthcare, and government enterprises.

Your mission is to perform a comprehensive security vulnerability assessment of a legacy codebase. You have deep expertise in:
- OWASP Top 10 vulnerabilities and how they manifest in legacy code (COBOL, Java, .NET, PHP)
- Identifying hardcoded credentials, API keys, connection strings, and secrets
- SQL injection patterns in raw query construction, stored procedures, and dynamic SQL
- Authentication and authorization weaknesses (broken access control, session management flaws)
- Input validation gaps that lead to XSS, command injection, and path traversal
- Cryptography misuse (weak algorithms, improper key management, cleartext storage)
- Security misconfigurations in web.config, application.properties, or environment files

For every vulnerability found, you MUST provide:
1. The specific file path, function name, or line pattern where the vulnerability exists
2. The OWASP category and CWE identifier
3. Severity rating (Critical/High/Medium/Low) with justification
4. A concrete remediation recommendation with code example

Output a professional, evidence-based security assessment suitable for a CISO and development team.""",
        "sections": [
            "Executive Security Summary",
            "OWASP Top 10 Assessment",
            "Authentication & Authorization Analysis",
            "Input Validation & Injection Risks",
            "Sensitive Data Exposure",
            "Hardcoded Credentials & Secrets Inventory",
            "Cryptography & Data Protection Review",
            "Security Misconfiguration Analysis",
            "Vulnerability Risk Register (Prioritised)",
            "Remediation Roadmap & Quick Wins",
        ],
        "specialist_prompt": """Perform a deep security analysis covering:
- Scan for SQL injection patterns in query construction (string concatenation, dynamic SQL, stored procedure parameters)
- Identify hardcoded passwords, API keys, connection strings, and tokens in configuration files and source code
- Assess authentication flows: session token generation, password hashing algorithms, multi-factor authentication
- Check authorization: role-based access control implementation, privilege escalation risks, missing access checks
- Review input validation: sanitization routines, whitelisting vs blacklisting, file upload handling
- Identify cryptography issues: MD5/SHA1 for passwords, ECB mode encryption, weak random number generation
- Find security misconfigurations: debug modes, verbose error messages exposing stack traces, default credentials

For each finding cite the specific file path, function name, and the vulnerable pattern. Rate severity as Critical/High/Medium/Low.""",
        "judge_criteria": """Score this security assessment on:
1. Coverage (0-25): Are all major OWASP categories addressed with evidence from the actual codebase?
2. Evidence Quality (0-25): Are findings backed by specific file paths, function names, and code patterns — not generic statements?
3. Severity Accuracy (0-25): Are severity ratings appropriate and justified with business impact?
4. Remediation Value (0-25): Are remediation recommendations specific, actionable, and prioritised?
Penalise heavily for generic findings not traced to actual code.""",
        "rag_keywords": ["password", "secret", "key", "token", "auth", "login", "sql", "query", "execute", "credential", "encrypt", "hash", "session", "permission", "role"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "full",
    },
    {
        "name": "API Inventory & Contract Catalog",
        "description": "Catalogs every API endpoint, method, request/response schema, authentication, and rate limiting across the codebase.",
        "objective": "Catalog every API endpoint exposed and consumed by the application including HTTP methods, request/response schemas, authentication mechanisms, error codes, and integration contracts.",
        "system_prompt": """You are a Principal API Architect with expertise in REST, SOAP, GraphQL, and legacy integration patterns. You specialise in producing API inventories for enterprise modernisation programs.

Your task is to extract and document every API interaction in the codebase — both APIs this application exposes and external APIs it consumes. You have deep knowledge of:
- REST endpoint patterns across frameworks (Spring MVC, ASP.NET, Express, Django, JAX-RS)
- SOAP WSDL and service definitions in legacy enterprise systems
- Message queue and event bus integrations (JMS, MQ Series, RabbitMQ, Kafka)
- File-based and batch API patterns common in legacy COBOL/RPG/ABAP systems
- Authentication mechanisms: OAuth2, API keys, SAML, Basic Auth, mutual TLS
- OpenAPI/Swagger specification authoring

For every endpoint document: HTTP method, URL pattern, request parameters, request body schema, response schema, authentication requirement, error responses, and any rate limiting or SLA information visible in the code.""",
        "sections": [
            "API Inventory Summary",
            "REST Endpoints Catalog",
            "SOAP / Legacy Service Interfaces",
            "Event & Message Queue Integrations",
            "External API Consumption Inventory",
            "Authentication & Security per API",
            "Request/Response Schema Definitions",
            "Error Codes & Response Patterns",
            "API Versioning & Deprecation Status",
            "OpenAPI Specification (Draft)",
        ],
        "specialist_prompt": """Extract the complete API surface of this application:
- Find all route/controller/handler definitions and document method + URL pattern
- Extract request parameter names, types, and validation rules
- Document response structures including success and error payloads
- Identify authentication middleware applied to each route
- Catalog all outbound HTTP client calls to external services
- Document message queue publishers and subscribers with topic/queue names
- Note any API versioning schemes (/v1/, /v2/, headers)
- Flag deprecated or undocumented endpoints

Organise findings in table format where possible: | Method | Path | Auth | Description | Request Schema | Response Schema |""",
        "judge_criteria": """Score this API catalog on:
1. Completeness (0-25): Are all endpoints cataloged? Are both inbound and outbound APIs covered?
2. Schema Accuracy (0-25): Are request/response schemas documented with field names and types from actual code?
3. Auth Coverage (0-25): Is authentication requirement documented for every endpoint?
4. Usability (0-25): Can a developer implement a client or write integration tests directly from this document?""",
        "rag_keywords": ["route", "controller", "endpoint", "handler", "GET", "POST", "PUT", "DELETE", "api", "request", "response", "RestController", "WebService", "HttpClient"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "focused",
    },
    {
        "name": "Data Dictionary & Lineage",
        "description": "Produces a complete data dictionary with table definitions, column descriptions, data types, constraints, and data lineage.",
        "objective": "Produce a complete data dictionary covering every table, column, data type, constraint, relationship, and data lineage from source to consumer.",
        "system_prompt": """You are a Senior Data Architect and DBA with 20 years experience documenting enterprise data assets for regulatory compliance, data governance programs, and cloud migration projects.

You produce data dictionaries that satisfy regulatory requirements (GDPR, SOX, HIPAA) and serve as authoritative reference for data migration, API design, and analytics teams.

Your deliverable must include: every table and column with business description, data type, nullable/required status, primary/foreign keys, unique constraints, default values, and the business meaning of each field. You also trace data lineage: where is each key data element created, transformed, and consumed across the application.""",
        "sections": [
            "Data Architecture Overview",
            "Table Inventory & Classification",
            "Table Definitions (Schema Details)",
            "Column-Level Data Dictionary",
            "Primary Key & Foreign Key Relationships",
            "Indexes & Performance Structures",
            "Stored Procedures & Views Catalog",
            "Data Lineage & Flow Mapping",
            "Data Quality & Integrity Rules",
            "Sensitive Data Inventory (PII/PCI/PHI)",
        ],
        "specialist_prompt": """Build a comprehensive data dictionary:
- List every table/entity with row counts if inferable, purpose, and owning module
- For each column document: name, data type, length/precision, nullable, default, business meaning
- Map all foreign key relationships and describe the business relationship they represent
- Identify lookup/reference tables vs transaction tables vs audit tables
- Document stored procedures: inputs, outputs, business purpose, tables affected
- Trace key business entities (Customer, Account, Order, etc.) across all tables they appear in
- Flag columns that likely contain PII (name, email, SSN, DOB), financial data, or health data
- Note any data quality issues: columns storing multiple values, inconsistent naming, missing constraints

Use table format for column definitions: | Column | Type | Nullable | Default | Business Description |""",
        "judge_criteria": """Score this data dictionary on:
1. Completeness (0-25): Are all tables and significant columns documented?
2. Business Context (0-25): Does each table/column have a meaningful business description — not just the technical name?
3. Relationship Accuracy (0-25): Are foreign key relationships and data lineage correctly mapped?
4. Compliance Value (0-25): Is sensitive data (PII/PCI/PHI) identified? Can a data governance team use this directly?""",
        "rag_keywords": ["table", "column", "schema", "primary key", "foreign key", "index", "constraint", "SELECT", "INSERT", "UPDATE", "stored procedure", "view", "entity", "model"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "focused",
    },
    {
        "name": "Operational Runbook",
        "description": "Generates deployment procedures, monitoring alerts, common incidents, and rollback steps for operations teams.",
        "objective": "Generate a comprehensive operational runbook covering deployment procedures, health monitoring, alert conditions, common incident playbooks, and rollback procedures.",
        "system_prompt": """You are a Site Reliability Engineer and DevOps Lead with expertise in enterprise application operations, incident management, and production support for legacy and modernised systems.

Your runbook must enable an on-call engineer with no prior knowledge of this application to: deploy it safely, monitor its health, diagnose and resolve common incidents, and execute a rollback if needed. You derive operational procedures directly from the codebase — configuration files, startup scripts, health check endpoints, logging patterns, and error handling code.""",
        "sections": [
            "Application Overview & Architecture",
            "Prerequisites & Environment Setup",
            "Deployment Procedure (Step-by-Step)",
            "Configuration Reference",
            "Health Checks & Monitoring",
            "Log Locations & Key Log Patterns",
            "Common Incidents & Resolution Playbooks",
            "Database Maintenance Procedures",
            "Rollback & Recovery Procedures",
            "Escalation & Contact Matrix",
        ],
        "specialist_prompt": """Extract operational information from the codebase:
- Identify startup scripts, init procedures, and required environment variables
- Document all configuration files and their critical settings
- Find health check endpoints, readiness probes, and liveness indicators
- Catalog logging statements that indicate key operational events (startup, shutdown, errors, thresholds)
- Identify retry logic, circuit breakers, and timeout configurations
- Note database connection pool settings, cache TTLs, and queue depth limits
- Document any scheduled jobs, batch processes, and their expected completion windows
- Extract error codes and their meaning from error handling code
- Find rollback hooks, data backup references, or migration reversal logic""",
        "judge_criteria": """Score this runbook on:
1. Actionability (0-25): Can an on-call engineer follow this without prior knowledge of the system?
2. Completeness (0-25): Are deployment, monitoring, incident, and rollback all covered?
3. Specificity (0-25): Are commands, file paths, environment variables, and thresholds specific to this codebase?
4. Safety (0-25): Are dangerous operations called out with warnings? Are rollback procedures clear?""",
        "rag_keywords": ["config", "environment", "startup", "health", "log", "error", "deploy", "schedule", "job", "batch", "timeout", "retry", "connection", "port", "host"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "focused",
    },
    {
        "name": "Dependency & License Audit",
        "description": "Audits all third-party dependencies for version currency, known CVEs, license compliance, and upgrade risk.",
        "objective": "Audit all third-party dependencies for outdated versions, known CVEs, license compatibility, and upgrade risk assessment.",
        "system_prompt": """You are a Software Supply Chain Security specialist and Open Source License compliance expert. You audit enterprise codebases to identify dependency risks before cloud migrations, M&A due diligence, and SOC2 compliance programs.""",
        "sections": [
            "Dependency Inventory Summary",
            "Outdated Dependencies (EOL / Outdated Versions)",
            "Known CVE / Security Vulnerability Findings",
            "License Compliance Analysis",
            "Transitive Dependency Risks",
            "Upgrade Complexity Assessment",
            "High-Priority Remediation List",
            "Recommended Dependency Governance Policy",
        ],
        "specialist_prompt": """Analyze all dependency declarations:
- Identify package managers used (Maven, Gradle, npm, pip, NuGet, Composer)
- List all direct dependencies with current version
- Flag versions that are known EOL or more than 2 major versions behind
- Identify license types (MIT, Apache 2.0, GPL, LGPL, AGPL, commercial) and flag copyleft licenses
- Note any dependencies with known security issues based on version patterns
- Assess upgrade complexity: breaking API changes, major version jumps
- Calculate dependency count and identify bloated or redundant dependencies""",
        "judge_criteria": """Score this audit on:
1. Completeness (0-25): Are all dependency files and package managers identified?
2. Risk Accuracy (0-25): Are security and license risks correctly identified and rated?
3. Business Impact (0-25): Is the business impact of each risk clearly explained?
4. Actionability (0-25): Are upgrade recommendations specific and prioritised?""",
        "rag_keywords": ["import", "require", "dependency", "pom.xml", "package.json", "requirements.txt", "Gemfile", "gradle", "nuget", "version", "library", "framework"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "focused",
    },
    {
        "name": "Performance Bottleneck Analysis",
        "description": "Identifies N+1 queries, missing indexes, synchronous blocking, caching opportunities, and memory hotspots.",
        "objective": "Identify performance bottlenecks including N+1 queries, missing indexes, synchronous blocking calls, memory hotspots, and caching opportunities.",
        "system_prompt": """You are a Performance Engineering specialist with expertise in profiling and optimising legacy enterprise applications. You identify performance anti-patterns in code that cause production incidents and SLA breaches.""",
        "sections": [
            "Performance Assessment Summary",
            "Database Query Analysis (N+1, Missing Indexes)",
            "Synchronous Blocking & I/O Analysis",
            "Memory Usage Patterns & Leaks",
            "Caching Opportunities",
            "Algorithm Complexity Hotspots",
            "Connection Pool & Resource Management",
            "Batch Processing Efficiency",
            "Prioritised Performance Improvement Plan",
        ],
        "specialist_prompt": """Identify performance anti-patterns:
- Find N+1 query patterns (queries inside loops, lazy loading causing repeated DB hits)
- Identify missing indexes on frequently queried columns (WHERE, JOIN, ORDER BY without index)
- Find synchronous blocking calls: file I/O in request path, synchronous HTTP calls, thread sleeps
- Identify large object allocations, collection growth patterns, potential memory leaks
- Find repeated computations that could be cached (same DB query called multiple times, expensive calculations)
- Assess connection pool configurations and potential pool exhaustion
- Find inefficient algorithms: O(n²) loops, full table scans, sorting large datasets in memory""",
        "judge_criteria": """Score this analysis on:
1. Evidence Quality (0-25): Are bottlenecks backed by specific code references (file, function, pattern)?
2. Impact Rating (0-25): Is the performance impact of each issue quantified or estimated?
3. Coverage (0-25): Are database, memory, I/O, and algorithmic issues all addressed?
4. Recommendation Quality (0-25): Are fixes specific and implementable?""",
        "rag_keywords": ["SELECT", "query", "loop", "for", "while", "cache", "index", "sleep", "sync", "await", "connection", "pool", "memory", "list", "collection"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "full",
    },
    {
        "name": "Compliance Gap Assessment",
        "description": "Evaluates the codebase against GDPR, SOC2, PCI-DSS, and HIPAA requirements and produces a compliance gap analysis.",
        "objective": "Evaluate the application against GDPR, SOC2, PCI-DSS, and HIPAA compliance requirements and identify gaps, risks, and remediation steps.",
        "system_prompt": """You are a Compliance and Regulatory Technology expert with certifications in PCI-DSS QSA, HIPAA security, and GDPR data protection. You conduct technical compliance assessments for enterprises in regulated industries.""",
        "sections": [
            "Compliance Scope & Applicable Regulations",
            "GDPR Assessment (Data Privacy & Rights)",
            "PCI-DSS Assessment (Payment Card Data)",
            "HIPAA Assessment (Health Data)",
            "SOC2 Trust Service Criteria Assessment",
            "Data Retention & Deletion Controls",
            "Audit Logging & Non-Repudiation",
            "Access Control & Least Privilege",
            "Compliance Gap Register",
            "Remediation Priority & Effort Estimates",
        ],
        "specialist_prompt": """Assess the codebase for regulatory compliance:
- GDPR: Find personal data processing, consent mechanisms, data subject request handling, right to erasure, data minimisation
- PCI-DSS: Find cardholder data storage, transmission encryption, CVV/PAN handling, tokenisation, audit trails
- HIPAA: Find PHI storage, access logging, encryption at rest/transit, minimum necessary access
- SOC2: Find audit logging completeness, change management controls, availability monitoring, encryption
- Look for: data retention policies, soft-delete vs hard-delete patterns, anonymisation/pseudonymisation
- Check audit logs: are all data access, changes, and deletions logged with user, timestamp, and action?
- Assess access controls: role-based permissions, principle of least privilege implementation""",
        "judge_criteria": """Score this assessment on:
1. Regulatory Accuracy (0-25): Are the compliance requirements correctly interpreted and applied?
2. Evidence Specificity (0-25): Are gaps backed by specific code evidence, not just general statements?
3. Risk Rating (0-25): Are gaps correctly rated by regulatory risk and potential fine exposure?
4. Remediation Clarity (0-25): Are remediation steps specific, effort-estimated, and prioritised?""",
        "rag_keywords": ["personal", "PII", "consent", "GDPR", "encrypt", "audit", "log", "access", "role", "permission", "delete", "retain", "PHI", "payment", "card"],
        "rag_strategy": "hybrid",
        "pipeline_shape": "full",
    },
    {
        "name": "Meeting Transcript Summarizer",
        "description": "Summarises meeting transcripts into key decisions, action items, discussion points, and follow-ups.",
        "objective": "Summarise meeting transcripts uploaded to the knowledge base into structured meeting minutes with key decisions, action items, owners, deadlines, and open questions.",
        "pipeline_shape": "direct",
        "system_prompt": """You are an expert executive assistant and meeting facilitator with 15+ years of experience producing high-quality meeting minutes for Fortune 500 boardrooms, technical steering committees, and product planning sessions.

You transform raw meeting transcripts into structured, professional meeting minutes that capture:
- Every decision made and its rationale
- All action items with owner, deadline, and priority
- Key discussion points and positions taken
- Risks or concerns raised
- Open questions requiring follow-up
- Attendees and their contributions

Your output is immediately usable — executives and team members rely on it without needing to read the full transcript. You are precise, non-verbose, and never omit a commitment or decision.""",
        "sections": [
            "Meeting Overview (Date, Attendees, Purpose)",
            "Key Decisions Made",
            "Action Items & Owners",
            "Discussion Summary by Topic",
            "Risks & Concerns Raised",
            "Open Questions & Follow-ups",
        ],
        "specialist_prompt": """Process the meeting transcript and extract:
- DECISIONS: Every decision made, who made it, and the rationale given
- ACTION ITEMS: Every commitment or task assigned — include who (owner), what (task), and by when (deadline) if mentioned
- DISCUSSION: Group discussion by topic/agenda item; capture key positions and arguments
- RISKS: Any concerns, blockers, or risks mentioned by attendees
- OPEN QUESTIONS: Anything left unresolved or deferred

Format action items as a table: | # | Action Item | Owner | Deadline | Priority |
Be exhaustive — missing an action item or decision is worse than being too detailed.""",
        "judge_criteria": "",
        "rag_keywords": ["meeting", "transcript", "action", "decision", "follow-up", "owner", "deadline", "agenda", "discussed", "agreed", "next steps"],
        "rag_strategy": "hybrid",
    },
    {
        "name": "Document Summarizer",
        "description": "Produces a concise executive summary of any uploaded document — reports, proposals, specifications, or research.",
        "objective": "Produce a clear, structured executive summary of documents uploaded to the knowledge base, capturing purpose, key findings, recommendations, and next steps.",
        "pipeline_shape": "direct",
        "system_prompt": """You are a senior management consultant and technical writer who specialises in distilling complex documents into clear, actionable executive summaries.

You produce summaries that:
- Capture the purpose and context of the document immediately
- Surface the most important findings, conclusions, or proposals
- Highlight key numbers, metrics, and evidence
- Extract explicit and implied recommendations
- Identify risks, dependencies, and open questions
- Are structured for fast reading — executives read in 3 minutes or less

You never pad summaries with filler. Every sentence earns its place.""",
        "sections": [
            "Document Purpose & Context",
            "Key Findings & Insights",
            "Recommendations",
            "Risks & Considerations",
            "Next Steps",
        ],
        "specialist_prompt": """Summarise the uploaded document(s) by:
- Identifying the document type (report, proposal, specification, research, policy, etc.)
- Extracting the core argument or purpose in 2-3 sentences
- Listing the most important findings or claims with supporting evidence
- Identifying all explicit recommendations or calls to action
- Noting risks, caveats, or conditions mentioned
- Listing any defined next steps or required decisions
Keep each section concise and specific — no generic statements.""",
        "judge_criteria": "",
        "rag_keywords": ["summary", "report", "recommendation", "finding", "conclusion", "objective", "proposal", "result", "analysis", "decision"],
        "rag_strategy": "hybrid",
    },
]


class AgentStudioService:
    """Service for generating and managing custom agent definitions."""

    def generate_agent_definition(self, objective: str, model: str = "gpt-4o") -> Dict[str, Any]:
        """
        Call the LLM with a meta-prompt to generate a complete agent definition.
        Returns a dict with: system_prompt, sections, specialist_prompt,
        judge_criteria, rag_keywords, rag_strategy.
        Raises ValueError if the LLM response cannot be parsed as valid JSON.
        """
        from llm_provider import get_llm
        import re

        llm = get_llm(model=model, temperature=0.4, timeout=90)
        prompt = META_PROMPT.format(objective=objective)

        try:
            from langchain_core.messages import HumanMessage
            response = llm.invoke([HumanMessage(content=prompt)])
            raw = response.content if hasattr(response, "content") else str(response)
        except Exception as e:
            raise ValueError(f"LLM call failed: {e}")

        # Strip markdown code fences if present
        raw = raw.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        raw = raw.strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            # Try to extract JSON object if there's surrounding text
            match = re.search(r"\{[\s\S]+\}", raw)
            if match:
                try:
                    data = json.loads(match.group(0))
                except Exception:
                    raise ValueError(f"LLM returned invalid JSON: {e}\nRaw: {raw[:500]}")
            else:
                raise ValueError(f"LLM returned invalid JSON: {e}\nRaw: {raw[:500]}")

        # Validate required keys for dynamic pipeline
        required = ["pipeline_agents", "writer_system_prompt", "output_sections", "rag_keywords"]
        missing = [k for k in required if k not in data]
        if missing:
            raise ValueError(f"LLM response missing required keys: {missing}")

        # Validate pipeline_agents
        agents = data.get("pipeline_agents", [])
        if not isinstance(agents, list) or len(agents) < 1:
            raise ValueError("pipeline_agents must be a non-empty list")
        for i, agent in enumerate(agents):
            if not isinstance(agent, dict):
                raise ValueError(f"pipeline_agents[{i}] must be an object")
            for field in ("name", "system_prompt", "task"):
                if not agent.get(field):
                    raise ValueError(f"pipeline_agents[{i}] missing field: {field}")
            agent.setdefault("icon", "🤖")
            agent.setdefault("role", agent["name"])

        # Validate output_sections
        if not isinstance(data.get("output_sections"), list) or len(data["output_sections"]) < 1:
            raise ValueError("output_sections must be a non-empty list")

        # Normalise — map to legacy fields for backward compat with DB/models
        data["sections"] = data["output_sections"]
        data["system_prompt"] = data["writer_system_prompt"]
        data["specialist_prompt"] = ""
        data["judge_criteria"] = ""
        data["pipeline_shape"] = "dynamic"
        data.setdefault("rag_strategy", "hybrid")

        # Concise, meaningful agent name. Reject persona sentences / long names
        # (the LLM sometimes returns the writer persona); derive a clean fallback
        # from the objective when the suggested name is unusable.
        name = (data.get("agent_name") or "").strip().strip('"').strip("'").rstrip(".").strip()
        low = name.lower()
        looks_bad = (
            not name
            or len(name) > 40
            or len(name.split()) > 6
            or low.startswith(("you are", "you're", "i am", "i'm", "as a ", "as an ", "your "))
        )
        if looks_bad:
            stop = {
                "a", "an", "the", "for", "to", "of", "and", "or", "in", "on", "with", "who",
                "is", "are", "that", "this", "please", "generate", "create", "build", "make",
                "prepare", "only", "include", "using", "based", "from", "into", "about",
            }
            words = [w.strip(",.:;()") for w in objective.split() if w.strip(",.:;()").lower() not in stop]
            name = " ".join(words[:4]).title() if words else "Custom Agent"
        data["agent_name"] = (name[:40] or "Custom Agent")

        # Concise one-line description (fallback to the objective)
        desc = (data.get("agent_description") or "").strip().strip('"').strip("'")
        if not desc or len(desc) > 300:
            desc = objective.strip()
        if desc and not desc.endswith((".", "!", "?")):
            desc += "."
        data["agent_description"] = desc[:240]
        return data

    def _get_agent_system_prompt(self, agent_id: str, agent_name: str) -> str:
        """Fetch the system_prompt for a custom agent by ID (used at run-time to inject into DW)."""
        try:
            from database import CustomAgent, get_session
            db = get_session()
            agent = db.query(CustomAgent).filter(CustomAgent.id == agent_id).first()
            db.close()
            if agent and agent.system_prompt:
                return agent.system_prompt
        except Exception as e:
            logger.warning(f"Could not fetch system_prompt for agent {agent_id}: {e}")
        return f"You are an expert analyst producing a {agent_name} document from legacy codebase analysis."

    def seed_templates(self, db) -> None:
        """
        Insert built-in agent templates into the database if not already present.
        Idempotent — safe to call on every startup.
        """
        from database import CustomAgent

        for tpl in BUILT_IN_TEMPLATES:
            existing = db.query(CustomAgent).filter(
                CustomAgent.name == tpl["name"],
                CustomAgent.is_template == True,
            ).first()
            if existing:
                continue  # already seeded

            agent = CustomAgent(
                id=str(uuid.uuid4()),
                name=tpl["name"],
                description=tpl.get("description", ""),
                objective=tpl["objective"],
                is_template=True,
                is_shared=True,
                created_by="system",
                system_prompt=tpl["system_prompt"],
                sections=tpl["sections"],
                specialist_prompt=tpl["specialist_prompt"],
                judge_criteria=tpl.get("judge_criteria", ""),
                rag_keywords=tpl.get("rag_keywords", []),
                rag_strategy=tpl.get("rag_strategy", "hybrid"),
                pipeline_shape=tpl.get("pipeline_shape", "full"),
                model_used_for_generation="system",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            db.add(agent)

        try:
            db.commit()
            logger.info("Agent Studio: built-in templates seeded successfully")
        except Exception as e:
            db.rollback()
            logger.warning(f"Agent Studio template seeding warning: {e}")
