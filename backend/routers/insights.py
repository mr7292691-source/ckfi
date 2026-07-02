"""Insights, diagrams, knowledge-graph, search, export, and artifact-health routes."""
from __future__ import annotations

import io
import json
import logging
import re
import zipfile
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from database import AnalysisResult, DocumentChunk, Project, get_db
from models import InsightsResponse
from services import diagram_service, export_service, insights_service, rag_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/projects/{project_id}/insights", response_model=InsightsResponse)
async def get_insights(project_id: str):
    """Get code hotspots, DB optimizations, and modernization recommendations"""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status != "ready":
        raise HTTPException(status_code=400, detail="Project not ready")

    # Get project chunks
    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.project_id == project_id
    ).all()

    # Generate insights
    insights = insights_service.analyze_project(project_id, chunks)

    return InsightsResponse(
        code_hotspots=insights['code_hotspots'],
        db_optimizations=insights['db_optimizations'],
        modernization_recommendations=insights['modernization_recommendations'],
        tech_stack_analysis=insights['tech_stack']
    )


@router.post("/api/projects/{project_id}/diagrams/architecture")
async def generate_architecture_diagram(project_id: str):
    """Generate system architecture diagram"""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Get project data
    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.project_id == project_id
    ).all()

    # Generate diagram
    diagram = diagram_service.generate_architecture_diagram(project_id, chunks)

    return {
        "diagram_type": "architecture",
        "format": "mermaid",
        "diagram": diagram,
        "preview_url": None  # Could generate image if needed
    }


@router.post("/api/projects/{project_id}/diagrams/database")
async def generate_er_diagram(project_id: str):
    """Generate database ER diagram"""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Get database-related chunks
    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.project_id == project_id,
        DocumentChunk.language.in_(['sql', 'plsql', 'tsql'])
    ).all()

    # Generate ER diagram
    diagram = diagram_service.generate_er_diagram(project_id, chunks)

    return {
        "diagram_type": "er_diagram",
        "format": "mermaid",
        "diagram": diagram,
        "preview_url": None
    }


@router.get("/api/projects/{project_id}/knowledge-graph")
async def get_knowledge_graph(project_id: str, max_nodes: int = Query(80, ge=10, le=200)):
    """Return knowledge graph nodes and edges for visualization."""
    db = next(get_db())

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    graph = rag_service.get_knowledge_graph(project_id, max_nodes=max_nodes)
    return graph


@router.get("/api/search")
async def search_artifacts(
    q: str,
    project_id: Optional[str] = None,
    analysis_type: Optional[str] = None,
    limit: int = 20,
):
    """Full-text search across all artifact content."""
    if not q or len(q.strip()) < 2:
        raise HTTPException(status_code=400, detail="Query must be at least 2 characters")
    db = next(get_db())
    query = db.query(AnalysisResult, Project.name.label("project_name")).join(
        Project, AnalysisResult.project_id == Project.id
    ).filter(
        AnalysisResult.status.in_(["complete", "partial"]),
        AnalysisResult.result.ilike(f"%{q}%"),
    )
    if project_id:
        query = query.filter(AnalysisResult.project_id == project_id)
    if analysis_type:
        query = query.filter(AnalysisResult.analysis_type == analysis_type)
    rows = query.limit(limit).all()

    results = []
    for analysis, project_name in rows:
        # Extract snippet around match
        content = analysis.result or ""
        try:
            parsed = json.loads(content)
            text = parsed.get("raw_output") or str(parsed)
        except Exception:
            text = content
        idx = text.lower().find(q.lower())
        start = max(0, idx - 100)
        end = min(len(text), idx + 200)
        snippet = ("..." if start > 0 else "") + text[start:end] + ("..." if end < len(text) else "")
        results.append({
            "analysis_id": analysis.id,
            "project_id": analysis.project_id,
            "project_name": project_name,
            "analysis_type": analysis.analysis_type,
            "quality_score": analysis.quality_score,
            "snippet": snippet,
            "created_at": analysis.created_at.isoformat() if analysis.created_at else None,
        })
    return results


@router.get("/api/projects/{project_id}/export-package")
async def export_project_package(project_id: str):
    """Download all completed artifacts as a ZIP archive with README."""
    db = next(get_db())
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    analyses = db.query(AnalysisResult).filter(
        AnalysisResult.project_id == project_id,
        AnalysisResult.status.in_(["complete", "partial"]),
    ).all()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        readme_lines = [
            f"# {project.name} — Artifact Package\n",
            f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}\n\n",
            "## Artifacts\n",
        ]
        for analysis in analyses:
            try:
                docx_bytes = export_service.to_word(analysis.result, analysis.analysis_type, project_id)
                safe_name = re.sub(r'[^\w]', '_', project.name)
                date_str = datetime.utcnow().strftime("%Y%m%d")
                filename = f"{safe_name}_{analysis.analysis_type.upper()}_v1.0_{date_str}.docx"
                zf.writestr(filename, docx_bytes)
                score_str = f"{analysis.quality_score:.0f}%" if analysis.quality_score else "N/A"
                readme_lines.append(f"- **{filename}** — Quality: {score_str}\n")
            except Exception as e:
                logger.warning(f"Skipping {analysis.id} in export: {e}")

        zf.writestr("README.md", "".join(readme_lines))

    buf.seek(0)
    safe_proj = re.sub(r'[^\w]', '_', project.name)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_proj}_artifacts.zip"'},
    )


@router.get("/api/projects/{project_id}/artifact-health")
async def get_artifact_health(project_id: str):
    """Return freshness / drift status for all project artifacts."""
    db = next(get_db())
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    analyses = db.query(AnalysisResult).filter(
        AnalysisResult.project_id == project_id,
        AnalysisResult.status.in_(["complete", "partial"]),
    ).all()

    results = []
    for a in analyses:
        days = None
        if a.created_at:
            days = (datetime.utcnow() - a.created_at).days

        # Drift: compare source_hash at generation time vs current project content_hash
        drift = False
        if a.source_hash and project.content_hash:
            drift = a.source_hash != project.content_hash

        if drift:
            health = "drifted"
        elif days is not None and days > 7:
            health = "stale"
        else:
            health = "fresh"

        results.append({
            "analysis_id": a.id,
            "analysis_type": a.analysis_type,
            "health_status": health,
            "days_since_generation": days,
            "drift_detected": drift,
            "quality_score": a.quality_score,
            "grounding_score": a.grounding_score,
        })
    return results
