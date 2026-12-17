"""Weather: ERA5 monthly means, with an Open-Meteo fallback (PROMPT.md §4.6).

**ERA5** (Copernicus Climate Data Store, licence: Copernicus/CC BY 4.0): needs the
``era5`` extra (``pip install -e "ml[era5]"``), a CDS personal access token
(``CDSAPI_KEY`` + ``CDSAPI_URL`` or ``~/.cdsapirc``) and acceptance of the ERA5 licence
on the CDS website. Grids are averaged over each country's Natural Earth admin-0 polygon,
weighted by cos(latitude) (grid-cell area).

**Open-Meteo fallback** (historical archive API, CC BY 4.0): daily values at the country's
capital (``reference/countries.csv``), aggregated to monthly totals/means. A single point
is a crude proxy for a whole country, so the output is labelled ``open_meteo`` and the
model metadata records which source was used.

Both produce: iso3, month, precip_mm, temp_c, weather_source. The feature builder turns
them into anomalies against a climatology of *earlier years only* (no look-ahead), so we
fetch from 1991 (``config.WEATHER_HISTORY_START``) to have enough years before 2010.

Usage::

    python -m foodguard_ml.ingest.weather --probe --countries IND
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd

from foodguard_ml import config, reference
from foodguard_ml.ingest.base import (
    SourceUnavailableError,
    describe,
    http_client,
    ingestion_run,
    raw_dir,
    save_interim,
    write_json,
)
from foodguard_ml.schemas import mid_month

logger = logging.getLogger(__name__)
WEATHER_COLUMNS = ["iso3", "month", "precip_mm", "temp_c", "weather_source"]


# ----------------------------------------------------------------------------- Open-Meteo
def parse_open_meteo(payload: dict[str, Any], iso3: str) -> pd.DataFrame:
    """Aggregate an Open-Meteo daily archive response to monthly precip sum / temp mean."""
    daily = payload.get("daily") or {}
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(daily.get("time", [])),
            "precip": pd.to_numeric(pd.Series(daily.get("precipitation_sum", [])), errors="coerce"),
            "temp": pd.to_numeric(pd.Series(daily.get("temperature_2m_mean", [])), errors="coerce"),
        }
    )
    if df.empty:
        return pd.DataFrame(columns=WEATHER_COLUMNS)
    df["month"] = mid_month(df["date"]).to_numpy()
    monthly = df.groupby("month").agg(
        precip_mm=("precip", "sum"), temp_c=("temp", "mean"), days=("date", "size")
    )
    # Drop incomplete months (e.g. the current one).
    monthly = monthly[monthly["days"] >= 28].drop(columns="days").reset_index()
    monthly.insert(0, "iso3", iso3)
    monthly["weather_source"] = "open_meteo"
    return monthly[WEATHER_COLUMNS]


def fetch_open_meteo(
    countries: Sequence[str],
    client: httpx.Client | None = None,
    start: str = "1991-01-01",
    pause_s: float = 20.0,
) -> pd.DataFrame:
    """Daily archive at each country's capital, aggregated to months."""
    client = client or http_client()
    ref = reference.countries()
    points = dict(
        zip(ref["iso3"], zip(ref["lat"].tolist(), ref["lon"].tolist(), strict=True), strict=True)
    )
    end = (pd.Timestamp(date.today()).to_period("M") - 1).end_time.date().isoformat()
    folder = raw_dir("open_meteo")
    frames = []
    for i, iso3 in enumerate(countries):
        cached = folder / f"{iso3.lower()}.json"
        if cached.exists():  # today's download (a re-run resumes where it stopped)
            frames.append(parse_open_meteo(json.loads(cached.read_text()), iso3))
            continue
        if i and pause_s:
            # A 35-year daily request weighs ~180 "calls" against Open-Meteo's free
            # 600-per-minute limit, so pace requests instead of tripping HTTP 429.
            time.sleep(pause_s)
        lat, lon = points[iso3]
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start,
            "end_date": end,
            "daily": "precipitation_sum,temperature_2m_mean",
            "timezone": "UTC",
        }
        for attempt in range(4):
            resp = client.get(config.OPEN_METEO_ARCHIVE, params=params)
            if resp.status_code != 429 or attempt == 3:
                break
            logger.info("Open-Meteo rate limit for %s; waiting %ss", iso3, 65)
            time.sleep(65)
        resp.raise_for_status()
        payload = resp.json()
        write_json(cached, payload)
        frames.append(parse_open_meteo(payload, iso3))
    return pd.concat(frames, ignore_index=True)


