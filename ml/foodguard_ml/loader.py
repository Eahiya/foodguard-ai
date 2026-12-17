"""Write the harmonised panel, drivers and features into Postgres (backend-owned tables).

Each build replaces the previous one in a single transaction, so the database always
holds one consistent build (and switching between Demo Mode and real data is clean).
"""

from __future__ import annotations

import logging
import math
from typing import Any

import pandas as pd
from sqlalchemy import Engine, delete, insert

from foodguard_ml import config
from foodguard_ml.db import reflect
from foodguard_ml.harmonise.build import BuildResult

logger = logging.getLogger(__name__)

_DRIVER_VALUE_COLUMNS = [
    "brent",
    "urea",
    "intl_rice",
    "intl_wheat",
    "intl_maize",
    "intl_palm_oil",
    "intl_soybean_oil",
    "ffpi",
    "fx_implied",
    "precip_mm",
    "temp_c",
    "conflict_events",
    "conflict_fatalities",
]


def _clean(value: Any) -> Any:
    """JSON/SQL-safe scalar: NaN -> None, numpy -> Python."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
        if isinstance(value, float) and math.isnan(value):
            return None
    return value


def panel_records(result: BuildResult) -> list[dict[str, Any]]:
    """Rows for ``panel_monthly`` (qualifying flag included)."""
    qualifies = result.coverage.set_index(["iso3", "commodity"])["qualifies"].to_dict()
    df = result.panel.copy()
    df["month"] = pd.to_datetime(df["month"]).dt.date
    df["qualifies"] = [
        bool(qualifies.get(k, False)) for k in zip(df["iso3"], df["commodity"], strict=True)
    ]
    df["is_demo"] = result.demo
    return [{str(k): _clean(v) for k, v in row.items()} for row in df.to_dict("records")]


def driver_records(result: BuildResult) -> list[dict[str, Any]]:
    """Rows for ``drivers_monthly``: global + country drivers per country-month as JSON."""
    country = result.country_drivers.copy()
    # Weather before the price history (kept for anomaly baselines) is not shown in the app.
    start = pd.Period(config.HISTORY_START, freq="M").start_time
    country = country[pd.to_datetime(country["month"]) >= start]
    merged = country.merge(result.global_drivers, on="month", how="left")
    records = []
    for row in merged.to_dict("records"):
        records.append(
            {
                "iso3": row["iso3"],
                "month": pd.Timestamp(row["month"]).date(),
                "driver_values": {c: _clean(row.get(c)) for c in _DRIVER_VALUE_COLUMNS},
                "sources": {
                    "global": _clean(row.get("source")),
                    "weather": _clean(row.get("weather_source")) or None,
                    "conflict": _clean(row.get("conflict_source")) or None,
                },
                "is_demo": result.demo,
            }
        )
    return records


def feature_records(result: BuildResult) -> list[dict[str, Any]]:
    """Rows for ``features_monthly``: one JSON feature vector per series and month."""
    if result.features.empty:
        return []
    names = [c for c in result.features.columns if c not in ("iso3", "commodity", "month")]
    records = []
    for row in result.features.to_dict("records"):
        records.append(
            {
                "iso3": row["iso3"],
                "commodity": row["commodity"],
                "month": pd.Timestamp(row["month"]).date(),
                "feature_set": config.FEATURE_SET,
                "features": {n: _clean(row[n]) for n in names},
            }
        )
    return records


def market_records(markets: pd.DataFrame) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    """Rows for ``markets`` (one per iso3/admin1/name) and the prices keyed to them."""
    if markets.empty:
        return [], markets
    keys = ["iso3", "admin1", "market"]
    places = markets.groupby(keys, sort=True)[["lat", "lon"]].first().reset_index()
    rows = [
        {
            "iso3": r.iso3,
            "admin1": str(r.admin1)[:120],
            "name": str(r.market)[:160],
            "lat": _clean(r.lat),
            "lon": _clean(r.lon),
        }
        for r in places.itertuples(index=False)
    ]
    return rows, markets


def load_markets(conn: Any, markets_t: Any, prices_t: Any, markets: pd.DataFrame) -> int:
    """Replace markets and their monthly prices (``price_observations``) with this build."""
    conn.execute(delete(prices_t))
    conn.execute(delete(markets_t))
    rows, prices = market_records(markets)
    if not rows:
        return 0
    ids = {
        (r.iso3, r.admin1, r.name): r.id
        for r in conn.execute(
            insert(markets_t).returning(
                markets_t.c.id, markets_t.c.iso3, markets_t.c.admin1, markets_t.c.name
            ),
            rows,
        )
    }
    records = []
    for r in prices.to_dict("records"):
        if pd.isna(r["price_local"]):
            continue
        records.append(
            {
                "market_id": ids[(r["iso3"], str(r["admin1"])[:120], str(r["market"])[:160])],
                "commodity": r["commodity"],
                "source_commodity": str(r["source_commodity"])[:120],
                "date": pd.Timestamp(r["month"]).date(),
                "pricetype": str(r["pricetype"])[:16],
                "unit": str(r["unit"])[:32],
                "currency": str(r["currency"])[:8],
                "price": float(r["price_local"]),
                "usdprice": _clean(r["price_usd"]),
            }
        )
    for start in range(0, len(records), 20_000):
        conn.execute(insert(prices_t), records[start : start + 20_000])
    return len(records)


def load_build(engine: Engine, result: BuildResult) -> dict[str, int]:
    """Replace ``panel_monthly``, ``drivers_monthly`` and ``features_monthly`` with this build."""
    names = ("panel_monthly", "drivers_monthly", "features_monthly")
    found = {name: reflect(engine, name) for name in names}
    tables = {name: t for name, t in found.items() if t is not None}
    missing = sorted(set(names) - set(tables))
    if missing:
        raise RuntimeError(f"Database tables missing ({missing}): run the migrations first")
    rows = {
        "panel_monthly": panel_records(result),
        "drivers_monthly": driver_records(result),
        "features_monthly": feature_records(result),
    }
    markets_t, prices_t = reflect(engine, "markets"), reflect(engine, "price_observations")
    with engine.begin() as conn:
        for name in ("features_monthly", "drivers_monthly", "panel_monthly"):
            conn.execute(delete(tables[name]))
        for name in ("panel_monthly", "drivers_monthly", "features_monthly"):
            if rows[name]:
                conn.execute(insert(tables[name]), rows[name])
        n_market_prices = (
            load_markets(conn, markets_t, prices_t, result.markets)
            if markets_t is not None and prices_t is not None
            else 0
        )
    counts = {name: len(r) for name, r in rows.items()}
    counts["price_observations"] = n_market_prices
    logger.info("Loaded %s", counts)
    return counts
