"""Market-level WFP observations -> monthly country × commodity panel (PROMPT.md §4.9).

Steps:

1. **Map commodities** with ``reference/commodity_map.csv``; unmapped names are dropped
   (they are other foods) and counted.
2. **Convert units** to price per kg (per litre for oil); unconvertible units are dropped
   and logged.
3. **Choose one series** per country × commodity: the (original commodity name,
   price type) pair with the most months of data; Retail wins ties. Different products
   (e.g. wheat grain vs wheat flour) are never mixed in one series. Choices are recorded.
4. **Aggregate** to the national median per month, keeping the number of markets.
5. **Fill gaps**: forward-fill at most ``COVERAGE.max_ffill_months`` months and flag
   those rows ``imputed``. Longer gaps stay missing. Targets are never built from
   imputed rows (enforced by the label builder).
6. **Coverage**: a series qualifies with ≥ 60 months of history and ≤ 20% missing.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pandas as pd

from foodguard_ml import reference
from foodguard_ml.config import COVERAGE, MARKET_MONTHS, CoverageRule
from foodguard_ml.harmonise.units import price_per_standard_unit, standard_unit
from foodguard_ml.schemas import MARKET_COLUMNS, PANEL_COLUMNS, mid_month

logger = logging.getLogger(__name__)

SERIES_KEYS = ["iso3", "commodity"]
COVERAGE_COLUMNS = [
    "iso3",
    "commodity",
    "source_commodity",
    "pricetype",
    "first_month",
    "last_month",
    "span_months",
    "observed_months",
    "missing_share",
    "qualifies",
]


@dataclass
class HarmonisedPrices:
    """Outputs of harmonising one set of observations."""

    panel: pd.DataFrame  # PANEL_COLUMNS, gaps filled, all series (qualifying or not)
    coverage: pd.DataFrame  # COVERAGE_COLUMNS, one row per chosen series
    choices: pd.DataFrame  # every candidate series with its month count and whether chosen
    dropped: dict[str, int]  # rows dropped per reason
    markets: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=MARKET_COLUMNS))


def map_commodities(obs: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Attach the canonical commodity; drop rows for foods we do not model."""
    table = reference.commodity_map()
    lookup = dict(zip(table["wfp_commodity"].str.lower(), table["canonical"], strict=True))
    out = obs.assign(
        source_commodity=obs["commodity"],
        commodity=obs["commodity"].str.strip().str.lower().map(lookup),
    )
    kept = out.dropna(subset=["commodity"])
    return kept, len(out) - len(kept)


