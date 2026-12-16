"""Publish a trained bundle's forecasts to the database (PROMPT.md §5.5).

Writes, in one transaction:

* the ``model_versions`` row (created or updated by name + version). It becomes active
  when no version is active yet, or when ``activate`` is set;
* ``forecasts`` for every qualifying series at its latest month and each horizon, after
  deleting this version's earlier forecasts (re-publishing is idempotent);
* one ``explanations`` row per forecast: SHAP top 10, family totals and the narrative.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import Engine, delete, insert, select, update

from foodguard_ml.db import reflect
from foodguard_ml.harmonise.build import BuildResult
from foodguard_ml.models import registry
from foodguard_ml.models.bundle import ModelBundle

logger = logging.getLogger(__name__)

FORECAST_COLUMNS = (
    "iso3",
    "commodity",
    "origin_month",
    "horizon",
    "p10",
    "p50",
    "p90",
    "spike_prob",
    "alps_band",
    "anomaly_flag",
    "anomaly_source",
    "data_as_of",
)


def _tables(engine: Engine) -> dict[str, Any]:
    names = ("model_versions", "forecasts", "explanations")
    found = {n: reflect(engine, n) for n in names}
    missing = [n for n, t in found.items() if t is None]
    if missing:
        raise RuntimeError(f"Database tables missing ({missing}): run the migrations first")
    return found


def publish(
    engine: Engine,
    bundle: ModelBundle,
    build: BuildResult,
    artefact_path: Path,
    activate: bool = False,
) -> dict[str, Any]:
    """Write the version, its forecasts and explanations. Returns a short summary."""
    t = _tables(engine)
    mv, fc, ex = t["model_versions"], t["forecasts"], t["explanations"]
    meta = bundle.metadata
    forecasts = bundle.forecast(build)
    if forecasts.empty:
        raise RuntimeError("nothing to publish: no qualifying series has a recent price")

    version_row = {
        "name": meta["name"],
        "version": meta["version"],
        "is_demo": bool(meta["is_demo"]),
        "artefact_path": str(artefact_path),
        "data_hash": meta["data_hash"],
        "config": {k: v for k, v in meta.items() if k not in ("features", "global_importance")},
        "metrics": registry.metrics_of(artefact_path),
        "feature_list": meta["features"],
        "global_importance": meta["global_importance"],
    }
    with engine.begin() as conn:
        found = conn.execute(
            select(mv.c.id, mv.c.is_active).where(
                (mv.c.name == meta["name"]) & (mv.c.version == meta["version"])
            )
        ).first()
        if found is None:
            version_id = conn.execute(
                insert(mv).values(**version_row, is_active=False).returning(mv.c.id)
            ).scalar_one()
        else:
            version_id = found.id
            conn.execute(update(mv).where(mv.c.id == version_id).values(**version_row))
        any_active = conn.execute(select(mv.c.id).where(mv.c.is_active)).first() is not None
        make_active = activate or not any_active
        if make_active:
            conn.execute(update(mv).where(mv.c.is_active).values(is_active=False))
            conn.execute(update(mv).where(mv.c.id == version_id).values(is_active=True))

        conn.execute(delete(fc).where(fc.c.model_version_id == version_id))
        rows = []
        for r in forecasts.to_dict("records"):
            row = {c: r[c] for c in FORECAST_COLUMNS}
            row["origin_month"] = pd.Timestamp(row["origin_month"]).date()
            row["data_as_of"] = pd.Timestamp(row["data_as_of"]).date()
            row["model_version_id"] = version_id
            rows.append(row)
        ids = (
            conn.execute(insert(fc).returning(fc.c.id, sort_by_parameter_order=True), rows)
            .scalars()
            .all()
        )
        conn.execute(
            insert(ex),
            [
                {
                    "forecast_id": fid,
                    "shap": r["shap"],
                    "grouped": r["grouped"],
                    "narrative": r["narrative"],
                }
                for fid, r in zip(ids, forecasts.to_dict("records"), strict=True)
            ],
        )
    summary = {
        "model_version_id": version_id,
        "version": meta["version"],
        "active": make_active or bool(found and found.is_active),
        "forecasts": len(rows),
        "series": int(forecasts[["iso3", "commodity"]].drop_duplicates().shape[0]),
    }
    logger.info("Published %s", summary)
    return summary
