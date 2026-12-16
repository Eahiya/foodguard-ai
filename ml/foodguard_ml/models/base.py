"""The interface every model shares (PROMPT.md §5.2): fit, predict, predict_interval or
predict_proba, explain.

``explain`` returns SHAP contributions per row on the model's own output scale (log
price change for regressors, log-odds for the spike classifier), named by feature, with
country and commodity as single features even when a model one-hot encodes them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np
import pandas as pd

from foodguard_ml.models.dataset import CATEGORICAL, model_columns


@dataclass
class Contributions:
    """SHAP values for a set of rows."""

    values: np.ndarray  # (rows, features)
    base: np.ndarray  # (rows,) expected value
    names: list[str]

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.values, columns=self.names)


@runtime_checkable
class Regressor(Protocol):
    name: str

    def fit(self, X: pd.DataFrame, y: pd.Series) -> Regressor: ...

    def predict(self, X: pd.DataFrame) -> np.ndarray: ...

    def explain(self, X: pd.DataFrame) -> Contributions: ...


class TreeInput:
    """Turns model rows into the frame tree models see (categories fixed at fit time)."""

    categories_: dict[str, list[str]]

    def _learn_categories(self, X: pd.DataFrame) -> None:
        self.categories_ = {c: sorted(X[c].dropna().astype(str).unique()) for c in CATEGORICAL}

    def _frame(self, X: pd.DataFrame) -> pd.DataFrame:
        cols = model_columns()
        out = X.reindex(columns=cols).copy()
        for c in CATEGORICAL:
            out[c] = pd.Categorical(out[c].astype("object"), categories=self.categories_[c])
        numeric = [c for c in cols if c not in CATEGORICAL]
        out[numeric] = out[numeric].astype(float)
        return out


def shap_tree(model: Any, X: pd.DataFrame) -> Contributions:
    """TreeExplainer SHAP values (exact for tree ensembles)."""
    import shap

    explainer = shap.TreeExplainer(model)
    values = np.asarray(explainer.shap_values(X))
    if values.ndim == 3:  # some versions return (rows, features, classes)
        values = values[..., -1]
    base = np.asarray(explainer.expected_value, dtype=float).reshape(-1)[-1]
    return Contributions(values, np.full(len(X), base), list(X.columns))
