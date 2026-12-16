"""Point forecasters of the log price change over one horizon (PROMPT.md §5.2).

Baselines: seasonal naïve, Elastic Net, Random Forest. Advanced: XGBoost, LightGBM.
All are **global** (pooled) models with country and commodity as categorical inputs,
except ``lightgbm_per_commodity``, which fits one LightGBM per commodity for comparison.
Preprocessing (imputation, scaling, encoding) is fitted inside ``fit``, so in a back-test
it only ever sees the fold's training rows.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.models.base import Contributions, TreeInput, shap_tree
from foodguard_ml.models.dataset import CATEGORICAL, model_columns

N_JOBS = 4

LGBM_DEFAULTS: dict[str, Any] = {
    "n_estimators": 400,
    "learning_rate": 0.03,
    "num_leaves": 31,
    "min_child_samples": 20,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
}
XGB_DEFAULTS: dict[str, Any] = {
    "n_estimators": 400,
    "learning_rate": 0.03,
    "max_depth": 5,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
}


def lgbm_kwargs(params: dict[str, Any] | None = None) -> dict[str, Any]:
    """LightGBM settings: defaults, then tuned values, then fixed reproducibility flags."""
    return {
        **LGBM_DEFAULTS,
        **(params or {}),
        "random_state": config.RANDOM_SEED,
        "n_jobs": N_JOBS,
        "deterministic": True,
        "force_row_wise": True,
        "verbose": -1,
    }


class SeasonalNaive:
    """Same month last year, scaled by the year-on-year change seen now.

    Uses the precomputed ``snaive_chg_h{h}`` column (see dataset.py). Where last year's
    price is missing it falls back to "no change" (the random walk).
    """

    name = "seasonal_naive"

    def __init__(self, horizon: int) -> None:
        self.horizon = horizon

    def fit(self, X: pd.DataFrame, y: pd.Series) -> SeasonalNaive:
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return X[f"snaive_chg_h{self.horizon}"].fillna(0.0).to_numpy(dtype=float)

    def explain(self, X: pd.DataFrame) -> Contributions:
        return Contributions(np.zeros((len(X), 0)), self.predict(X), [])


class ElasticNetModel:
    """Linear baseline: median imputation + scaling + one-hot country/commodity."""

    name = "elastic_net"

    def fit(self, X: pd.DataFrame, y: pd.Series) -> ElasticNetModel:
        from sklearn.compose import ColumnTransformer
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import ElasticNetCV
        from sklearn.model_selection import TimeSeriesSplit
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler

        cols = model_columns()
        numeric = [c for c in cols if c not in CATEGORICAL]
        self.prep_ = ColumnTransformer(
            [
                (
                    "num",
                    Pipeline(
                        [
                            ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                            ("scale", StandardScaler()),
                        ]
                    ),
                    numeric,
                ),
                (
                    "cat",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                    CATEGORICAL,
                ),
            ]
        )
        Xt = self.prep_.fit_transform(X[cols].astype({c: "object" for c in CATEGORICAL}))
        # Rows arrive in time order, so these folds never train on the future.
        self.model_ = ElasticNetCV(
            l1_ratio=[0.1, 0.5, 0.9, 1.0],
            alphas=30,
            cv=TimeSeriesSplit(n_splits=4),
            max_iter=5000,
            random_state=config.RANDOM_SEED,
        ).fit(Xt, y.to_numpy())
        self.background_ = Xt[:: max(1, len(Xt) // 500)]
        self.out_names_ = list(self.prep_.get_feature_names_out())
        return self

    def _transform(self, X: pd.DataFrame) -> np.ndarray:
        cols = model_columns()
        return np.asarray(self.prep_.transform(X[cols].astype({c: "object" for c in CATEGORICAL})))

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.model_.predict(self._transform(X)), dtype=float)

    def explain(self, X: pd.DataFrame) -> Contributions:
        import shap

        explainer = shap.LinearExplainer(self.model_, shap.maskers.Independent(self.background_))
        values = np.asarray(explainer.shap_values(self._transform(X)))
        # Fold transformed columns back to feature names (one-hot columns → iso3 / commodity).
        names = model_columns()
        index = {n: i for i, n in enumerate(names)}
        out = np.zeros((len(X), len(names)))
        for j, raw in enumerate(self.out_names_):
            kind, rest = raw.split("__", 1)
            feature = rest if kind == "num" else next(c for c in CATEGORICAL if rest.startswith(c))
            out[:, index[feature]] += values[:, j]
        base = float(np.asarray(explainer.expected_value).reshape(-1)[0])
        return Contributions(out, np.full(len(X), base), names)


class RandomForestModel(TreeInput):
    """Random Forest baseline; missing values handled natively by scikit-learn."""

    name = "random_forest"

    def fit(self, X: pd.DataFrame, y: pd.Series) -> RandomForestModel:
        from sklearn.ensemble import RandomForestRegressor

        self._learn_categories(X)
        self.model_ = RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=5,
            max_features=0.5,
            n_jobs=N_JOBS,
            random_state=config.RANDOM_SEED,
        ).fit(self._codes(X), y.to_numpy())
        return self

    def _codes(self, X: pd.DataFrame) -> pd.DataFrame:
        frame = self._frame(X)
        for c in CATEGORICAL:
            frame[c] = frame[c].cat.codes.astype(float).replace(-1.0, np.nan)
        return frame

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.model_.predict(self._codes(X)), dtype=float)

    def explain(self, X: pd.DataFrame) -> Contributions:
        return shap_tree(self.model_, self._codes(X))


class XGBoostModel(TreeInput):
    name = "xgboost"

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        self.params = params or {}

    def fit(self, X: pd.DataFrame, y: pd.Series) -> XGBoostModel:
        import xgboost as xgb

        self._learn_categories(X)
        self.model_ = xgb.XGBRegressor(
            **{**XGB_DEFAULTS, **self.params},
            enable_categorical=True,
            tree_method="hist",
            random_state=config.RANDOM_SEED,
            n_jobs=N_JOBS,
        ).fit(self._frame(X), y.to_numpy())
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.model_.predict(self._frame(X)), dtype=float)

    def explain(self, X: pd.DataFrame) -> Contributions:
        return shap_tree(self.model_, self._frame(X))


class LightGBMModel(TreeInput):
    name = "lightgbm"

    def __init__(self, params: dict[str, Any] | None = None, objective: str = "regression") -> None:
        self.params = params or {}
        self.objective = objective

    def fit(self, X: pd.DataFrame, y: pd.Series, alpha: float | None = None) -> LightGBMModel:
        import lightgbm as lgb

        self._learn_categories(X)
        extra: dict[str, Any] = {"alpha": alpha} if alpha is not None else {}
        self.model_ = lgb.LGBMRegressor(
            objective=self.objective, **lgbm_kwargs(self.params), **extra
        ).fit(self._frame(X), y.to_numpy())
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.model_.predict(self._frame(X)), dtype=float)

    def explain(self, X: pd.DataFrame) -> Contributions:
        return shap_tree(self.model_, self._frame(X))


class PerCommodityLightGBM:
    """One LightGBM per commodity (countries pooled), to compare with the global model."""

    name = "lightgbm_per_commodity"

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        self.params = params or {}

    def fit(self, X: pd.DataFrame, y: pd.Series) -> PerCommodityLightGBM:
        self.models_: dict[str, LightGBMModel] = {}
        for commodity, idx in X.groupby("commodity").groups.items():
            self.models_[str(commodity)] = LightGBMModel(self.params).fit(X.loc[idx], y.loc[idx])
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        out = np.full(len(X), np.nan)
        for commodity, model in self.models_.items():
            mask = (X["commodity"] == commodity).to_numpy()
            if mask.any():
                out[mask] = model.predict(X.loc[mask])
        return out

    def explain(self, X: pd.DataFrame) -> Contributions:
        names = model_columns()
        values = np.zeros((len(X), len(names)))
        base = np.zeros(len(X))
        for commodity, model in self.models_.items():
            mask = (X["commodity"] == commodity).to_numpy()
            if mask.any():
                c = model.explain(X.loc[mask])
                values[mask] = c.values
                base[mask] = c.base
        return Contributions(values, base, names)


def make_regressor(name: str, horizon: int, params: dict[str, Any] | None = None) -> Any:
    """Build a point model by name (``config.BACKTEST.models``)."""
    if name == "seasonal_naive":
        return SeasonalNaive(horizon)
    if name == "elastic_net":
        return ElasticNetModel()
    if name == "random_forest":
        return RandomForestModel()
    if name == "xgboost":
        return XGBoostModel()
    if name == "lightgbm":
        return LightGBMModel(params)
    if name == "lightgbm_per_commodity":
        return PerCommodityLightGBM(params)
    raise ValueError(f"unknown model {name!r}")
