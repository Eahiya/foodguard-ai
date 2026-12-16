"""Leakage-safe features as of each origin month (PROMPT.md §5.3).

How leakage is ruled out by construction:

1. Every source is put on a complete monthly grid, so ``shift(k)`` means k months.
2. Each feature group's source series is first shifted by that group's publication lag
   (``config.PUBLICATION_LAG_MONTHS``). After that shift, the value on row *t* is the
   value dated *t − lag*.
3. Only backward-looking operations follow: more shifts, trailing rolling windows and
   expanding means over *earlier* rows.
4. Annual data (FAOSTAT) for an origin in year *Y* comes from year *Y − 2* or earlier
   (``config.STRUCTURAL_YEAR_LAG``).
5. Weather anomalies use a climatology of the same calendar month in *earlier years only*.

``tests/test_leakage.py`` checks all of this: it changes every source after a cut-off
and asserts that features at or before the cut-off stay identical.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.features.registry import _lags, feature_names
from foodguard_ml.labels.alps import alps_indicator
from foodguard_ml.series import SERIES_KEYS, period_to_month, series_grid, to_period

KEY_COLUMNS = ["iso3", "commodity", "month"]


def _full_grid(df: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    """Reindex to every month from first to last (per ``by`` group), sorted."""
    df = df.assign(period=to_period(df["month"])).drop(columns="month")
    if df.empty:
        return df
    if not by:
        df = df.groupby("period", as_index=True).first()
        full = pd.period_range(df.index.min(), df.index.max(), freq="M", name="period")
        return df.reindex(full).reset_index()
    parts = []
    for key, g in df.groupby(by, sort=True):
        g = g.groupby("period").first()
        full = pd.period_range(g.index.min(), g.index.max(), freq="M", name="period")
        r = g.reindex(full).drop(columns=by, errors="ignore").reset_index()
        values = key if isinstance(key, tuple) else (key,)
        for col, val in zip(by, values, strict=True):
            r[col] = cast(Any, val)
        parts.append(r)
    return pd.concat(parts, ignore_index=True)


def _log(s: pd.Series) -> pd.Series:
    x = pd.to_numeric(s, errors="coerce")
    return np.log(x.where(x > 0))


# ----------------------------------------------------------------------- price series
def _price_features(grid: pd.DataFrame, lag: dict[str, int]) -> pd.DataFrame:
    p_lag = lag["price_history"]
    out = grid[["iso3", "commodity", "period"]].copy()
    by = grid.groupby(SERIES_KEYS, sort=False)
    p = by["logp"].shift(p_lag)
    pg = p.groupby([grid["iso3"], grid["commodity"]], sort=False)
    for k in (0, 1, 2, 3, 4, 5, 6, 12):
        out[f"logp_l{p_lag + k}"] = p if k == 0 else pg.shift(k)
    out["mom_3m"] = p - pg.shift(3)
    out["mom_6m"] = p - pg.shift(6)
    ret = p - pg.shift(1)
    out["vol_6m"] = ret.groupby([grid["iso3"], grid["commodity"]], sort=False).transform(
        lambda r: r.rolling(6, min_periods=4).std()
    )
    out["dist_12m_max"] = p - pg.transform(lambda s: s.rolling(12, min_periods=6).max())

    alps = pd.Series(np.nan, index=grid.index)
    for _, g in grid.groupby(SERIES_KEYS, sort=False):
        _, a = alps_indicator(g["logp_obs"].to_numpy(), g["period"].dt.month.to_numpy())
        alps.loc[g.index] = a
    out["alps_now"] = alps.groupby([grid["iso3"], grid["commodity"]], sort=False).shift(p_lag)

    dq = lag["data_quality"]
    n_markets = by["n_markets"].shift(dq)
    out["n_markets_log"] = np.log1p(pd.to_numeric(n_markets, errors="coerce"))
    out["imputed_now"] = by["imputed"].shift(dq).astype(float)
    return out


# ----------------------------------------------------------------------- calendar
def _season_features(keys: pd.DataFrame) -> pd.DataFrame:
    month = keys["period"].dt.month
    south_asia = keys["iso3"].isin(config.SOUTH_ASIA)
    out = pd.DataFrame(index=keys.index)
    out["month_sin"] = np.sin(2 * np.pi * month / 12)
    out["month_cos"] = np.cos(2 * np.pi * month / 12)
    for name, months in (
        ("kharif_sowing", config.KHARIF_SOWING_MONTHS),
        ("kharif_harvest", config.KHARIF_HARVEST_MONTHS),
        ("rabi_sowing", config.RABI_SOWING_MONTHS),
        ("rabi_harvest", config.RABI_HARVEST_MONTHS),
    ):
        out[name] = (south_asia & month.isin(months)).astype(float)
    lean = [
        month_ in config.LEAN_SEASON_MONTHS.get(iso3, ())
        for iso3, month_ in zip(keys["iso3"], month, strict=True)
    ]
    out["lean_season"] = np.asarray(lean, dtype=float)
    return out


# ----------------------------------------------------------------------- global drivers
def _lagged_block(s: pd.Series, lag: int, prefix: str, n: int = 3) -> dict[str, pd.Series]:
    """``prefix_l{lag+k}`` for k in 0..n-1 from a series on a complete grid."""
    eff = s.shift(lag)
    return {f"{prefix}_l{lag + k}": eff.shift(k) for k in range(n)}


def _global_features(glob: pd.DataFrame, lag: dict[str, int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(features shared by all series, per-commodity international price features)."""
    g = _full_grid(glob)
    shared = pd.DataFrame({"period": g["period"]})
    brent = _log(g["brent"])
    shared = shared.assign(**_lagged_block(brent, lag["fuel"], "brent_log"))
    shared["brent_chg_3m"] = brent.shift(lag["fuel"]) - brent.shift(lag["fuel"] + 3)
    shared = shared.assign(**_lagged_block(_log(g["urea"]), lag["fertiliser"], "urea_log"))
    ffpi_lag = lag["fao_food_price_index"]
    shared[f"ffpi_log_l{ffpi_lag}"] = _log(g["ffpi"]).shift(ffpi_lag)

    i = lag["international"]
    intl_parts = []
    for commodity, column in config.INTL_SERIES.items():
        x = _log(g[column]) if column in g else pd.Series(np.nan, index=g.index)
        part = pd.DataFrame({"period": g["period"], "commodity": commodity})
        part = part.assign(**_lagged_block(x, i, "intl_logp"))
        part["intl_chg_3m"] = x.shift(i) - x.shift(i + 3)
        intl_parts.append(part)
    return shared, pd.concat(intl_parts, ignore_index=True)


