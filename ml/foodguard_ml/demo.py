"""Demo Mode: a synthetic but realistic panel for offline use (PROMPT.md §4.8).

Generates 6 example countries × 4 commodities from January 2010 to the last complete
month, in the same four tables real harmonisation produces (see `schemas.py`).
Every row has ``source = "demo"`` and the UI shows a "synthetic data" banner.

How the series are built (all on a log scale, monthly):

* **Global drivers**: Brent follows a mean-reverting random walk with occasional shocks;
  urea and international grain/oil prices co-move with Brent plus their own noise. One
  shared global food-price episode is injected so cross-country spikes are correlated.
* **Exchange rates**: steady depreciation drift per country plus devaluation jumps.
* **Weather**: a monthly rainfall/temperature climatology per country with AR(1)
  anomalies and injected droughts, from 1991 (like the real fetch) so anomalies can be
  measured against earlier years only.
* **Conflict**: Poisson event counts whose rate rises during conflict episodes.
* **Local prices**: base level + inflation trend + lean-season seasonality + pass-through
  of international prices, FX, fuel, rainfall deficits and conflict, + AR(1) noise +
  2–3 local spike shocks per series. Some months are dropped to exercise the
  forward-fill and coverage logic.

The coefficients are illustrative, chosen so the data behave plausibly; they are not
estimates of any real market.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from foodguard_ml.config import (
    COMMODITIES,
    DEMO_COUNTRIES,
    HISTORY_START,
    MARKET_MONTHS,
    RANDOM_SEED,
    STRUCTURAL_YEAR_LAG,
    WEATHER_HISTORY_START,
)
from foodguard_ml.harmonise.units import standard_unit
from foodguard_ml.schemas import (
    COUNTRY_ANNUAL_COLUMNS,
    COUNTRY_DRIVER_COLUMNS,
    GLOBAL_DRIVER_COLUMNS,
    MARKET_COLUMNS,
    PANEL_COLUMNS,
)


@dataclass(frozen=True)
class _CountryProfile:
    currency: str
    fx_2010: float  # LCU per US$ in Jan 2010
    fx_drift: float  # yearly depreciation (log)
    devaluations: tuple[tuple[str, float], ...]  # (month, log jump)
    base_price: dict[str, float]  # 2010 local price per kg / L
    inflation: float  # yearly local food inflation (log), before drivers
    rain_peak_months: tuple[int, ...]  # wet-season months
    lean_months: tuple[int, ...]  # months when prices tend to peak
    temp_mean: float
    conflict_rate: float  # baseline monthly events
    conflict_episodes: tuple[tuple[str, str, float], ...]  # (start, end, multiplier)
    import_share: dict[str, float]  # typical import dependency


_PROFILES: dict[str, _CountryProfile] = {
    "IND": _CountryProfile(
        "INR",
        45.0,
        0.035,
        (("2013-08", 0.08),),
        {"rice": 28, "wheat": 20, "maize": 16, "vegetable_oil": 95},
        0.045,
        (6, 7, 8, 9),
        (7, 8, 9),
        25.5,
        40,
        (("2016-01", "2016-08", 1.6),),
        {"rice": 0.0, "wheat": 0.02, "maize": 0.01, "vegetable_oil": 0.6},
    ),
    "BGD": _CountryProfile(
        "BDT",
        69.0,
        0.025,
        (("2022-06", 0.12),),
        {"rice": 32, "wheat": 28, "maize": 22, "vegetable_oil": 95},
        0.05,
        (6, 7, 8, 9),
        (9, 10, 3),
        26.0,
        25,
        (("2013-10", "2014-02", 2.5),),
        {"rice": 0.05, "wheat": 0.85, "maize": 0.4, "vegetable_oil": 0.9},
    ),
    "PAK": _CountryProfile(
        "PKR",
        85.0,
        0.06,
        (("2019-01", 0.15), ("2023-01", 0.25)),
        {"rice": 55, "wheat": 30, "maize": 25, "vegetable_oil": 140},
        0.06,
        (7, 8),
        (3, 4, 10),
        24.0,
        60,
        (("2013-01", "2014-12", 1.8), ("2023-03", "2023-10", 1.5)),
        {"rice": 0.0, "wheat": 0.1, "maize": 0.02, "vegetable_oil": 0.85},
    ),
    "KEN": _CountryProfile(
        "KES",
        78.0,
        0.03,
        (("2023-03", 0.15),),
        {"rice": 110, "wheat": 60, "maize": 30, "vegetable_oil": 180},
        0.05,
        (3, 4, 5, 10, 11),
        (5, 6, 7),
        19.0,
        30,
        (("2017-07", "2017-11", 2.0),),
        {"rice": 0.85, "wheat": 0.75, "maize": 0.2, "vegetable_oil": 0.9},
    ),
    "ETH": _CountryProfile(
        "ETB",
        13.0,
        0.11,
        (("2017-10", 0.14), ("2024-07", 0.55)),
        {"rice": 30, "wheat": 8, "maize": 5, "vegetable_oil": 35},
        0.09,
        (6, 7, 8, 9),
        (6, 7, 8),
        22.0,
        15,
        (("2020-11", "2022-11", 3.5),),
        {"rice": 0.9, "wheat": 0.3, "maize": 0.02, "vegetable_oil": 0.85},
    ),
    "NGA": _CountryProfile(
        "NGN",
        150.0,
        0.09,
        (("2016-06", 0.4), ("2023-06", 0.45), ("2024-01", 0.3)),
        {"rice": 180, "wheat": 120, "maize": 60, "vegetable_oil": 300},
        0.1,
        (5, 6, 7, 8, 9),
        (6, 7, 8),
        27.0,
        120,
        (("2014-01", "2015-06", 1.8), ("2021-01", "2022-12", 1.5)),
        {"rice": 0.25, "wheat": 0.98, "maize": 0.05, "vegetable_oil": 0.4},
    ),
}

# How strongly each local price responds to drivers (log-elasticities, illustrative).
_PASS_THROUGH = {
    #               intl  fx    fuel  rain  conflict
    "rice": (0.35, 0.30, 0.08, 0.06, 0.02),
    "wheat": (0.55, 0.45, 0.08, 0.03, 0.02),
    "maize": (0.25, 0.20, 0.06, 0.10, 0.03),
    "vegetable_oil": (0.65, 0.55, 0.10, 0.01, 0.02),
}
_INTL_SERIES = {
    "rice": "intl_rice",
    "wheat": "intl_wheat",
    "maize": "intl_maize",
    "vegetable_oil": "intl_palm_oil",
}


def default_end_month(today: pd.Timestamp | None = None) -> str:
    """The last complete month as 'YYYY-MM'."""
    today = today or pd.Timestamp.today()
    return (today.to_period("M") - 1).strftime("%Y-%m")


def _months(start: str, end: str) -> pd.DatetimeIndex:
    return pd.period_range(start, end, freq="M").to_timestamp() + pd.Timedelta(days=14)


def _ar1(rng: np.random.Generator, n: int, phi: float, sigma: float) -> np.ndarray:
    out = np.zeros(n)
    eps = rng.normal(0, sigma, n)
    for t in range(1, n):
        out[t] = phi * out[t - 1] + eps[t]
    return out


def _random_start(rng: np.random.Generator, months: pd.DatetimeIndex, head: int, tail: int) -> str:
    """A random 'YYYY-MM' that leaves room before and after a shock (any history length)."""
    n = len(months)
    lo, hi = min(head, n // 3), max(min(head, n // 3) + 1, n - min(tail, n // 3))
    return str(months[int(rng.integers(lo, hi))].strftime("%Y-%m"))


def _bump(
    months: pd.DatetimeIndex, start: str, rise: int, height: float, decay: float
) -> np.ndarray:
    """A shock that rises over `rise` months to `height` then decays geometrically."""
    target = pd.Period(start, "M").to_timestamp() + pd.Timedelta(days=14)
    idx = int(months.searchsorted(target))
    out = np.zeros(len(months))
    for k in range(idx, len(months)):
        step = k - idx
        out[k] = height * (step + 1) / rise if step < rise else height * decay ** (step - rise + 1)
    return out


def _global_drivers(rng: np.random.Generator, months: pd.DatetimeIndex) -> pd.DataFrame:
    n = len(months)
    log_brent = np.zeros(n)
    log_brent[0] = np.log(78)
    shocks = rng.normal(0, 0.07, n) + np.where(rng.random(n) < 0.03, rng.normal(0, 0.25, n), 0)
    for t in range(1, n):
        log_brent[t] = log_brent[t - 1] + 0.06 * (np.log(75) - log_brent[t - 1]) + shocks[t]
    global_food = _bump(months, "2022-02", 3, 0.35, 0.93) + _bump(months, "2011-01", 2, 0.15, 0.9)
    brent_dev = log_brent - np.log(75)

    def intl(base: float, beta: float, sd: float) -> np.ndarray:
        return np.exp(np.log(base) + beta * brent_dev + global_food + _ar1(rng, n, 0.9, sd))

    ffpi = 100 * np.exp(0.3 * brent_dev + global_food + _ar1(rng, n, 0.92, 0.015))
    return pd.DataFrame(
        {
            "month": months,
            "brent": np.exp(log_brent),
            "urea": np.exp(
                np.log(300) + 0.8 * brent_dev + 1.2 * global_food + _ar1(rng, n, 0.9, 0.05)
            ),
            "intl_rice": intl(450, 0.25, 0.03),
            "intl_wheat": intl(240, 0.35, 0.04),
            "intl_maize": intl(200, 0.4, 0.04),
            "intl_palm_oil": intl(800, 0.6, 0.05),
            "intl_soybean_oil": intl(1000, 0.5, 0.045),
            "ffpi": ffpi,
            "source": "demo",
        }
    )[GLOBAL_DRIVER_COLUMNS]


def _weather(
    rng: np.random.Generator,
    months: pd.DatetimeIndex,
    prof: _CountryProfile,
    years_since_2010: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Monthly rainfall (mm) and temperature (°C): climatology + AR(1) anomalies + 2 droughts."""
    n = len(months)
    years = np.arange(n) / 12 if years_since_2010 is None else years_since_2010
    month_of_year = months.month.to_numpy()
    wet = np.isin(month_of_year, prof.rain_peak_months)
    clim_precip = np.where(wet, 180.0, 25.0)
    precip_anom = _ar1(rng, n, 0.5, 0.35)
    # Two droughts per country at seeded random times.
    for _ in range(2):
        precip_anom -= _bump(months, _random_start(rng, months, 24, 12), 2, 0.9, 0.6)
    precip = clim_precip * np.exp(precip_anom - 0.06)
    temp = (
        prof.temp_mean + 4 * np.cos(2 * np.pi * (month_of_year - 5) / 12) + _ar1(rng, n, 0.6, 0.5)
    )
    temp += 0.02 * years - 0.8 * np.minimum(precip_anom, 0)  # dry spells run hotter
    return precip, temp


