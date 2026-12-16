"""Put each price series on a complete monthly grid.

Features and labels both need "k months ago" to mean exactly k rows back, so every
series (country × commodity) is reindexed to every month between its first and last
observation. Months the panel left out (gaps longer than the forward-fill limit) become
rows with no price.

Two price columns are kept apart:

* ``logp``: log price including forward-filled (imputed) months, for *features*;
* ``logp_obs``: log price of really observed months only, for *labels and targets*
  (PROMPT.md §4.9: never impute targets).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from foodguard_ml import config

SERIES_KEYS = ["iso3", "commodity"]
GRID_COLUMNS = ["iso3", "commodity", "period", "logp", "logp_obs", "imputed", "n_markets"]


def to_period(months: pd.Series) -> pd.Series:
    """Mid-month timestamps (or any dates) to monthly periods."""
    return pd.to_datetime(months).dt.to_period("M")


def period_to_month(periods: pd.Series) -> pd.Series:
    """Monthly periods back to the panel's mid-month timestamps."""
    start: pd.Series = periods.dt.start_time
    return start + pd.Timedelta(days=14)


def price_column(currency: str | None = None) -> str:
    """Panel column the models use: local currency by default, or USD."""
    currency = (currency or config.PRICE_CURRENCY).lower()
    if currency not in {"local", "usd"}:
        raise ValueError(f"price currency must be 'local' or 'usd', not {currency!r}")
    return f"price_{currency}"


def series_grid(panel: pd.DataFrame, currency: str | None = None) -> pd.DataFrame:
    """One row per series and month, first to last observation, no months missing."""
    col = price_column(currency)
    frames = []
    for (iso3, commodity), g in panel.groupby(SERIES_KEYS, sort=True):
        g = g.assign(period=to_period(g["month"])).set_index("period").sort_index()
        full = pd.period_range(g.index.min(), g.index.max(), freq="M", name="period")
        r = g.reindex(full)
        price = pd.to_numeric(r[col], errors="coerce").where(lambda x: x > 0)
        imputed = r["imputed"].astype("boolean").fillna(False).astype(bool)
        logp = np.log(price)
        frames.append(
            pd.DataFrame(
                {
                    "iso3": iso3,
                    "commodity": commodity,
                    "period": full,
                    "logp": logp.to_numpy(),
                    "logp_obs": logp.where(~imputed).to_numpy(),
                    "imputed": imputed.to_numpy(),
                    "n_markets": pd.to_numeric(r["n_markets"], errors="coerce").to_numpy(),
                }
            )
        )
    if not frames:
        return pd.DataFrame(columns=GRID_COLUMNS)
    return pd.concat(frames, ignore_index=True)[GRID_COLUMNS]
