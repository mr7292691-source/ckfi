"""
Quality Loop Service — Self-improving artifact generation.

Runs up to MAX_RUNS iterations with escalating LLM strategies.
Stops when quality score >= TARGET_SCORE (default 90).
Stores every version in artifact_versions; proposes the best one.

Strategy ladder:
  Run 1: gpt-4.1-mini  (fast baseline)
  Run 2: gpt-4o        (smarter model)
  Run 3: gpt-4.1 T=0.2 (high-quality conservative)
  Run 4: gpt-4.1 CoT   (chain-of-thought reasoning)
  Run 5: gpt-4.1 synthesis (best-of-prior synthesis)
"""

import uuid
import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Strategy ladder
# ---------------------------------------------------------------------------

STRATEGY_LADDER: List[Dict[str, Any]] = [
    {
        "model": "gpt-4o-mini",
        "temperature": 0.7,
        "strategy": "baseline",
        "description": "Fast baseline generation",
    },
    {
        "model": "gpt-4o",
        "temperature": 0.7,
        "strategy": "standard",
        "description": "High-quality standard generation",
    },
    {
        "model": "gpt-4o",
        "temperature": 0.2,
        "strategy": "conservative",
        "description": "High-quality low-temperature precise generation",
    },
    {
        "model": "gpt-4o",
        "temperature": 0.7,
        "strategy": "chain_of_thought",
        "description": "Step-by-step reasoning for thoroughness",
    },
    {
        "model": "gpt-4o",
        "temperature": 0.4,
        "strategy": "synthesis",
        "description": "Best-of synthesis: builds on the strongest prior draft",
        "uses_prior_versions": True,
    },
]