def standardise_units(obs: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Convert local and USD prices to per-kg / per-litre; drop unconvertible units."""
    factor = [
        price_per_standard_unit(1.0, u, c)
        for u, c in zip(obs["unit"], obs["commodity"], strict=True)
    ]
    out = obs.assign(_per_unit=pd.Series(factor, index=obs.index, dtype="float64"))
    bad = out["_per_unit"].isna()
    if bad.any():
        counts = out.loc[bad].groupby(["commodity", "unit"]).size()
        logger.info("Dropping unconvertible units:\n%s", counts.to_string())
    out = out.loc[~bad].copy()
    out["price_std"] = out["price"] * out["_per_unit"]
    out["usd_std"] = out["usdprice"] * out["_per_unit"]
    return out.drop(columns="_per_unit"), int(bad.sum())


def choose_series(obs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep one (source_commodity, pricetype) per country × commodity: the longest one."""
    obs = obs.assign(month=mid_month(obs["date"]).to_numpy())
    cand = (
        obs.groupby([*SERIES_KEYS, "source_commodity", "pricetype"])["month"]
        .nunique()
        .rename("months")
        .reset_index()
    )
    cand["_retail"] = (cand["pricetype"] == "Retail").astype(int)
    cand = cand.sort_values(
        [*SERIES_KEYS, "months", "_retail"], ascending=[True, True, False, False]
    )
    best = cand.groupby(SERIES_KEYS).head(1)
    cand["chosen"] = cand.index.isin(best.index)
    chosen = obs.merge(
        best[[*SERIES_KEYS, "source_commodity", "pricetype"]],
        on=[*SERIES_KEYS, "source_commodity", "pricetype"],
    )
    return chosen, cand.drop(columns="_retail").reset_index(drop=True)


def monthly_median(obs: pd.DataFrame, source: str) -> pd.DataFrame:
    """National median per month, with the number of reporting markets."""
    grouped = obs.groupby([*SERIES_KEYS, "month"])
    out = grouped.agg(
        price_local=("price_std", "median"),
        price_usd=("usd_std", "median"),
        n_markets=("market", "nunique"),
        currency=("currency", "first"),
        pricetype=("pricetype", "first"),
        source_commodity=("source_commodity", "first"),
    ).reset_index()
    out["unit"] = out["commodity"].map(standard_unit)
    out["imputed"] = False
    out["source"] = source
    return out[PANEL_COLUMNS]


def market_monthly(obs: pd.DataFrame, months: int = MARKET_MONTHS) -> pd.DataFrame:
    """Each market's median price per month for the chosen series (last ``months`` months).

    Same series, units and months as the national median, so the two compare directly.
    """
    if obs.empty:
        return pd.DataFrame(columns=MARKET_COLUMNS)
    keys = [*SERIES_KEYS, "admin1", "market"]
    lat = obs["latitude"] if "latitude" in obs else pd.Series(float("nan"), index=obs.index)
    lon = obs["longitude"] if "longitude" in obs else pd.Series(float("nan"), index=obs.index)
    out = (
        obs.assign(
            admin1=obs["admin1"].fillna("").astype(str) if "admin1" in obs else "",
            lat=lat,
            lon=lon,
        )
        .groupby([*keys, "month"])
        .agg(
            price_local=("price_std", "median"),
            price_usd=("usd_std", "median"),
            lat=("lat", "first"),
            lon=("lon", "first"),
            currency=("currency", "first"),
            pricetype=("pricetype", "first"),
            source_commodity=("source_commodity", "first"),
        )
        .reset_index()
    )
    out["unit"] = out["commodity"].map(standard_unit)
    return market_monthly_window(out[MARKET_COLUMNS], months)


def market_monthly_window(markets: pd.DataFrame, months: int) -> pd.DataFrame:
    """Keep the last ``months`` months of each country × commodity series."""
    last = markets.groupby(SERIES_KEYS)["month"].transform("max")
    first = last - pd.DateOffset(months=months - 1) - pd.Timedelta(days=14)
    return markets.loc[markets["month"] >= first].reset_index(drop=True)


def coverage_report(panel: pd.DataFrame, rule: CoverageRule = COVERAGE) -> pd.DataFrame:
    """One row per series: span, observed months, missing share, and whether it qualifies.

    Computed on *observed* rows only (before forward-filling).
    """
    observed = panel[~panel["imputed"]]
    rows = []
    for (iso3, commodity), g in observed.groupby(SERIES_KEYS):
        first, last = g["month"].min(), g["month"].max()
        span = (last.year - first.year) * 12 + last.month - first.month + 1
        n = g["month"].nunique()
        missing = 1 - n / span
        rows.append(
            {
                "iso3": iso3,
                "commodity": commodity,
                "source_commodity": g["source_commodity"].iloc[0],
                "pricetype": g["pricetype"].iloc[0],
                "first_month": first.strftime("%Y-%m"),
                "last_month": last.strftime("%Y-%m"),
                "span_months": span,
                "observed_months": n,
                "missing_share": round(missing, 4),
                "qualifies": bool(span >= rule.min_months and missing <= rule.max_missing_share),
            }
        )
    return pd.DataFrame(rows, columns=COVERAGE_COLUMNS)


def fill_gaps(panel: pd.DataFrame, max_months: int = COVERAGE.max_ffill_months) -> pd.DataFrame:
    """Forward-fill gaps of up to ``max_months`` per series and flag them ``imputed``."""
    filled = []
    for _, g in panel.groupby(SERIES_KEYS, sort=False):
        g = g.sort_values("month").set_index("month")
        full = pd.period_range(g.index.min(), g.index.max(), freq="M").to_timestamp()
        full = full + pd.Timedelta(days=14)
        r = g.reindex(full)
        missing = r["price_local"].isna()
        r = r.ffill(limit=max_months)
        r["imputed"] = missing & r["price_local"].notna()
        r["n_markets"] = r["n_markets"].where(~r["imputed"], 0)
        filled.append(r.dropna(subset=["price_local"]).rename_axis("month").reset_index())
    out = pd.concat(filled, ignore_index=True)
    out["imputed"] = out["imputed"].astype(bool)
    out["n_markets"] = out["n_markets"].astype(int)
    return out[PANEL_COLUMNS]


def harmonise_observations(obs: pd.DataFrame, source: str = "wfp_hdx") -> HarmonisedPrices:
    """Run steps 1–6 on market-level WFP observations."""
    mapped, n_unmapped = map_commodities(obs)
    converted, n_units = standardise_units(mapped)
    chosen, choices = choose_series(converted)
    monthly = monthly_median(chosen, source)
    coverage = coverage_report(monthly)
    panel = fill_gaps(monthly)
    return HarmonisedPrices(
        markets=market_monthly(chosen),
        panel=panel,
        coverage=coverage,
        choices=choices,
        dropped={
            "other_commodities": n_unmapped,
            "unconvertible_units": n_units,
            "not_chosen_series": len(converted) - len(chosen),
        },
    )


def harmonise_panel(panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """For a panel that is already monthly (Demo Mode): coverage, then gap-filling."""
    return fill_gaps(panel), coverage_report(panel)
