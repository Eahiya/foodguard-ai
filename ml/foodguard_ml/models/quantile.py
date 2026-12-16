"""Prediction intervals: LightGBM quantile regression + a conformal correction.

Three LightGBM models estimate the 10th, 50th and 90th percentiles of the log price
change. Quantile models are often too narrow or too wide, so the interval is then
corrected with **conformalized quantile regression** (CQR, Romano et al. 2019) on a
calibration set that comes *after* the fitting rows in time:

    score_i = max(q10_i − y_i, y_i − q90_i)
    Q = the ⌈(n + 1)(1 − α)⌉ / n empirical quantile of the scores
    interval = [q10 − Q, q90 + Q]

Q can be negative (the raw interval was too wide), which narrows it. With α = 0.2 the
corrected interval targets 80 % coverage.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.models.base import Contributions
from foodguard_ml.models.regressors import LightGBMModel


class QuantileModel:
    name = "lightgbm_quantile"

    def __init__(
        self, params: dict[str, Any] | None = None, alpha: float = config.INTERVAL_ALPHA
    ) -> None:
        self.params = params or {}
        self.alpha = alpha
        self.correction_ = 0.0
        self.calibration_size_ = 0

    def fit(self, X: pd.DataFrame, y: pd.Series) -> QuantileModel:
        lo, mid, hi = config.QUANTILES
        self.models_ = {
            q: LightGBMModel(self.params, objective="quantile").fit(X, y, alpha=q)
            for q in (lo, mid, hi)
        }
        return self

    def raw_quantiles(self, X: pd.DataFrame) -> np.ndarray:
        """(rows, 3) predictions for p10, p50, p90, sorted so they never cross."""
        preds = np.column_stack([self.models_[q].predict(X) for q in config.QUANTILES])
        return np.sort(preds, axis=1)

    def calibrate(self, X: pd.DataFrame, y: pd.Series) -> QuantileModel:
        """Conformal correction from rows the quantile models did not see."""
        y_arr = y.to_numpy(dtype=float)
        ok = ~np.isnan(y_arr)
        if ok.sum() < 20:
            self.correction_, self.calibration_size_ = 0.0, int(ok.sum())
            return self
        q = self.raw_quantiles(X.loc[ok])
        scores = np.maximum(q[:, 0] - y_arr[ok], y_arr[ok] - q[:, 2])
        n = len(scores)
        level = min(1.0, np.ceil((n + 1) * (1 - self.alpha)) / n)
        self.correction_ = float(np.quantile(scores, level, method="higher"))
        self.calibration_size_ = n
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.raw_quantiles(X)[:, 1]

    def predict_interval(self, X: pd.DataFrame) -> np.ndarray:
        """(rows, 3): corrected p10, p50, p90 of the log price change."""
        q = self.raw_quantiles(X)
        lo = q[:, 0] - self.correction_
        hi = q[:, 2] + self.correction_
        mid = np.clip(q[:, 1], lo, hi)
        return np.column_stack([np.minimum(lo, mid), mid, np.maximum(hi, mid)])

    def explain(self, X: pd.DataFrame) -> Contributions:
        return self.models_[config.QUANTILES[1]].explain(X)