# ----------------------------------------------------------------------------- ERA5
def era5_configured() -> bool:
    """True when a CDS token is available and the era5 extra is installed."""
    has_token = bool(os.getenv("CDSAPI_KEY")) or Path.home().joinpath(".cdsapirc").exists()
    try:
        import cdsapi  # noqa: F401
        import regionmask  # noqa: F401
        import xarray  # noqa: F401
    except ImportError:
        return False
    return has_token


def fetch_era5(countries: Sequence[str], start_year: int = 1991) -> pd.DataFrame:
    """Download ERA5 monthly means (global, 0.5°) and average them per country polygon."""
    import cdsapi
    import regionmask
    import xarray as xr

    folder = raw_dir("era5")
    end = pd.Timestamp(date.today()).to_period("M") - 2  # ERA5 monthly lag
    target = folder / f"era5_monthly_{start_year}_{end.strftime('%Y%m')}.nc"
    if not target.exists():
        client = cdsapi.Client(url=os.getenv("CDSAPI_URL"), key=os.getenv("CDSAPI_KEY"))
        client.retrieve(
            config.ERA5_DATASET,
            {
                "product_type": ["monthly_averaged_reanalysis"],
                "variable": ["2m_temperature", "total_precipitation"],
                "year": [str(y) for y in range(start_year, end.year + 1)],
                "month": [f"{m:02d}" for m in range(1, 13)],
                "time": ["00:00"],
                "grid": [0.5, 0.5],
                "data_format": "netcdf",
                "download_format": "unarchived",
            },
            str(target),
        )
    ds = xr.open_dataset(target)
    time_dim = "valid_time" if "valid_time" in ds.dims else "time"
    regions = regionmask.defined_regions.natural_earth_v5_0_0.countries_50
    mask = regions.mask(ds["longitude"], ds["latitude"])
    lat = ds["latitude"]
    weights = lat.copy(data=np.cos(np.deg2rad(lat.to_numpy())))  # cell area ~ cos(latitude)
    abbrevs = dict(zip(regions.abbrevs, regions.numbers, strict=False))
    names = dict(zip(regions.names, regions.numbers, strict=False))
    country_names = reference.countries().set_index("iso3")["name"]
    frames = []
    for iso3 in countries:
        number = abbrevs.get(iso3, names.get(str(country_names.get(iso3))))
        if number is None:
            logger.warning("No Natural Earth polygon for %s", iso3)
            continue
        sel = ds.where(mask == number)
        t2m = sel["t2m"].weighted(weights).mean(("latitude", "longitude")) - 273.15
        tp = sel["tp"].weighted(weights).mean(("latitude", "longitude"))
        times = pd.to_datetime(ds[time_dim].values)
        days = times.days_in_month.to_numpy()
        frames.append(
            pd.DataFrame(
                {
                    "iso3": iso3,
                    "month": mid_month(times).to_numpy(),
                    # ERA5 monthly-mean total precipitation is metres per day.
                    "precip_mm": tp.values * 1000 * days,
                    "temp_c": t2m.values,
                    "weather_source": "era5",
                }
            )
        )
    if not frames:
        raise SourceUnavailableError("ERA5 produced no country series")
    return pd.concat(frames, ignore_index=True)[WEATHER_COLUMNS]


def ingest(countries: Sequence[str], client: httpx.Client | None = None) -> pd.DataFrame:
    """ERA5 when configured, otherwise Open-Meteo; saves interim/weather_monthly."""
    if era5_configured():
        source = "era5"
        with ingestion_run(source) as run:
            df = fetch_era5(countries)
            run.rows = len(df)
    else:
        logger.info("ERA5 not configured; using the Open-Meteo archive fallback")
        source = "open_meteo"
        with ingestion_run(source) as run:
            df = fetch_open_meteo(countries, client)
            run.rows = len(df)
            run.details["note"] = "capital-city point, fallback for ERA5"
    save_interim(df, "weather_monthly")
    return df


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Weather connector (ERA5 / Open-Meteo)")
    parser.add_argument("--probe", action="store_true", help="print the live schema and exit")
    parser.add_argument("--countries", default="IND")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    countries = [c.strip().upper() for c in args.countries.split(",")]
    if args.probe:
        print("ERA5 configured:", era5_configured())
        with http_client() as client:
            payload = client.get(
                config.OPEN_METEO_ARCHIVE,
                params={
                    "latitude": 28.61,
                    "longitude": 77.21,
                    "start_date": "2024-01-01",
                    "end_date": "2024-03-31",
                    "daily": "precipitation_sum,temperature_2m_mean",
                    "timezone": "UTC",
                },
            ).json()
        print({k: v for k, v in payload.items() if k != "daily"})
        describe(parse_open_meteo(payload, "IND"), "Open-Meteo monthly (New Delhi)")
    else:
        print(ingest(countries).tail())


if __name__ == "__main__":
    main()
