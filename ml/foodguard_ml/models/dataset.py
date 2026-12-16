"""Model-ready rows: features + targets for each series and origin month.

The regression target is the **change** in log price over the horizon,
``y_logp_h{h} − logp_l0``. Forecasts are turned back into prices with
``exp(logp_l0 + predicted change)``. Changes are close to stationary, so one pooled
model can serve every country and commodity.

``snaive_chg_h{h}`` is the seasonal-naive forecast of that change:
"same month last year, scaled by the recent trend", i.e.
``log p(t+h−12) + (log p(t) − log p(t−12)) − log p(t)``. It uses prices dated t or
earlier only (t+h−12 ≤ t−9), so it is a legitimate forecast, not a peek.
"""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.features import KEY_COLUMNS, feature_names

CATEGORICAL = ["iso3", "commodity"]
LABEL_COLUMNS = ["y_logp_h1", "y_logp_h3", "spike_3m", "alps", "alps_band", "band_max_3m"]


def target_change(df: pd.DataFrame, horizon: int) -> pd.Series:
    """The regression target: change in log price from t to t + horizon."""
    return df[f"y_logp_h{horizon}"] - df["logp_l0"]


def make_dataset(
    features: pd.DataFrame,
    labels: pd.DataFrame,
    qualified: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Join features and labels, add seasonal-naive forecasts and a ``period`` column.

    ``qualified`` (iso3, commodity) restricts the rows to series that pass the coverage
    rule. Rows keep NaN targets; each model step drops what it cannot use.
    """
    lab = labels.sort_values(["iso3", "commodity", "month"]).copy()
    by = lab.groupby(["iso3", "commodity"], sort=False)["logp"]
    for h in config.HORIZONS_MONTHS:
        lab[f"snaive_chg_h{h}"] = by.shift(12 - h) - by.shift(12)
    keep = ["iso3", "commodity", "month", *LABEL_COLUMNS]
    keep += [f"snaive_chg_h{h}" for h in config.HORIZONS_MONTHS]
    df = features.merge(lab[keep], on=KEY_COLUMNS, how="left")
    if qualified is not None:
        df = df.merge(qualified[["iso3", "commodity"]].drop_duplicates(), on=CATEGORICAL)
    df["period"] = pd.to_datetime(df["month"]).dt.to_period("M")
    return df.sort_values(["period", "iso3", "commodity"]).reset_index(drop=True)


def model_columns() -> list[str]:
    """Columns a model sees: the registered features plus country and commodity."""
    return [*feature_names(), *CATEGORICAL]


def data_hash(df: pd.DataFrame) -> str:
    """Stable SHA-256 of a table's content (saved with every run for reproducibility)."""
    cols = sorted(df.columns)
    hashed = pd.util.hash_pandas_object(df[cols], index=False).to_numpy()
    digest = hashlib.sha256(np.ascontiguousarray(hashed).tobytes())
    digest.update(",".join(cols).encode())
    return digest.hexdigest()
