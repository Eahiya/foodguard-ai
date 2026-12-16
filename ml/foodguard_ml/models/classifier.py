"""Spike-risk classifier: LightGBM + probability calibration (PROMPT.md §5.2).

The label is ``spike_3m`` (Alert or Crisis within the next 3 months). The classifier is
fitted on the earlier part of the training window and calibrated on the later part
(``validation_months``), so the calibration map is learned on rows the model did not
see. Isotonic regression is used when the calibration rows hold at least
``config.ISOTONIC_MIN_POSITIVES`` positives; otherwise Platt scaling (a logistic fit on
the model's log-odds). The calibrated probability is the published spike-risk score.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.models.base import Contributions, TreeInput, shap_tree
from foodguard_ml.models.regressors import lgbm_kwargs


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class SpikeClassifier(TreeInput):
    name = "lightgbm_spike"

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        self.params = params or {}
        self.method_ = "none"
        self.calibrator_: Any = None
        self.calibration_size_ = 0
        self.calibration_positives_ = 0

    def fit(self, X: pd.DataFrame, y: pd.Series) -> SpikeClassifier:
        import lightgbm as lgb

        self._learn_categories(X)
        self.model_ = lgb.LGBMClassifier(**lgbm_kwargs(self.params)).fit(
            self._frame(X), y.to_numpy(dtype=int)
        )
        return self

    def predict_proba_raw(self, X: pd.DataFrame) -> np.ndarray:
        proba = np.asarray(self.model_.predict_proba(self._frame(X)), dtype=float)
        return proba[:, 1]

    def calibrate(self, X: pd.DataFrame, y: pd.Series) -> SpikeClassifier:
        """Fit the calibration map on later rows (isotonic if enough positives, else Platt)."""
        from sklearn.isotonic import IsotonicRegression
        from sklearn.linear_model import LogisticRegression

        y_arr = y.to_numpy(dtype=int)
        raw = self.predict_proba_raw(X)
        self.calibration_size_ = len(y_arr)
        self.calibration_positives_ = int(y_arr.sum())
        if len(np.unique(y_arr)) < 2:
            self.method_, self.calibrator_ = "none", None
        elif self.calibration_positives_ >= config.ISOTONIC_MIN_POSITIVES:
            self.method_ = "isotonic"
            self.calibrator_ = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
            self.calibrator_.fit(raw, y_arr)
        else:
            self.method_ = "platt"
            self.calibrator_ = LogisticRegression().fit(_logit(raw).reshape(-1, 1), y_arr)
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """Calibrated probability of a spike within the next 3 months."""
        raw = self.predict_proba_raw(X)
        if self.method_ == "isotonic":
            return np.asarray(self.calibrator_.predict(raw), dtype=float)
        if self.method_ == "platt":
            return np.asarray(
                self.calibrator_.predict_proba(_logit(raw).reshape(-1, 1))[:, 1], dtype=float
            )
        return raw

    def explain(self, X: pd.DataFrame) -> Contributions:
        """SHAP of the uncalibrated model, in log-odds (calibration is monotone)."""
        return shap_tree(self.model_, self._frame(X))