DEFAULT_TARGET_SCORE: float = 90.0
DEFAULT_MAX_RUNS: int = 5


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class QualityLoopService:
    """Orchestrates the self-improving artifact generation loop."""

    def __init__(self, agent_service, rag_service):
        self.agent_service = agent_service
        self.rag_service = rag_service

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run_quality_loop(
        self,
        analysis_id: str,
        project_id: str,
        analysis_type: str,
        project_data: Dict[str, Any],
        options: Dict[str, Any],
        db,
        progress_callback: Optional[Callable] = None,
        sme_feedback: Optional[str] = None,
        target_score: float = DEFAULT_TARGET_SCORE,
        max_runs: int = DEFAULT_MAX_RUNS,
    ) -> Dict[str, Any]:
        """
        Run the self-improving quality loop.
        Returns the best result dict augmented with loop metadata.
        """
        from database import ArtifactVersion  # local import to avoid circular deps

        best_result: Optional[Dict[str, Any]] = None
        best_score: float = 0.0
        best_version_num: int = 1
        all_versions: List[Dict[str, Any]] = []
        prior_draft: Optional[str] = None  # content of best run so far

        for run_idx, strategy_cfg in enumerate(STRATEGY_LADDER[:max_runs]):
            run_num = run_idx + 1
            model = strategy_cfg["model"]
            temperature = strategy_cfg["temperature"]
            strategy = strategy_cfg["strategy"]

            # ── notify UI ────────────────────────────────────────────────
            if progress_callback:
                progress_callback({
                    "type": "quality_loop_start",
                    "run": run_num,
                    "max_runs": max_runs,
                    "model": model,
                    "strategy": strategy,
                    "description": strategy_cfg["description"],
                    "target_score": target_score,
                })

            logger.info(
                f"[QualityLoop] Run {run_num}/{max_runs} — "
                f"model={model}  strategy={strategy}"
            )

            try:
                # Synthesis run gets the best draft so far
                current_prior = prior_draft if strategy_cfg.get("uses_prior_versions") else None

                result = self.agent_service.run_analysis(
                    analysis_type=analysis_type,
                    project_data=project_data,
                    model=model,
                    temperature=temperature,
                    options=options,
                    progress_callback=progress_callback,
                    sme_feedback=sme_feedback,
                    prior_draft=current_prior,
                    strategy=strategy,
                )

                # ── extract scores ────────────────────────────────────────
                judge_score = float(result.get("judge_score") or 0)
                content = result.get("content", {})
                raw_output = ""
                if isinstance(content, dict):
                    raw_output = content.get("raw_output", "")
                elif isinstance(content, str):
                    raw_output = content

                # Grounding score (keyword overlap — no extra API call)
                retrieved = project_data.get("_retrieved_chunks", [])
                grounding_data = self.rag_service.compute_grounding_score(raw_output, retrieved)
                grounding_pct = grounding_data.get("grounding_score", 0.5) * 100

                # Composite: judge 70% + grounding 30%
                overall_score = judge_score * 0.7 + grounding_pct * 0.3

                # ── persist version ───────────────────────────────────────
                version = ArtifactVersion(
                    id=str(uuid.uuid4()),
                    analysis_id=analysis_id,
                    project_id=project_id,
                    version_num=run_num,
                    model_used=model,
                    temperature=temperature,
                    strategy=strategy,
                    content=raw_output,
                    quality_score=round(overall_score, 2),
                    judge_score=judge_score,
                    grounding_score=round(grounding_data.get("grounding_score", 0), 3),
                    judge_feedback=result.get("judge_feedback", {}),
                    token_count=result.get("token_count") or 0,
                    cost=float(result.get("cost") or 0),
                    is_best=False,
                    created_at=datetime.utcnow(),
                )
                db.add(version)
                db.commit()
                db.refresh(version)

                all_versions.append({
                    "version": version,
                    "result": result,
                    "score": overall_score,
                })

                logger.info(
                    f"[QualityLoop] Run {run_num} ▶ "
                    f"overall={overall_score:.1f}  "
                    f"judge={judge_score:.1f}  "
                    f"grounding={grounding_pct:.1f}%"
                )

                # ── notify UI with per-run result ─────────────────────────
                if progress_callback:
                    progress_callback({
                        "type": "quality_loop_result",
                        "run": run_num,
                        "score": round(overall_score, 1),
                        "judge_score": round(judge_score, 1),
                        "grounding_score": round(grounding_pct, 1),
                        "model": model,
                        "strategy": strategy,
                        "target_met": overall_score >= target_score,
                    })

                # ── track best ────────────────────────────────────────────
                if overall_score > best_score:
                    best_score = overall_score
                    best_result = result
                    best_version_num = run_num
                    prior_draft = raw_output  # keep best content for synthesis

                # ── early exit if target met ──────────────────────────────
                if overall_score >= target_score:
                    logger.info(
                        f"[QualityLoop] ✅ Target {target_score}% met at run {run_num}"
                    )
                    break

            except Exception as exc:
                logger.error(
                    f"[QualityLoop] Run {run_num} failed: {exc}", exc_info=True
                )
                if progress_callback:
                    progress_callback({
                        "type": "quality_loop_error",
                        "run": run_num,
                        "error": str(exc),
                    })
                continue

        # ── mark the best version ─────────────────────────────────────────
        if all_versions:
            best_ver = all_versions[best_version_num - 1]["version"]
            best_ver.is_best = True
            db.commit()

            if progress_callback:
                progress_callback({
                    "type": "quality_loop_complete",
                    "best_run": best_version_num,
                    "best_score": round(best_score, 1),
                    "total_runs": len(all_versions),
                    "target_met": best_score >= target_score,
                })

        # ── augment best result with loop metadata ────────────────────────
        if best_result is None:
            return {
                "error": "All quality loop runs failed",
                "status": "failed",
                "quality_loop_runs": len(all_versions),
            }

        best_result["quality_loop_runs"] = len(all_versions)
        best_result["best_version_num"] = best_version_num
        best_result["best_score"] = round(best_score, 2)
        best_result["grounding_score"] = (
            all_versions[best_version_num - 1]["version"].grounding_score
            if all_versions else 0.0
        )
        best_result["citation_count"] = grounding_data.get("citation_count", 0) if all_versions else 0

        return best_result
