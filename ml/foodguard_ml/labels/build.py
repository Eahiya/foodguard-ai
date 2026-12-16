"""Targets and labels per series and origin month (PROMPT.md §5.1).

For origin month *t* (one row per series and month on the complete grid):

* ``y_logp_h1``, ``y_logp_h3``: log price at t+1 and t+3. Only **observed** prices are
  targets; a forward-filled or missing month gives NaN (never impute targets).
* ``alps``, ``alps_band``: the ALPS indicator and band at *t* (see ``alps.py``).
* ``band_max_3m``: the highest band in t+1..t+3 among months with an ALPS value.
* ``spike_3m``: 1 if any of t+1..t+3 is Alert or Crisis; 0 if all three months have an
  ALPS value and none reaches Alert; NaN otherwise (not enough information yet).

Labels look into the future by definition. They are kept in their own table and are
never joined into the feature matrix except as the training target.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.labels.alps import alps_band, alps_indicator
from foodguard_ml.series import SERIES_KEYS, period_to_month, series_grid

LABEL_COLUMNS = [
    "iso3",
    "commodity",
    "month",
    "logp",
    "imputed",
    "y_logp_h1",
    "y_logp_h3",
    "alps",
    "alps_band",
    "band_max_3m",
    "spike_3m",
]


def _forward_window(values: pd.Series, horizon: int) -> pd.DataFrame:
    """Columns holding the values at t+1 .. t+horizon."""
    return pd.concat({k: values.shift(-k) for k in range(1, horizon + 1)}, axis=1)


def label_series(grid: pd.DataFrame, horizon: int = config.SPIKE_HORIZON_MONTHS) -> pd.DataFrame:
    """Labels for one series already on a complete monthly grid (sorted by period)."""
    out = grid[["iso3", "commodity", "period", "logp", "imputed"]].copy()
    obs = grid["logp_obs"].reset_index(drop=True)
    for h in config.HORIZONS_MONTHS:
        out[f"y_logp_h{h}"] = obs.shift(-h).to_numpy()
    _, alps = alps_indicator(obs.to_numpy(), grid["period"].dt.month.to_numpy())
    band = pd.Series(alps_band(alps))
    out["alps"] = alps
    out["alps_band"] = band.to_numpy()
    future = _forward_window(band, horizon)
    out["band_max_3m"] = future.max(axis=1, skipna=True).to_numpy()
    any_alert = (future >= 2).any(axis=1)
    complete = future.notna().all(axis=1)
    spike = np.where(any_alert, 1.0, np.where(complete, 0.0, np.nan))
    out["spike_3m"] = spike
    return out


def build_labels(panel: pd.DataFrame, currency: str | None = None) -> pd.DataFrame:
    """Labels for every series in the panel."""
    grid = series_grid(panel, currency)
    if grid.empty:
        return pd.DataFrame(columns=LABEL_COLUMNS)
    parts = [label_series(g.reset_index(drop=True)) for _, g in grid.groupby(SERIES_KEYS)]
    out = pd.concat(parts, ignore_index=True)
    out["month"] = period_to_month(out["period"])
    return out[LABEL_COLUMNS]
