"""Stats and metadata routes."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter

from agent_service import LangChainAgentService
from database import AnalysisResult, Project, get_db
from llm_provider import get_available_models, get_provider_info

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/llm-provider")
async def get_llm_provider():
    """Return current LLM provider configuration (no secrets exposed)."""
    return get_provider_info()


@router.get("/api/llm-provider/models")
async def get_llm_models():
    """Return available model options for the current LLM provider."""
    return {"models": get_available_models()}


@router.get("/api/stats")
async def get_dashboard_stats():
    """Get dashboard statistics including projects, deliverables, tokens, and costs"""
    db = next(get_db())

    try:
        # Get today's date range
        today = datetime.utcnow().date()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())

        # Get this week's date range (Monday to Sunday)
        from datetime import timedelta
        week_start = today - timedelta(days=today.weekday())
        week_start_dt = datetime.combine(week_start, datetime.min.time())

        # Get this month's date range
        month_start = today.replace(day=1)
        month_start_dt = datetime.combine(month_start, datetime.min.time())

        # Count projects
        total_projects = db.query(Project).count()
        projects_this_month = db.query(Project).filter(
            Project.created_at >= month_start_dt
        ).count()

        # Count all deliverables (analyses)
        total_deliverables = db.query(AnalysisResult).filter(
            AnalysisResult.status.in_(['complete', 'partial'])
        ).count()

        deliverables_today = db.query(AnalysisResult).filter(
            AnalysisResult.status.in_(['complete', 'partial']),
            AnalysisResult.created_at >= today_start,
            AnalysisResult.created_at <= today_end
        ).count()

        deliverables_this_week = db.query(AnalysisResult).filter(
            AnalysisResult.status.in_(['complete', 'partial']),
            AnalysisResult.created_at >= week_start_dt
        ).count()

        # Calculate total tokens and cost
        from sqlalchemy import func

        token_stats = db.query(
            func.coalesce(func.sum(AnalysisResult.token_count), 0).label('total_tokens'),
            func.coalesce(func.sum(AnalysisResult.cost), 0).label('total_cost')
        ).filter(
            AnalysisResult.status.in_(['complete', 'partial'])
        ).first()

        total_tokens = int(token_stats.total_tokens) if token_stats else 0
        total_cost = float(token_stats.total_cost) if token_stats else 0.0

        # Today's tokens and cost
        today_stats = db.query(
            func.coalesce(func.sum(AnalysisResult.token_count), 0).label('tokens'),
            func.coalesce(func.sum(AnalysisResult.cost), 0).label('cost')
        ).filter(
            AnalysisResult.status.in_(['complete', 'partial']),
            AnalysisResult.created_at >= today_start,
            AnalysisResult.created_at <= today_end
        ).first()

        tokens_today = int(today_stats.tokens) if today_stats else 0
        cost_today = float(today_stats.cost) if today_stats else 0.0

        return {
            "projects": {
                "total": total_projects,
                "this_month": projects_this_month
            },
            "deliverables": {
                "total": total_deliverables,
                "today": deliverables_today,
                "this_week": deliverables_this_week
            },
            "tokens": {
                "total": total_tokens,
                "today": tokens_today
            },
            "cost": {
                "total": round(total_cost, 2),
                "today": round(cost_today, 2)
            }
        }
    except Exception as e:
        logger.error(f"Error getting stats: {str(e)}", exc_info=True)
        return {
            "projects": {"total": 0, "this_month": 0},
            "deliverables": {"total": 0, "today": 0, "this_week": 0},
            "tokens": {"total": 0, "today": 0},
            "cost": {"total": 0.0, "today": 0.0}
        }


@router.get("/api/recent-activity")
async def get_recent_activity(limit: int = 10):
    """Get recent activity including project creations and deliverable generations"""
    db = next(get_db())

    try:
        from datetime import timedelta

        activities = []

        # Get recent analyses (deliverables) — single JOIN query, no N+1
        from sqlalchemy.orm import joinedload
        recent_analyses = db.query(AnalysisResult).options(
            joinedload(AnalysisResult.project)
        ).filter(
            AnalysisResult.status.in_(['complete', 'partial', 'failed', 'in-progress'])
        ).order_by(AnalysisResult.created_at.desc()).limit(limit).all()

        for analysis in recent_analyses:
            project_name = analysis.project.name if analysis.project else "Unknown Project"

            # Determine activity type and title based on analysis type and status
            analysis_type_labels = {
                'brd': 'BRD',
                'srs': 'SRS',
                'sad': 'SAD',
                'sdd': 'SDD',
                'frd': 'FRD',
                'hld': 'HLD',
                'lld': 'LLD',
                'reverse_eng': 'Reverse Engineering',
                'test_cases': 'Test Cases',
                'data_dictionary': 'Data Dictionary',
                'api_spec': 'API Spec',
                'release_notes': 'Release Notes',
                'user_stories': 'User Stories',
                'migration_plan': 'Migration Plan'
            }

            type_label = analysis_type_labels.get(analysis.analysis_type, analysis.analysis_type.upper())

            if analysis.status == 'complete':
                title = f"{type_label} Generated"
                activity_type = "deliverable"
            elif analysis.status == 'partial':
                title = f"{type_label} Partial"
                activity_type = "warning"
            elif analysis.status == 'in-progress':
                title = f"{type_label} In Progress"
                activity_type = "processing"
            elif analysis.status == 'failed':
                title = f"{type_label} Failed"
                activity_type = "error"
            else:
                title = f"{type_label} Pending"
                activity_type = "pending"

            activities.append({
                "id": str(analysis.id),
                "type": activity_type,
                "title": title,
                "project": project_name,
                "project_id": str(analysis.project_id),
                "timestamp": analysis.created_at.isoformat() if analysis.created_at else None,
                "status": analysis.status,
                "analysis_type": analysis.analysis_type
            })

        # Get recent project creations
        recent_projects = db.query(Project).order_by(
            Project.created_at.desc()
        ).limit(limit).all()

        for project in recent_projects:
            activities.append({
                "id": f"project-{project.id}",
                "type": "project",
                "title": "Project Created",
                "project": project.name,
                "project_id": str(project.id),
                "timestamp": project.created_at.isoformat() if project.created_at else None,
                "status": project.status,
                "analysis_type": None
            })

        # Sort all activities by timestamp (most recent first)
        activities.sort(key=lambda x: x['timestamp'] or '', reverse=True)

        # Return only the most recent items
        return activities[:limit]

    except Exception as e:
        logger.error(f"Error getting recent activity: {str(e)}", exc_info=True)
        return []


@router.get("/api/agent-personas")
async def get_agent_personas():
    """Return metadata about the 5 agent personas for the UI."""
    return {"personas": LangChainAgentService.get_agent_personas()}


@router.get("/api/stats/extended")
async def get_extended_stats():
    """Extended dashboard stats: quality, trending, cost trend."""
    from sqlalchemy import func
    db = next(get_db())

    avg_quality = 0.0
    total_artifacts = 0
    trending_type = None
    trending_count = 0
    cost_trend: list = []

    # Average quality score + artifact count
    try:
        q_stats = db.query(
            func.avg(AnalysisResult.quality_score).label("avg_quality"),
            func.count(AnalysisResult.id).label("total"),
        ).filter(AnalysisResult.status.in_(["complete", "partial"])).first()
        if q_stats:
            avg_quality = round(float(q_stats.avg_quality or 0), 1)
            total_artifacts = int(q_stats.total or 0)
    except Exception as e:
        logger.warning(f"Extended stats — quality query failed: {e}")

    # Trending artifact type
    try:
        top_type = db.query(
            AnalysisResult.analysis_type,
            func.count(AnalysisResult.id).label("cnt"),
        ).filter(
            AnalysisResult.status == "complete"
        ).group_by(AnalysisResult.analysis_type).order_by(
            func.count(AnalysisResult.id).desc()
        ).first()
        if top_type:
            trending_type = top_type.analysis_type
            trending_count = int(top_type.cnt)
    except Exception as e:
        logger.warning(f"Extended stats — trending query failed: {e}")

    # 30-day cost trend — use func.date() which works on SQLite and PostgreSQL
    try:
        trend_rows = db.query(
            func.date(AnalysisResult.created_at).label("date"),
            func.sum(AnalysisResult.cost).label("cost"),
        ).filter(
            AnalysisResult.status.in_(["complete", "partial"]),
            AnalysisResult.cost.isnot(None),
        ).group_by(
            func.date(AnalysisResult.created_at)
        ).order_by(
            func.date(AnalysisResult.created_at)
        ).limit(30).all()
        cost_trend = [
            {"date": str(r.date), "cost": round(float(r.cost or 0), 4)}
            for r in trend_rows
        ]
    except Exception as e:
        logger.warning(f"Extended stats — cost trend query failed: {e}")

    return {
        "avg_quality_score": avg_quality,
        "total_artifacts": total_artifacts,
        "trending_type": trending_type,
        "trending_count": trending_count,
        "cost_trend": cost_trend,
    }
