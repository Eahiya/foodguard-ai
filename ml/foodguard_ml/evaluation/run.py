"""``pipeline evaluate``: back-test, report, artefacts and MLflow run."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from foodguard_ml import config
from foodguard_ml.evaluation.backtest import BacktestResult, run_backtest
from foodguard_ml.evaluation.replay import build_replays, replay_summary
from foodguard_ml.evaluation.report import summarise, write_report
from foodguard_ml.evaluation.tracking import flatten_metrics, log_run
from foodguard_ml.harmonise.build import BuildResult
from foodguard_ml.models.dataset import make_dataset

logger = logging.getLogger(__name__)


def qualifying_dataset(build: BuildResult) -> Any:
    cov = build.coverage
    return make_dataset(build.features, build.labels, cov[cov["qualifies"]])


def evaluation_dir(demo: bool) -> Path:
    return config.ARTEFACTS_DIR / "evaluation" / ("demo" if demo else "real")


def evaluate(
    build: BuildResult,
    cfg: config.BacktestConfig = config.BACKTEST,
    write_docs: bool = True,
    progress: Callable[[str], None] | None = None,
) -> tuple[BacktestResult, dict[str, Any]]:
    """Run the back-test on a build and save everything it produced."""
    data = qualifying_dataset(build)
    res = run_backtest(data, cfg, progress=progress)
    summary = summarise(res)
    summary["mode"] = "demo" if build.demo else "real"

    out = evaluation_dir(build.demo)
    out.mkdir(parents=True, exist_ok=True)
    res.predictions.astype({"period": str, "origin": str}).to_parquet(
        out / "predictions.parquet", index=False
    )
    res.spike.astype({"period": str}).to_parquet(out / "spike_predictions.parquet", index=False)
    replays = build_replays(
        res.spike[["iso3", "commodity", "period", "prob"]],
        data[["iso3", "commodity", "period", "alps_band", "logp_l0"]],
        known_shocks=not build.demo,
    )
    summary["replay"] = replay_summary(replays)
    (out / "replays.json").write_text(
        json.dumps(
            {"data_hash": res.data_hash, "episodes": replays.to_dict("records")},
            default=str,
        )
    )
    (out / "metrics.json").write_text(json.dumps(summary, indent=2, default=str))
    files = write_report(summary, res, build.demo) if write_docs else []

    run_id = log_run(
        experiment="foodguard-backtest",
        run_name=f"backtest-{summary['mode']}",
        params={**res.settings, **{f"lgbm.{k}": v for k, v in res.params.items()}},
        metrics=flatten_metrics(summary, ("pooled", "lead_time", "ranking_backtest_mase"))
        | {
            f"classification.{split}.{k}": float(v)
            for split, c in summary["classification"].items()
            for k, v in c.items()
            if isinstance(v, int | float) and v == v
        },
        tags={
            "mode": summary["mode"],
            "data_hash": res.data_hash,
            "feature_set": config.FEATURE_SET,
        },
        documents={"metrics.json": summary},
        files=files,
    )
    summary["mlflow_run_id"] = run_id
    return res, summary


def store_replays(engine: Any, demo: bool) -> int:
    """Replace the ``replay_episodes`` rows of this mode with the latest evaluation's.

    Returns the number of episodes written (0 when there is no evaluation or table).
    """
    from datetime import UTC, datetime

    import pandas as pd
    from sqlalchemy import delete, insert

    from foodguard_ml.db import reflect

    path = evaluation_dir(demo) / "replays.json"
    table = reflect(engine, "replay_episodes") if engine is not None else None
    if table is None or not path.exists():
        return 0
    body = json.loads(path.read_text())
    now = datetime.now(UTC)
    rows = [
        {
            **{k: e[k] for k in ("iso3", "commodity", "duration_months", "peak_band")},
            "onset_month": pd.Period(e["onset"], "M").to_timestamp().date(),
            "end_month": pd.Period(e["end"], "M").to_timestamp().date(),
            "warned": bool(e["warned"]),
            "lead_months": int(e["lead_months"]),
            "max_prob_before": float(e["max_prob_before"]),
            "path": e["path"],
            "shocks": e["shocks"],
            "is_demo": demo,
            "data_hash": body["data_hash"],
            "evaluated_at": now,
        }
        for e in body["episodes"]
    ]
    with engine.begin() as conn:
        conn.execute(delete(table).where(table.c.is_demo == demo))
        if rows:
            conn.execute(insert(table), rows)
    return len(rows)