def _weather_history(seed: int, index: int, iso3: str, prof: _CountryProfile) -> pd.DataFrame:
    """Weather only, from WEATHER_HISTORY_START to the month before the price history.

    Real weather is fetched from 1991 so the feature builder can form anomalies against
    earlier years only; the demo mirrors that. Uses its own random stream so the 2010+
    tables do not change when this is added. FX and conflict are left empty here.
    """
    start = pd.Period(HISTORY_START, freq="M")
    months = _months(WEATHER_HISTORY_START, str(start - 1))
    rng = np.random.default_rng([seed, index, 1991])
    years = (np.arange(len(months)) - len(months)) / 12
    precip, temp = _weather(rng, months, prof, years)
    return pd.DataFrame(
        {
            "iso3": iso3,
            "month": months,
            "fx_implied": np.nan,
            "precip_mm": precip,
            "temp_c": temp,
            "weather_source": "demo",
            "conflict_events": np.nan,
            "conflict_fatalities": np.nan,
            "conflict_source": "",
        }
    )[COUNTRY_DRIVER_COLUMNS]


def _country_drivers(
    rng: np.random.Generator, months: pd.DatetimeIndex, iso3: str, prof: _CountryProfile
) -> pd.DataFrame:
    n = len(months)
    years = np.arange(n) / 12
    log_fx = np.log(prof.fx_2010) + prof.fx_drift * years + _ar1(rng, n, 0.95, 0.008)
    for start, jump in prof.devaluations:
        log_fx += _bump(months, start, 1, jump, 1.0)

    precip, temp = _weather(rng, months, prof)

    rate = np.full(n, prof.conflict_rate, dtype=float)
    for start, end, mult in prof.conflict_episodes:
        mask = (months >= pd.Timestamp(start)) & (
            months <= pd.Timestamp(end) + pd.Timedelta(days=27)
        )
        rate[mask] *= mult
    events = rng.poisson(rate)
    fatalities = rng.poisson(events * rng.gamma(2.0, 0.6, n))

    return pd.DataFrame(
        {
            "iso3": iso3,
            "month": months,
            "fx_implied": np.exp(log_fx),
            "precip_mm": precip,
            "temp_c": temp,
            "weather_source": "demo",
            "conflict_events": events,
            "conflict_fatalities": fatalities,
            "conflict_source": "demo",
        }
    )[COUNTRY_DRIVER_COLUMNS]


