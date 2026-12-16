"""Unsupervised flag for unusual current behaviour (PROMPT.md §5.2).

Two detectors; a row is flagged when either fires, and ``anomaly_source`` says which:

* **stl**: decompose the series' log price over the last 60 months up to *t* (STL,
  period 12, robust) and standardise the residual at *t* by the median absolute deviation
  of the earlier residuals. Flag when |z| ≥ ``config.STL_Z_THRESHOLD``.
* **isolation_forest**: an Isolation Forest on the driver vector (international prices,
  fuel, fertiliser, exchange rate, weather, conflict, FAO index), trained on the training
  rows. Flags the most unusual ``config.ISOLATION_CONTAMINATION`` share of months.

Both use data up to *t* only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.features import feature_specs

DRIVER_GROUPS = {
    "international",
    "fuel",
    "fertiliser",
    "exchange_rate",
    "weather",
    "conflict",
    "fao_food_price_index",
}
STL_WINDOW = 60
STL_MIN_POINTS = 36


def driver_columns() -> list[str]:
    return [s.name for s in feature_specs() if s.group in DRIVER_GROUPS]


def stl_zscore(logp: np.ndarray) -> float:
    """Robust z-score of the STL residual at the last point of a monthly series."""
    from statsmodels.tsa.seasonal import STL

    s = pd.Series(np.asarray(logp, dtype=float)[-STL_WINDOW:])
    if s.notna().sum() < STL_MIN_POINTS or np.isnan(s.iloc[-1]):
        return float("nan")
    s = s.interpolate(limit_direction="both")
    resid = np.asarray(STL(s.to_numpy(), period=12, robust=True).fit().resid)
    past = resid[:-1]
    mad = float(np.median(np.abs(past - np.median(past))))
    scale = 1.4826 * mad
    if not np.isfinite(scale) or scale <= 1e-9:
        return float("nan")
    return float(resid[-1] / scale)


class AnomalyDetector:
    name = "anomaly_stl_iforest"

    def fit(self, X: pd.DataFrame) -> AnomalyDetector:
        from sklearn.ensemble import IsolationForest

        cols = driver_columns()
        data = X[cols].astype(float)
        self.medians_ = data.median().fillna(0.0)
        self.iforest_ = IsolationForest(
            n_estimators=200,
            contamination=config.ISOLATION_CONTAMINATION,
            random_state=config.RANDOM_SEED,
        ).fit(data.fillna(self.medians_).to_numpy())
        return self

    def iforest_flags(self, X: pd.DataFrame) -> np.ndarray:
        data = X[driver_columns()].astype(float).fillna(self.medians_)
        return np.asarray(self.iforest_.predict(data.to_numpy()) == -1)

    def detect(self, X: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
        """Flags for rows of X; ``history`` is the series grid (iso3, commodity, period, logp)."""
        periods = pd.to_datetime(X["month"]).dt.to_period("M")
        series = {
            k: g.set_index("period")["logp"] for k, g in history.groupby(["iso3", "commodity"])
        }
        z = []
        for iso3, commodity, period in zip(X["iso3"], X["commodity"], periods, strict=True):
            s = series.get((iso3, commodity))
            z.append(stl_zscore(s.loc[:period].to_numpy()) if s is not None else float("nan"))
        stl_z = np.asarray(z)
        stl_flag = np.abs(np.nan_to_num(stl_z)) >= config.STL_Z_THRESHOLD
        iso_flag = self.iforest_flags(X)
        source = np.where(
            stl_flag & iso_flag,
            "both",
            np.where(stl_flag, "stl", np.where(iso_flag, "isolation_forest", "")),
        )
        return pd.DataFrame(
            {
                "stl_z": stl_z,
                "anomaly_flag": stl_flag | iso_flag,
                "anomaly_source": [s or None for s in source],
            },
            index=X.index,
        )
