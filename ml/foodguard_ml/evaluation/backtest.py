"""Rolling-origin back-test (PROMPT.md §5.4).

Time is split like this (``config.BACKTEST``)::

    |------------ tuning + rolling folds ------------|---- hold-out (24 months) ----|
    first_origin   o1     o2    ...    each 6 months   holdout_start            last

For a fold with origin *o*:

* **training rows** have period ≤ o − gap (gap = 3 months = the longest horizon), so every
  training target and spike label was already known at *o*;
* the **last 12 months** of the training rows are held back to calibrate the prediction
  interval (CQR) and the spike probabilities; point models use all training rows;
* **test rows** have period in [o, next origin).

Hyper-parameters are tuned with Optuna once, on rows before the hold-out only. The
hold-out fold is scored with the same procedure but is never seen while tuning or
choosing models.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, cast

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.evaluation.metrics import mase_scales
from foodguard_ml.models.classifier import SpikeClassifier
from foodguard_ml.models.dataset import data_hash, target_change
from foodguard_ml.models.quantile import QuantileModel
from foodguard_ml.models.regressors import make_regressor

logger = logging.getLogger(__name__)

INTERVAL_MODEL = "lightgbm_quantile"
TUNED_MODELS = {"lightgbm", "lightgbm_per_commodity"}


@dataclass(frozen=True)
class Fold:
    index: int
    origin: pd.Period
    test_end: pd.Period  # inclusive
    train_end: pd.Period  # inclusive
    holdout: bool

    def label(self) -> str:
        return "holdout" if self.holdout else f"fold {self.index}"


@dataclass
class BacktestResult:
    predictions: pd.DataFrame  # one row per model, horizon and test row
    spike: pd.DataFrame  # one row per test row: label, prob_raw, prob
    bands: pd.DataFrame  # iso3, commodity, period, alps_band (for lead times)
    folds: list[Fold]
    params: dict[str, Any]
    tuning: dict[str, Any]
    settings: dict[str, Any]
    data_hash: str
    timings: dict[str, float] = field(default_factory=dict)


def make_folds(periods: pd.Series, cfg: config.BacktestConfig = config.BACKTEST) -> list[Fold]:
    """Rolling origins every ``step_months`` from ``first_origin``, then the hold-out."""
    last = periods.max()
    holdout_start = last - (cfg.holdout_months - 1)
    origin = pd.Period(cfg.first_origin, "M")
    folds: list[Fold] = []
    while origin < holdout_start:
        end = min(origin + (cfg.step_months - 1), holdout_start - 1)
        folds.append(Fold(len(folds) + 1, origin, end, origin - cfg.gap_months, False))
        origin = origin + cfg.step_months
    folds.append(Fold(len(folds) + 1, holdout_start, last, holdout_start - cfg.gap_months, True))
    return folds


def _split_calibration(
    train: pd.DataFrame, train_end: pd.Period, months: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    cut = train_end - months
    return train[train["period"] <= cut], train[train["period"] > cut]


# ------------------------------------------------------------------------------- tuning


def tune_lightgbm(
    data: pd.DataFrame,
    holdout_start: pd.Period,
    cfg: config.BacktestConfig = config.BACKTEST,
    horizons: Sequence[int] = config.HORIZONS_MONTHS,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Optuna search for the LightGBM regressor, on pre-hold-out rows only.

    Inner split: validate on the last ``validation_months`` before the hold-out gap,
    train on rows ending ``gap_months`` before that. Objective: log MAE averaged over
    the horizons. Returns (best params, a summary for the report).
    """
    if cfg.tune_trials <= 0:
        return {}, {"trials": 0}
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    pre = data[data["period"] <= holdout_start - cfg.gap_months]
    val_start = pre["period"].max() - (cfg.validation_months - 1)
    tr = pre[pre["period"] <= val_start - cfg.gap_months]
    va = pre[pre["period"] >= val_start]

    def objective(trial: Any) -> float:
        params = {
            "num_leaves": trial.suggest_int("num_leaves", 7, 63, log=True),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 100, 800, step=50),
            "min_child_samples": trial.suggest_int("min_child_samples", 5, 60),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "subsample": trial.suggest_float("subsample", 0.5, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10.0, log=True),
        }
        maes = []
        for h in horizons:
            a = tr.assign(y=target_change(tr, h)).dropna(subset=["y"])
            b = va.assign(y=target_change(va, h)).dropna(subset=["y"])
            model = make_regressor("lightgbm", h, params).fit(a, a["y"])
            maes.append(float(np.mean(np.abs(model.predict(b) - b["y"].to_numpy()))))
        return float(np.mean(maes))

    sampler = optuna.samplers.TPESampler(seed=config.RANDOM_SEED)
    study = optuna.create_study(direction="minimize", sampler=sampler)
    study.optimize(objective, n_trials=cfg.tune_trials)
    summary = {
        "trials": cfg.tune_trials,
        "best_value_mae_log": float(study.best_value),
        "train_rows_end": str(tr["period"].max()),
        "validation": f"{val_start}..{pre['period'].max()}",
    }
    return dict(study.best_params), summary


# ----------------------------------------------------------------------------- one fold