def _price_series(
    rng: np.random.Generator,
    months: pd.DatetimeIndex,
    commodity: str,
    prof: _CountryProfile,
    glob: pd.DataFrame,
    country: pd.DataFrame,
) -> np.ndarray:
    n = len(months)
    b_intl, b_fx, b_fuel, b_rain, b_conf = _PASS_THROUGH[commodity]
    imp = prof.import_share[commodity]
    intl = np.log(glob[_INTL_SERIES[commodity]].to_numpy())
    fuel = np.log(glob["brent"].to_numpy())
    fx = np.log(country["fx_implied"].to_numpy())
    rain_z = np.log(
        country["precip_mm"].to_numpy()
        / np.where(np.isin(months.month, prof.rain_peak_months), 180.0, 25.0)
    )
    rain_deficit3 = (
        -pd.Series(rain_z).rolling(3, min_periods=1).mean().shift(1).fillna(0).to_numpy()
    )
    conflict = np.log1p(country["conflict_events"].to_numpy())

    lag1 = np.r_[intl[0], intl[:-1]]
    fuel1 = np.r_[fuel[0], fuel[:-1]]
    season = 0.06 * np.isin(months.month, prof.lean_months) + 0.015 * np.sin(
        2 * np.pi * months.month.to_numpy() / 12
    )
    # Exposure to world prices and FX grows with import dependency.
    exposure = 0.4 + 0.6 * imp
    log_p = (
        np.log(prof.base_price[commodity])
        + prof.inflation * np.arange(n) / 12
        + season
        + exposure * b_intl * (lag1 - lag1[0])
        + exposure * b_fx * (fx - fx[0])
        + b_fuel * (fuel1 - fuel1[0])
        + b_rain * np.clip(rain_deficit3, 0, None) * (1 - imp)
        + b_conf * (conflict - conflict.mean())
        + _ar1(rng, n, 0.8, 0.025)
    )
    for _ in range(int(rng.integers(2, 4))):  # local spike shocks
        start = _random_start(rng, months, 18, 6)
        log_p += _bump(months, start, int(rng.integers(1, 4)), float(rng.uniform(0.12, 0.35)), 0.8)
    return np.exp(log_p)


