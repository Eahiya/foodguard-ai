"""The feature list: one place for every feature's name, group, family and lag.

* **group** decides the publication lag (``config.PUBLICATION_LAG_MONTHS``): a feature
  for origin month *t* only uses source data dated *t − lag* or earlier.
* **family** is the human-readable driver family used to group SHAP values in the UI
  (PROMPT.md §5.5).

Feature names carry the actual months before the origin they use (``_l1`` = one month
before *t*), so they are generated from the configured lags rather than typed by hand.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from foodguard_ml import config

FAMILIES: tuple[str, ...] = (
    "Price momentum",
    "International prices",
    "Fuel",
    "Exchange rate",
    "Weather",
    "Conflict",
    "Seasonality",
    "Structural",
    "Data quality",
)


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    group: str  # key of config.PUBLICATION_LAG_MONTHS, or "structural" (annual)
    family: str
    description: str


def _lags(lags: Mapping[str, int] | None) -> dict[str, int]:
    merged = dict(config.PUBLICATION_LAG_MONTHS)
    if lags:
        merged.update(lags)
    return merged


def feature_specs(lags: Mapping[str, int] | None = None) -> list[FeatureSpec]:
    """All features, in the column order the builder produces."""
    lag = _lags(lags)
    specs: list[FeatureSpec] = []

    def add(name: str, group: str, family: str, description: str) -> None:
        specs.append(FeatureSpec(name, group, family, description))

    p = lag["price_history"]
    for k in (0, 1, 2, 3, 4, 5, 6, 12):
        add(f"logp_l{p + k}", "price_history", "Price momentum", f"Log price {p + k} months back")
    add("mom_3m", "price_history", "Price momentum", "Change in log price over 3 months")
    add("mom_6m", "price_history", "Price momentum", "Change in log price over 6 months")
    add("vol_6m", "price_history", "Price momentum", "Std of monthly log returns, last 6 months")
    add("dist_12m_max", "price_history", "Price momentum", "Log price minus its 12-month maximum")
    add("alps_now", "price_history", "Price momentum", "Current ALPS value (past-only trend fit)")

    add("month_sin", "seasonality", "Seasonality", "Calendar month, sine")
    add("month_cos", "seasonality", "Seasonality", "Calendar month, cosine")
    add("kharif_sowing", "seasonality", "Seasonality", "South Asia: Kharif sowing month (Jun–Jul)")
    add("kharif_harvest", "seasonality", "Seasonality", "South Asia: Kharif harvest (Sep–Oct)")
    add("rabi_sowing", "seasonality", "Seasonality", "South Asia: Rabi sowing month (Oct–Dec)")
    add("rabi_harvest", "seasonality", "Seasonality", "South Asia: Rabi harvest (Mar–Apr)")
    add("lean_season", "seasonality", "Seasonality", "Lean-season month (config table)")

    i = lag["international"]
    for k in range(3):
        add(
            f"intl_logp_l{i + k}",
            "international",
            "International prices",
            f"Log world price of this commodity (Pink Sheet), {i + k} months back",
        )
    add("intl_chg_3m", "international", "International prices", "3-month change, world price")

    f = lag["fuel"]
    for k in range(3):
        add(f"brent_log_l{f + k}", "fuel", "Fuel", f"Log Brent crude, {f + k} months back")
    add("brent_chg_3m", "fuel", "Fuel", "3-month change in log Brent crude")

    u = lag["fertiliser"]
    for k in range(3):
        add(
            f"urea_log_l{u + k}",
            "fertiliser",
            "International prices",
            f"Log urea price, {u + k} months back",
        )

    add("fx_chg_1m", "exchange_rate", "Exchange rate", "1-month change in log local/US$ rate")
    add("fx_chg_3m", "exchange_rate", "Exchange rate", "3-month change in log local/US$ rate")

    w = lag["weather"]
    for k in range(3):
        add(
            f"rain_anom_l{w + k}",
            "weather",
            "Weather",
            f"Rainfall anomaly (log ratio to earlier-years mean), {w + k} months back",
        )
    for k in range(3):
        add(
            f"temp_anom_l{w + k}",
            "weather",
            "Weather",
            f"Temperature anomaly (°C vs earlier-years mean), {w + k} months back",
        )

    c = lag["conflict"]
    add(f"conflict_events_l{c}", "conflict", "Conflict", f"log1p events, {c} months back")
    add(f"conflict_fatalities_l{c}", "conflict", "Conflict", f"log1p fatalities, {c} months back")
    add(
        "conflict_events_3m",
        "conflict",
        "Conflict",
        "log1p events over the last 3 available months",
    )
    add(
        "conflict_fatalities_3m",
        "conflict",
        "Conflict",
        "log1p fatalities over the last 3 available months",
    )

    add(
        "import_dependency",
        "structural",
        "Structural",
        f"Imports ÷ (production + imports − exports), year − {config.STRUCTURAL_YEAR_LAG}",
    )
    g = lag["fao_food_price_index"]
    add(
        f"ffpi_log_l{g}",
        "fao_food_price_index",
        "International prices",
        f"Log FAO Food Price Index, {g} months back",
    )

    add("n_markets_log", "data_quality", "Data quality", "log1p markets reporting this month")
    add("imputed_now", "data_quality", "Data quality", "1 if this month's price is forward-filled")
    return specs


def feature_names(lags: Mapping[str, int] | None = None) -> list[str]:
    return [s.name for s in feature_specs(lags)]


def feature_family(lags: Mapping[str, int] | None = None) -> dict[str, str]:
    """Feature name → driver family, for grouping SHAP values."""
    return {s.name: s.family for s in feature_specs(lags)}
