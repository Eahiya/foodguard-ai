"""Model versions, their back-test metrics and calibration data."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ModelVersion
from app.schemas.data import ModelMetricsOut, ModelSummary
from app.services.common import active_version, version_by_name

__all__ = ["active_version", "list_models", "model_metrics", "promote"]

INTERVAL_MODEL = "lightgbm_quantile"


def holdout_summary(mv: ModelVersion) -> dict[str, Any]:
    """Headline hold-out numbers: point-model and baseline MASE, interval coverage,
    spike ROC-AUC and Brier. Empty when no evaluation matched the training data."""
    metrics = mv.metrics or {}
    point = (mv.config or {}).get("point_model")
    holdout = metrics.get("pooled", {}).get("holdout", {})
    out: dict[str, Any] = {}
    for h, models in holdout.items():
        out[h] = {
            "mase": models.get(point, {}).get("mase") if point else None,
            "mase_seasonal_naive": models.get("seasonal_naive", {}).get("mase"),
            "coverage_80": models.get(INTERVAL_MODEL, {}).get("coverage_80"),
        }
    spike = metrics.get("classification", {}).get("holdout", {})
    if spike:
        out["spike"] = {k: spike.get(k) for k in ("roc_auc", "pr_auc", "brier", "brier_raw")}
    return out


async def list_models(session: AsyncSession) -> list[ModelSummary]:
    rows = await session.scalars(select(ModelVersion).order_by(ModelVersion.id.desc()))
    return [
        ModelSummary(
            version=mv.version,
            name=mv.name,
            is_active=mv.is_active,
            is_demo=mv.is_demo,
            created_at=mv.created_at,
            point_model=(mv.config or {}).get("point_model"),
            data_hash=mv.data_hash,
            holdout=holdout_summary(mv),
        )
        for mv in rows
    ]


async def model_metrics(session: AsyncSession, version: str) -> ModelMetricsOut:
    mv = await version_by_name(session, version)
    assert mv is not None
    metrics = dict(mv.metrics or {})
    classification = metrics.get("classification", {})
    calibration = {
        split: {
            "reliability": values.get("reliability", []),
            "brier": values.get("brier"),
            "brier_raw": values.get("brier_raw"),
            "base_rate": values.get("base_rate"),
        }
        for split, values in classification.items()
    }
    calibration["method"] = (mv.config or {}).get("spike_calibration", {})
    return ModelMetricsOut(
        version=mv.version,
        is_active=mv.is_active,
        is_demo=mv.is_demo,
        config=mv.config or {},
        metrics=metrics,
        calibration=calibration,
        global_importance=mv.global_importance or {},
    )


async def promote(session: AsyncSession, version: str) -> ModelVersion:
    """Make ``version`` the active model (exactly one is active). Does not commit."""
    mv = await version_by_name(session, version)
    assert mv is not None
    # Two statements (not ORM attribute changes): the partial unique index allows one
    # active row, and the identity map may hold a stale ``is_active`` for ``mv``.
    await session.execute(
        update(ModelVersion)
        .where(ModelVersion.is_active, ModelVersion.id != mv.id)
        .values(is_active=False)
    )
    await session.execute(
        update(ModelVersion).where(ModelVersion.id == mv.id).values(is_active=True)
    )
    await session.refresh(mv)
    return mv
