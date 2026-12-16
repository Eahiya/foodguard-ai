"""Write the harmonised panel and drivers into Postgres (tables owned by the backend).

Each build replaces the previous one in a single transaction, so the database always
holds one consistent build (and switching between Demo Mode and real data is clean).
"""

from __future__ import annotations

import logging
import math
from typing import Any

import pandas as pd
from sqlalchemy import Engine, delete, insert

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


def load_build(engine: Engine, result: BuildResult) -> dict[str, int]:
    """Replace ``panel_monthly`` and ``drivers_monthly`` with this build."""
    panel_t = reflect(engine, "panel_monthly")
    drivers_t = reflect(engine, "drivers_monthly")
    if panel_t is None or drivers_t is None:
        raise RuntimeError("Database tables missing: run the migrations first")
    panel_rows = panel_records(result)
    driver_rows = driver_records(result)
    with engine.begin() as conn:
        conn.execute(delete(panel_t))
        conn.execute(delete(drivers_t))
        if panel_rows:
            conn.execute(insert(panel_t), panel_rows)
        if driver_rows:
            conn.execute(insert(drivers_t), driver_rows)
    logger.info("Loaded %d panel rows and %d driver rows", len(panel_rows), len(driver_rows))
    return {"panel_monthly": len(panel_rows), "drivers_monthly": len(driver_rows)}
