"""The production model bundle: everything needed to publish forecasts.

``train_bundle`` fits, on every labelled row of the qualifying series:

* one point model per horizon (``config.POINT_MODEL``, LightGBM by default) → p50;
* one quantile model per horizon, calibrated (CQR) on the last 12 labelled months → p10/p90;
* the spike classifier, calibrated on the same last 12 months;
* the anomaly detector.

LightGBM settings come from the same Optuna search as the back-test (pre-hold-out rows
only, fixed seed), so ``train`` and ``evaluate`` agree.

``ModelBundle.forecast`` then scores each series at its latest month with a price.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.evaluation.backtest import make_folds, tune_lightgbm
from foodguard_ml.explain import (
    explanation_record,
    family_drivers,
    global_importance,
    grouped,
    narrative,
)
from foodguard_ml.features import feature_names
from foodguard_ml.harmonise.build import BuildResult
from foodguard_ml.labels.alps import alps_band, alps_projection
from foodguard_ml.models.anomaly import AnomalyDetector
from foodguard_ml.models.base import Contributions
from foodguard_ml.models.classifier import SpikeClassifier
from foodguard_ml.models.dataset import data_hash, make_dataset, target_change
from foodguard_ml.models.quantile import QuantileModel
from foodguard_ml.models.regressors import make_regressor
from foodguard_ml.reference import countries
from foodguard_ml.series import series_grid

BAND_CODES = tuple(name.lower() for name in config.ALPS_BAND_NAMES)
IMPORTANCE_ROWS = 2000


@dataclass
class ModelBundle:
    point: dict[int, Any]
    quantile: dict[int, QuantileModel]
    spike: SpikeClassifier
    anomaly: AnomalyDetector
    metadata: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ forecasting

    def predict_rows(self, X: pd.DataFrame) -> RowPredictions:
        """Score model rows (features plus iso3 and commodity), with SHAP for each model.

        Shared by :meth:`forecast` and the API's what-if endpoint, so a what-if with no
        adjustment reproduces the published forecast.
        """
        X = X.reset_index(drop=True)
        spike_contrib = self.spike.explain(X)
        horizons = {}
        for h in sorted(self.point):
            p50 = self.point[h].predict(X)
            iv = self.quantile[h].predict_interval(X)
            horizons[h] = HorizonPrediction(
                lo=np.minimum(iv[:, 0], p50),
                p50=p50,
                hi=np.maximum(iv[:, 2], p50),
                contributions=self.point[h].explain(X),
            )
        return RowPredictions(
            spike_prob=self.spike.predict_proba(X),
            spike_raw=self.spike.predict_proba_raw(X),
            spike_contributions=spike_contrib,
            drivers=[family_drivers(spike_contrib, X, i, c) for i, c in enumerate(X["commodity"])],
            horizons=horizons,
        )

    @staticmethod
    def describe_row(
        pred: RowPredictions, X: pd.DataFrame, i: int, h: int, country: str
    ) -> dict[str, Any]:
        """SHAP records, driver-family totals and the narrative for row ``i``, horizon ``h``."""
        X = X.reset_index(drop=True)
        hp = pred.horizons[h]
        prob = float(pred.spike_prob[i])
        return {
            "shap": {
                "price": explanation_record(
                    hp.contributions, X, i, "log price change", float(hp.p50[i])
                ),
                "spike": explanation_record(
                    pred.spike_contributions,
                    X,
                    i,
                    "log-odds (before calibration)",
                    _logit(float(pred.spike_raw[i])),
                )
                | {"probability": prob},
            },
            "grouped": {
                "price": grouped(hp.contributions, i),
                "spike": grouped(pred.spike_contributions, i),
            },
            "narrative": narrative(
                str(X["commodity"].iloc[i]),
                country,
                prob,
                pred.drivers[i],
                h,
                float(hp.lo[i]),
                float(hp.p50[i]),
                float(hp.hi[i]),
            ),
        }

    def forecast(self, build: BuildResult) -> pd.DataFrame:
        """One row per qualifying series × horizon at the series' latest priced month."""
        data = _qualifying(build)
        grid = series_grid(build.panel)
        latest = (
            data.dropna(subset=["logp_l0"])
            .sort_values("period")
            .groupby(["iso3", "commodity"], sort=True)
            .tail(1)
            .reset_index(drop=True)
        )
        if latest.empty:
            return pd.DataFrame()
        names = countries().set_index("iso3")["name"].to_dict()
        observed = grid.dropna(subset=["logp_obs"]).groupby(["iso3", "commodity"])["period"].max()

        pred = self.predict_rows(latest)
        records = cast(list[dict[str, Any]], latest.to_dict("records"))
        anomalies = self.anomaly.detect(latest, grid)
        series = {k: g.set_index("period") for k, g in grid.groupby(["iso3", "commodity"])}

        rows = []
        for h in sorted(self.point):
            hp = pred.horizons[h]
            for i, r in enumerate(records):
                key = (r["iso3"], r["commodity"])
                period: pd.Period = r["period"]
                logp0 = float(r["logp_l0"])
                s = series[key].loc[:period]
                cal = pd.PeriodIndex(s.index).month.to_numpy()
                band_now = float(r["alps_band"]) if pd.notna(r["alps_band"]) else np.nan
                proj = alps_projection(s["logp_obs"].to_numpy(), cal, h, logp0 + float(hp.p50[i]))
                code = alps_band(np.array([proj]))[0] if np.isfinite(proj) else band_now
                band = BAND_CODES[int(code)] if pd.notna(code) else "normal"
                rows.append(
                    {
                        "iso3": r["iso3"],
                        "commodity": r["commodity"],
                        "origin_month": period.to_timestamp() + pd.Timedelta(days=14),
                        "horizon": int(h),
                        "p10": float(np.exp(logp0 + hp.lo[i])),
                        "p50": float(np.exp(logp0 + hp.p50[i])),
                        "p90": float(np.exp(logp0 + hp.hi[i])),
                        "spike_prob": float(np.clip(pred.spike_prob[i], 0.0, 1.0)),
                        "alps_band": band,
                        "alps_projected": float(proj) if np.isfinite(proj) else None,
                        "alps_band_now": BAND_CODES[int(band_now)] if pd.notna(band_now) else None,
                        "anomaly_flag": bool(anomalies["anomaly_flag"].iloc[i]),
                        "anomaly_source": anomalies["anomaly_source"].iloc[i],
                        "data_as_of": observed.get(key, period).to_timestamp()
                        + pd.Timedelta(days=14),
                        **self.describe_row(pred, latest, i, h, names.get(r["iso3"], r["iso3"])),
                    }
                )
        return pd.DataFrame(rows)