def generate_demo(end_month: str | None = None, seed: int = RANDOM_SEED) -> dict[str, pd.DataFrame]:
    """Build the synthetic tables.

    Returns ``panel``, ``global_drivers``, ``country_drivers`` and ``country_annual``.

    Deterministic for a given ``seed`` and ``end_month``.
    """
    rng = np.random.default_rng(seed)
    months = _months(HISTORY_START, end_month or default_end_month())
    if len(months) < 12:
        raise ValueError("Demo Mode needs at least 12 months of history")
    glob = _global_drivers(rng, months)

    panels, drivers, annual = [], [], []
    for index, c in enumerate(DEMO_COUNTRIES):
        prof = _PROFILES[c.iso3]
        country = _country_drivers(rng, months, c.iso3, prof)
        drivers.append(_weather_history(seed, index, c.iso3, prof))
        drivers.append(country)
        for commodity in COMMODITIES:
            price = _price_series(rng, months, commodity, prof, glob, country)
            df = pd.DataFrame(
                {
                    "iso3": c.iso3,
                    "commodity": commodity,
                    "month": months,
                    "price_local": price,
                    "price_usd": price / country["fx_implied"].to_numpy(),
                    "currency": prof.currency,
                    "unit": standard_unit(commodity),
                    "pricetype": "Retail",
                    "source_commodity": f"{commodity.replace('_', ' ').title()} (demo)",
                    "n_markets": rng.poisson(12, len(months)).clip(1),
                    "imputed": False,
                    "source": "demo",
                }
            )
            # Drop ~3% of months (never the first or last) to mimic reporting gaps.
            drop = rng.random(len(df)) < 0.03
            drop[[0, -1]] = False
            panels.append(df.loc[~drop])

            prod = {"rice": 1.0e6, "wheat": 8.0e5, "maize": 1.2e6, "vegetable_oil": 1.5e5}[
                commodity
            ]
            # Annual data starts early enough for the structural lag (origin year − 2).
            for year in range(months[0].year - STRUCTURAL_YEAR_LAG, months[-1].year):
                p = prod * rng.uniform(0.9, 1.1) * (1 - prof.import_share[commodity])
                imports = prod * prof.import_share[commodity] * rng.uniform(0.85, 1.15)
                exports = 0.02 * p
                annual.append(
                    {
                        "iso3": c.iso3,
                        "commodity": commodity,
                        "year": year,
                        "production": p,
                        "imports": imports,
                        "exports": exports,
                        "import_dependency": imports / (p + imports - exports),
                        "source": "demo",
                    }
                )

    return {
        "panel": pd.concat(panels, ignore_index=True)[PANEL_COLUMNS],
        "global_drivers": glob,
        "country_drivers": pd.concat(drivers, ignore_index=True),
        "country_annual": pd.DataFrame(annual)[COUNTRY_ANNUAL_COLUMNS],
    }


