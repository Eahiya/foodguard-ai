"""Column contracts for the harmonised tables.

Both the real-data harmonisation and the Demo Mode generator produce exactly these four
tables, so everything downstream (features, labels, models, the database loader) works
the same on real and synthetic data. Months are mid-month timestamps (the 15th).
"""

from __future__ import annotations

import pandas as pd

PANEL_COLUMNS = [
    "iso3",
    "commodity",
    "month",
    "price_local",  # national median, per kg (per litre for vegetable oil)
    "price_usd",
    "currency",
    "unit",  # "KG" or "L"
    "pricetype",  # "Retail" or "Wholesale"
    "source_commodity",  # original WFP commodity name of the chosen series
    "n_markets",  # markets reporting this month (data-quality feature)
    "imputed",  # True when forward-filled (max 2 months)
    "source",  # "wfp_hdx" or "demo"
]

GLOBAL_DRIVER_COLUMNS = [
    "month",
    "brent",  # US$/bbl
    "urea",  # US$/mt
    "intl_rice",  # US$/mt
    "intl_wheat",
    "intl_maize",
    "intl_palm_oil",
    "intl_soybean_oil",
    "ffpi",  # FAO Food Price Index (2014-2016 = 100)
    "source",
]

COUNTRY_DRIVER_COLUMNS = [
    "iso3",
    "month",
    "fx_implied",  # local currency units per US$ (median price/usdprice across markets)
    "precip_mm",  # monthly total precipitation
    "temp_c",  # monthly mean 2 m temperature
    "weather_source",  # "era5", "open_meteo" or "demo"
    "conflict_events",
    "conflict_fatalities",
    "conflict_source",  # "acled_api", "acled_hdx", "demo" or "" when unavailable
]

COUNTRY_ANNUAL_COLUMNS = [
    "iso3",
    "commodity",
    "year",
    "production",  # tonnes
    "imports",
    "exports",
    "import_dependency",  # imports / (production + imports - exports)
    "source",
]


def mid_month(values: pd.Series | pd.DatetimeIndex) -> pd.Series:
    """Normalise any date-like values to the 15th of their month."""
    s = pd.to_datetime(pd.Series(values))
    start: pd.Series = s.dt.to_period("M").dt.start_time
    return start + pd.Timedelta(days=14)


def check_columns(df: pd.DataFrame, columns: list[str], name: str) -> pd.DataFrame:
    """Raise a clear error if a table is missing contract columns; return it ordered."""
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing columns: {missing}")
    return df[columns]


# Market-level monthly prices (same series and units as the panel).
MARKET_COLUMNS = [
    "iso3",
    "commodity",
    "admin1",
    "market",
    "lat",
    "lon",
    "month",
    "price_local",
    "price_usd",
    "currency",
    "unit",
    "pricetype",
    "source_commodity",
]