@dataclass
class HorizonPrediction:
    """Predicted change in log price for one horizon (interval ordered around p50)."""

    lo: np.ndarray
    p50: np.ndarray
    hi: np.ndarray
    contributions: Contributions


@dataclass
class RowPredictions:
    """Everything the bundle predicts for a set of model rows."""

    spike_prob: np.ndarray
    spike_raw: np.ndarray
    spike_contributions: Contributions
    drivers: list[Any]
    horizons: dict[int, HorizonPrediction]


def _logit(p: float) -> float:
    p = min(max(p, 1e-9), 1 - 1e-9)
    return float(np.log(p / (1 - p)))


def _qualifying(build: BuildResult) -> pd.DataFrame:
    cov = build.coverage
    return make_dataset(build.features, build.labels, cov[cov["qualifies"]])


def _split_last(df: pd.DataFrame, months: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    cut = df["period"].max() - months
    return df[df["period"] <= cut], df[df["period"] > cut]


def train_bundle(
    build: BuildResult,
    cfg: config.BacktestConfig = config.BACKTEST,
    params: dict[str, Any] | None = None,
    point_model: str | None = None,
) -> ModelBundle:
    """Fit the production bundle on all labelled rows of the qualifying series."""
    point_model = point_model or config.POINT_MODEL
    data = _qualifying(build)
    if data.empty:
        raise RuntimeError("no qualifying series to train on")
    tuning: dict[str, Any] = {"source": "given"}
    if params is None:
        holdout_start = make_folds(data["period"], cfg)[-1].origin
        params, tuning = tune_lightgbm(data, holdout_start, cfg)
    point: dict[int, Any] = {}
    quantile: dict[int, QuantileModel] = {}
    importance: dict[str, Any] = {}
    recent = data[data["period"] > data["period"].max() - 24].tail(IMPORTANCE_ROWS)
    rows: dict[str, int] = {}
    for h in config.HORIZONS_MONTHS:
        d = data.assign(y=target_change(data, h)).dropna(subset=["y"])
        rows[f"h{h}"] = len(d)
        point[h] = make_regressor(point_model, h, params).fit(d, d["y"])
        fit, cal = _split_last(d, cfg.validation_months)
        quantile[h] = QuantileModel(params).fit(fit, fit["y"]).calibrate(cal, cal["y"])
        importance[f"price_h{h}"] = global_importance(point[h].explain(recent))
    s = data.dropna(subset=["spike_3m"])
    fit, cal = _split_last(s, cfg.validation_months)
    spike = SpikeClassifier().fit(fit, fit["spike_3m"]).calibrate(cal, cal["spike_3m"])
    importance["spike"] = global_importance(spike.explain(recent))
    anomaly = AnomalyDetector().fit(data)

    trained = datetime.now(UTC)
    digest = data_hash(data.drop(columns=["period"]))
    metadata = {
        "name": config.MODEL_NAME,
        "version": f"{trained:%Y%m%dT%H%M%SZ}-{'demo' if build.demo else 'real'}-{digest[:8]}",
        "trained_at": trained.isoformat(),
        "is_demo": build.demo,
        "data_hash": digest,
        "feature_set": config.FEATURE_SET,
        "features": feature_names(),
        "point_model": point_model,
        "horizons": list(config.HORIZONS_MONTHS),
        "lightgbm_params": params,
        "tuning": tuning,
        "seed": config.RANDOM_SEED,
        "training_rows": rows,
        "last_month": str(data["period"].max()),
        "cqr_correction": {f"h{h}": q.correction_ for h, q in quantile.items()},
        "spike_calibration": {
            "method": spike.method_,
            "rows": spike.calibration_size_,
            "positives": spike.calibration_positives_,
        },
        "global_importance": importance,
    }
    return ModelBundle(point, quantile, spike, anomaly, metadata)