# Fixed log-price offsets of the five demo markets around the national median. The middle
# market sits on the median and the others never cross it, so the median of the five
# markets is exactly the national (panel) price every month.
_MARKET_OFFSETS = np.array([-0.12, -0.05, 0.0, 0.06, 0.14])
_MARKET_NOISE = 0.02


def demo_markets(
    panel: pd.DataFrame, months: int = MARKET_MONTHS, seed: int = RANDOM_SEED
) -> pd.DataFrame:
    """Synthetic market-level prices consistent with a Demo Mode panel.

    Five markets per country, named "Demo market 1–5" with no coordinates, so they can't
    be mistaken for real places. Uses its own random stream: the panel is unchanged.
    """
    rng = np.random.default_rng(seed + 7919)
    frames = []
    observed = panel.loc[~panel["imputed"]] if "imputed" in panel else panel
    for (iso3, commodity), g in observed.groupby(["iso3", "commodity"], sort=True):
        g = g.sort_values("month").tail(months)
        order = rng.permutation(len(_MARKET_OFFSETS))  # which market is cheapest varies
        for slot, offset in enumerate(_MARKET_OFFSETS):
            noise = (
                np.zeros(len(g))
                if offset == 0
                else rng.uniform(-_MARKET_NOISE, _MARKET_NOISE, len(g))
            )
            factor = np.exp(offset + noise)
            frames.append(
                pd.DataFrame(
                    {
                        "iso3": iso3,
                        "commodity": commodity,
                        "admin1": "Demo region",
                        "market": f"Demo market {order[slot] + 1}",
                        "lat": np.nan,
                        "lon": np.nan,
                        "month": g["month"].to_numpy(),
                        "price_local": g["price_local"].to_numpy() * factor,
                        "price_usd": g["price_usd"].to_numpy() * factor,
                        "currency": g["currency"].to_numpy(),
                        "unit": g["unit"].to_numpy(),
                        "pricetype": g["pricetype"].to_numpy(),
                        "source_commodity": g["source_commodity"].to_numpy(),
                    }
                )
            )
    return pd.concat(frames, ignore_index=True)[MARKET_COLUMNS]
