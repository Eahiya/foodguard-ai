"""Exchange rates (PROMPT.md §4.5).

* **Implied rate (default):** from WFP observations, ``price / usdprice`` per market,
  median per country-month. Needs no extra source.
* **Official rate (cross-check):** World Bank WDI indicator PA.NUS.FCRF (annual average,
  local currency per US$). Licence: CC BY 4.0.

Usage::

    python -m foodguard_ml.ingest.fx --probe --countries IND
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from typing import Any

import httpx
import pandas as pd

from foodguard_ml import config
from foodguard_ml.ingest.base import (
    describe,
    http_client,
    ingestion_run,
    raw_dir,
    save_interim,
    write_json,
)
from foodguard_ml.schemas import mid_month

logger = logging.getLogger(__name__)
SOURCE = "wdi_fx"


def implied_fx(observations: pd.DataFrame) -> pd.DataFrame:
    """Median ``price / usdprice`` per country-month from WFP observations."""
    obs = observations[(observations["usdprice"] > 0) & (observations["price"] > 0)].copy()
    obs["rate"] = obs["price"] / obs["usdprice"]
    obs["month"] = mid_month(obs["date"]).to_numpy()
    return obs.groupby(["iso3", "month"], as_index=False).agg(fx_implied=("rate", "median"))


def parse_wdi(payload: Sequence[Any]) -> pd.DataFrame:
    """Parse the WDI JSON response ``[metadata, rows]`` into iso3/year/fx_official."""
    if len(payload) < 2 or not isinstance(payload[1], list):
        return pd.DataFrame(columns=["iso3", "year", "fx_official"])
    rows = [
        {"iso3": r["countryiso3code"], "year": int(r["date"]), "fx_official": r["value"]}
        for r in payload[1]
        if isinstance(r, dict) and r.get("value") is not None
    ]
    return pd.DataFrame(rows, columns=["iso3", "year", "fx_official"])


def fetch_wdi(countries: Sequence[str], client: httpx.Client | None = None) -> pd.DataFrame:
    """Download official annual exchange rates for the given countries."""
    client = client or http_client()
    frames = []
    with ingestion_run(SOURCE) as run:
        folder = raw_dir(SOURCE)
        for iso3 in countries:
            resp = client.get(
                f"{config.WDI_API}/country/{iso3}/indicator/{config.WDI_FX_INDICATOR}",
                params={"format": "json", "per_page": 200, "date": "2000:2030"},
            )
            resp.raise_for_status()
            payload = resp.json()
            write_json(folder / f"{iso3.lower()}.json", payload)
            frames.append(parse_wdi(payload))
        out = pd.concat(frames, ignore_index=True)
        run.rows = len(out)
        save_interim(out, "wdi_fx")
    return out


def compare(implied: pd.DataFrame, official: pd.DataFrame) -> pd.DataFrame:
    """Annual mean implied rate vs official rate, with the relative gap."""
    yearly = (
        implied.assign(year=implied["month"].dt.year)
        .groupby(["iso3", "year"], as_index=False)["fx_implied"]
        .mean()
    )
    merged = yearly.merge(official, on=["iso3", "year"], how="inner")
    merged["rel_gap"] = merged["fx_implied"] / merged["fx_official"] - 1
    return merged


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Exchange-rate connector (WDI cross-check)")
    parser.add_argument("--probe", action="store_true", help="print the live schema and exit")
    parser.add_argument("--countries", default="IND")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    countries = [c.strip().upper() for c in args.countries.split(",")]
    df = fetch_wdi(countries)
    if args.probe:
        describe(df, "WDI official exchange rates")
    else:
        print(df.tail())


if __name__ == "__main__":
    main()
