"""``pipeline evaluate``: back-test, report, artefacts and MLflow run."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from foodguard_ml import config
from foodguard_ml.evaluation.backtest import BacktestResult, run_backtest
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
    (out / "metrics.json").write_text(json.dumps(summary, indent=2, default=str))
    res.predictions.astype({"period": str, "origin": str}).to_parquet(
        out / "predictions.parquet", index=False
    )
    res.spike.astype({"period": str}).to_parquet(out / "spike_predictions.parquet", index=False)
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