def _fold_predictions(
    fold: Fold,
    data: pd.DataFrame,
    models: Sequence[str],
    horizons: Sequence[int],
    params: dict[str, Any],
    cfg: config.BacktestConfig,
    timings: dict[str, float],
) -> tuple[list[pd.DataFrame], pd.DataFrame]:
    train_all = data[data["period"] <= fold.train_end]
    test_all = data[(data["period"] >= fold.origin) & (data["period"] <= fold.test_end)]
    keep = ["iso3", "commodity", "period", "logp_l0"]
    out: list[pd.DataFrame] = []
    for h in horizons:
        train = train_all.assign(y_chg=target_change(train_all, h)).dropna(subset=["y_chg"])
        test = test_all.assign(y_chg=target_change(test_all, h)).dropna(subset=["y_chg"])
        if train.empty or test.empty:
            continue
        scale = mase_scales(train, h)
        base = test[keep].assign(
            fold=fold.index,
            origin=cast(Any, fold.origin),
            holdout=fold.holdout,
            horizon=h,
            y_true=test["y_chg"].to_numpy(),
        )
        base = base.merge(scale.reset_index(), on=["iso3", "commodity"], how="left")
        for name in models:
            t0 = time.perf_counter()
            model = make_regressor(name, h, params if name in TUNED_MODELS else None)
            model.fit(train, train["y_chg"])
            pred = model.predict(test)
            timings[name] = timings.get(name, 0.0) + time.perf_counter() - t0
            out.append(base.assign(model=name, y_pred=pred))
        t0 = time.perf_counter()
        fit, cal = _split_calibration(train, fold.train_end, cfg.validation_months)
        q = QuantileModel(params).fit(fit, fit["y_chg"]).calibrate(cal, cal["y_chg"])
        iv = q.predict_interval(test)
        timings[INTERVAL_MODEL] = timings.get(INTERVAL_MODEL, 0.0) + time.perf_counter() - t0
        out.append(
            base.assign(
                model=INTERVAL_MODEL,
                y_pred=iv[:, 1],
                p10=iv[:, 0],
                p90=iv[:, 2],
                cqr_correction=q.correction_,
            )
        )

    # Spike scores for every tested month, including those whose label is not known yet:
    # lead time before an episode needs the forecasts made just before it.
    t0 = time.perf_counter()
    train = train_all.dropna(subset=["spike_3m"])
    spike = pd.DataFrame()
    if not test_all.empty and train["spike_3m"].nunique() == 2:
        fit, cal = _split_calibration(train, fold.train_end, cfg.validation_months)
        clf = SpikeClassifier().fit(fit, fit["spike_3m"])
        clf.calibrate(cal, cal["spike_3m"])
        spike = test_all[["iso3", "commodity", "period"]].assign(
            fold=fold.index,
            holdout=fold.holdout,
            label=test_all["spike_3m"].to_numpy(),
            prob_raw=clf.predict_proba_raw(test_all),
            prob=clf.predict_proba(test_all),
            calibration=clf.method_,
        )
    timings["spike_classifier"] = timings.get("spike_classifier", 0.0) + (time.perf_counter() - t0)
    return out, spike


# ----------------------------------------------------------------------------- driver


def run_backtest(
    data: pd.DataFrame,
    cfg: config.BacktestConfig = config.BACKTEST,
    horizons: Sequence[int] = config.HORIZONS_MONTHS,
    progress: Callable[[str], None] | None = None,
) -> BacktestResult:
    """Run every fold for every model. ``data`` comes from ``make_dataset``."""
    say = progress or logger.info
    folds = make_folds(data["period"], cfg)
    holdout_start = folds[-1].origin
    t0 = time.perf_counter()
    params, tuning = tune_lightgbm(data, holdout_start, cfg, horizons)
    timings: dict[str, float] = {"tuning": time.perf_counter() - t0}
    say(f"tuned LightGBM ({tuning.get('trials', 0)} trials): {params or 'defaults'}")

    frames: list[pd.DataFrame] = []
    spikes: list[pd.DataFrame] = []
    for fold in folds:
        preds, spike = _fold_predictions(fold, data, cfg.models, horizons, params, cfg, timings)
        frames += preds
        spikes.append(spike)
        say(f"{fold.label()}: origin {fold.origin}, test to {fold.test_end}")

    bands = data[["iso3", "commodity", "period", "alps_band"]].copy()
    settings = {
        **asdict(cfg),
        "horizons": list(horizons),
        "seed": config.RANDOM_SEED,
        "quantiles": list(config.QUANTILES),
        "interval_alpha": config.INTERVAL_ALPHA,
        "spike_threshold": config.SPIKE_THRESHOLD,
        "isotonic_min_positives": config.ISOTONIC_MIN_POSITIVES,
        "feature_set": config.FEATURE_SET,
        "holdout_start": str(holdout_start),
        "last_period": str(folds[-1].test_end),
    }
    return BacktestResult(
        predictions=pd.concat(frames, ignore_index=True),
        spike=pd.concat([s for s in spikes if not s.empty], ignore_index=True),
        bands=bands,
        folds=folds,
        params=params,
        tuning=tuning,
        settings=settings,
        data_hash=data_hash(data.drop(columns=["period"])),
        timings=timings,
    )
