"""Model artefacts on disk: ``ml/artefacts/<model_name>/<version>/``.

Each version folder holds ``model.joblib`` (the bundle), ``config.json`` (settings,
seed, tuned parameters), ``metrics.json`` (back-test metrics when an evaluation of the
same data exists), ``feature_list.json``, ``global_importance.json`` and ``data_hash``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib

from foodguard_ml import config
from foodguard_ml.models.bundle import ModelBundle


def model_dir(name: str = config.MODEL_NAME) -> Path:
    return config.ARTEFACTS_DIR / name


def evaluation_metrics(demo: bool, digest: str) -> dict[str, Any]:
    """Back-test metrics for the same data (matched by hash), else {}.

    The classification reliability bins are kept: the API serves them as calibration data.
    """
    path = config.ARTEFACTS_DIR / "evaluation" / ("demo" if demo else "real") / "metrics.json"
    if not path.exists():
        return {}
    summary = json.loads(path.read_text())
    if summary.get("data_hash") != digest:
        return {}
    keep = (
        "pooled",
        "by_commodity",
        "classification",
        "calibration_methods",
        "lead_time",
        "over_time",
        "ranking_backtest_mase",
        "replay",
        "settings",
    )
    return {k: summary[k] for k in keep if k in summary}


def save(bundle: ModelBundle) -> Path:
    meta = bundle.metadata
    path = model_dir(meta["name"]) / meta["version"]
    path.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path / "model.joblib", compress=3)
    cfg = {k: v for k, v in meta.items() if k not in ("features", "global_importance")}
    (path / "config.json").write_text(json.dumps(cfg, indent=2, default=str))
    (path / "feature_list.json").write_text(json.dumps(meta["features"], indent=2))
    (path / "global_importance.json").write_text(json.dumps(meta["global_importance"], indent=2))
    metrics = evaluation_metrics(meta["is_demo"], meta["data_hash"])
    (path / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))
    (path / "data_hash").write_text(meta["data_hash"] + "\n")
    return path


def versions(name: str = config.MODEL_NAME) -> list[Path]:
    root = model_dir(name)
    if not root.exists():
        return []
    return sorted(p for p in root.iterdir() if (p / "model.joblib").exists())


def latest(name: str = config.MODEL_NAME, demo: bool | None = None) -> Path | None:
    """Newest saved version; with ``demo`` set, newest of that mode only."""
    found = versions(name)
    if demo is not None:
        tag = "-demo-" if demo else "-real-"
        found = [p for p in found if tag in p.name]
    return found[-1] if found else None


def load(path: Path) -> ModelBundle:
    bundle = joblib.load(path / "model.joblib")
    if not isinstance(bundle, ModelBundle):
        raise TypeError(f"{path} does not hold a ModelBundle")
    return bundle


def metrics_of(path: Path) -> dict[str, Any]:
    f = path / "metrics.json"
    return json.loads(f.read_text()) if f.exists() else {}


def refresh_metrics(demo: bool, engine: Any = None) -> list[str]:
    """Attach the latest evaluation to every saved version trained on the same data.

    The back-test can finish after a version was saved and published (Docker's first
    start publishes at once and back-tests in the background). Rewrites each matching
    bundle's ``metrics.json`` and, with an engine, ``model_versions.metrics``. Returns the
    versions updated.
    """
    updated = []
    for path in versions():
        if ("-demo-" in path.name) != demo:
            continue
        digest = (path / "data_hash").read_text().strip() if (path / "data_hash").exists() else ""
        metrics = evaluation_metrics(demo, digest) if digest else {}
        if not metrics:
            continue
        (path / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))
        updated.append(path.name)
        if engine is not None:
            from sqlalchemy import update

            from foodguard_ml.db import reflect

            table = reflect(engine, "model_versions")
            if table is not None:
                with engine.begin() as conn:
                    conn.execute(
                        update(table)
                        .where(table.c.version == path.name)
                        .values(metrics=json.loads(json.dumps(metrics, default=str)))
                    )
    return updated