# ----------------------------------------------------------------------- country drivers
def _climatology(values: pd.Series, period: pd.Series, iso3: pd.Series) -> pd.Series:
    """Mean of the same calendar month in earlier years only (expanding), per country."""
    df = pd.DataFrame({"v": values, "iso3": iso3, "cal": period.dt.month, "year": period.dt.year})
    df = df.sort_values(["iso3", "cal", "year"])
    clim = df.groupby(["iso3", "cal"], sort=False)["v"].transform(
        lambda s: s.shift(1).expanding(min_periods=config.CLIMATE_MIN_YEARS).mean()
    )
    return clim.reindex(values.index)


def _country_features(drivers: pd.DataFrame, lag: dict[str, int]) -> pd.DataFrame:
    d = _full_grid(drivers, by=["iso3"])
    by_country = d["iso3"]
    out = d[["iso3", "period"]].copy()

    def shift(s: pd.Series, k: int) -> pd.Series:
        return s.groupby(by_country, sort=False).shift(k)

    fx = _log(d["fx_implied"])
    fx_eff = shift(fx, lag["exchange_rate"])
    out["fx_chg_1m"] = fx_eff - shift(fx_eff, 1)
    out["fx_chg_3m"] = fx_eff - shift(fx_eff, 3)

    precip = pd.to_numeric(d["precip_mm"], errors="coerce")
    temp = pd.to_numeric(d["temp_c"], errors="coerce")
    rain_clim = _climatology(precip, d["period"], by_country)
    rain_anom = pd.Series(np.log((precip + 1) / (rain_clim + 1)), index=d.index)
    temp_anom = temp - _climatology(temp, d["period"], by_country)
    w = lag["weather"]
    for name, series in (("rain_anom", rain_anom), ("temp_anom", temp_anom)):
        eff = shift(series, w)
        for k in range(3):
            out[f"{name}_l{w + k}"] = shift(eff, k)

    c = lag["conflict"]
    for name in ("events", "fatalities"):
        raw = pd.to_numeric(d[f"conflict_{name}"], errors="coerce")
        eff = shift(raw, c)
        out[f"conflict_{name}_l{c}"] = np.log1p(eff)
        total = eff.groupby(by_country, sort=False).transform(
            lambda s: s.rolling(3, min_periods=3).sum()
        )
        out[f"conflict_{name}_3m"] = np.log1p(total)
    return out


# ----------------------------------------------------------------------- annual
def _structural_features(keys: pd.DataFrame, annual: pd.DataFrame) -> pd.Series:
    """Latest import dependency from year ≤ origin year − STRUCTURAL_YEAR_LAG (≤ 3 yrs old)."""
    left = keys[["iso3", "commodity"]].copy()
    left["year"] = keys["period"].dt.year.astype("int64") - config.STRUCTURAL_YEAR_LAG
    left["_row"] = np.arange(len(left))
    right = annual[["iso3", "commodity", "year", "import_dependency"]].dropna()
    right = right.assign(year=right["year"].astype("int64"))
    if right.empty:
        return pd.Series(np.nan, index=keys.index)
    merged = pd.merge_asof(
        left.sort_values("year"),
        right.sort_values("year"),
        on="year",
        by=["iso3", "commodity"],
        direction="backward",
        tolerance=3,
    ).sort_values("_row")
    return pd.Series(merged["import_dependency"].to_numpy(), index=keys.index)


# ----------------------------------------------------------------------- assemble
def build_features(
    panel: pd.DataFrame,
    global_drivers: pd.DataFrame,
    country_drivers: pd.DataFrame,
    country_annual: pd.DataFrame,
    currency: str | None = None,
    lags: Mapping[str, int] | None = None,
) -> pd.DataFrame:
    """One row per series and origin month that has a price (observed or forward-filled).

    Columns: ``iso3``, ``commodity``, ``month`` and then :func:`feature_names` in order.
    """
    lag = _lags(lags)
    names = feature_names(lags)
    grid = series_grid(panel, currency)
    if grid.empty:
        return pd.DataFrame(columns=KEY_COLUMNS + names)

    out = _price_features(grid, lag)
    out = pd.concat([out, _season_features(out)], axis=1)

    shared, intl = _global_features(global_drivers, lag)
    out = out.merge(shared, on="period", how="left")
    out = out.merge(intl, on=["commodity", "period"], how="left")
    if not country_drivers.empty:
        out = out.merge(_country_features(country_drivers, lag), on=["iso3", "period"], how="left")
    out["import_dependency"] = _structural_features(out, country_annual)

    keep = grid["logp"].notna().to_numpy()
    out = out.loc[keep].reset_index(drop=True)
    out["month"] = period_to_month(out["period"])
    out = out.reindex(columns=KEY_COLUMNS + names)
    out[names] = out[names].astype(float)
    return out
