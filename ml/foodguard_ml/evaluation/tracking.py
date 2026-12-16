"""MLflow logging. Tracking must never break training: failures become warnings."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from foodguard_ml import config

logger = logging.getLogger(__name__)


def _flat(prefix: str, value: Any, out: dict[str, float]) -> None:
    if isinstance(value, Mapping):
        for k, v in value.items():
            _flat(f"{prefix}.{k}" if prefix else str(k), v, out)
    elif isinstance(value, bool):
        return
    elif isinstance(value, int | float) and value == value:  # skip NaN
        out[prefix.replace(" ", "_")] = float(value)


def flatten_metrics(summary: Mapping[str, Any], keys: tuple[str, ...]) -> dict[str, float]:
    out: dict[str, float] = {}
    for key in keys:
        if key in summary:
            _flat(key, summary[key], out)
    return out


def log_run(
    experiment: str,
    run_name: str,
    params: Mapping[str, Any],
    metrics: Mapping[str, float],
    tags: Mapping[str, str],
    documents: Mapping[str, Any] | None = None,
    files: list[Path] | None = None,
) -> str | None:
    """Log one run; returns its id, or None if MLflow is unavailable."""
    try:
        import mlflow

        mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(experiment)
        with mlflow.start_run(run_name=run_name) as run:
            mlflow.log_params(
                {k: json.dumps(v) if not isinstance(v, str) else v for k, v in params.items()}
            )
            if metrics:
                mlflow.log_metrics(dict(metrics))
            mlflow.set_tags(dict(tags))
            for name, doc in (documents or {}).items():
                mlflow.log_dict(doc, name)
            for path in files or []:
                if path.exists():
                    mlflow.log_artifact(str(path))
            return str(run.info.run_id)
    except Exception as exc:  # noqa: BLE001 (tracking is best effort)
        logger.warning("MLflow logging skipped (%s): %s", config.MLFLOW_TRACKING_URI, exc)
        return None
