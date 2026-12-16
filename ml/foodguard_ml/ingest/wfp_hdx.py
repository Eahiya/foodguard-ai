"""WFP Global Food Prices from HDX (PROMPT.md §4.1). Licence: CC BY-IGO.

For each country we find the "<Country> - Food Prices" dataset through the HDX CKAN API
(organisation ``wfp``, group = ISO3) and download its market-level CSV. The CSV's second
row holds HXL hashtags (``#date``, ``#adm1+name`` ...), which we drop.

Usage::

    python -m foodguard_ml.ingest.wfp_hdx --probe --countries IND
    python -m foodguard_ml.ingest.wfp_hdx --countries IND,BGD,KEN
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

import httpx
import pandas as pd

from foodguard_ml import config
from foodguard_ml.ingest import hdx
from foodguard_ml.ingest.base import (
    SourceUnavailableError,
    describe,
    download,
    http_client,
    ingestion_run,
    raw_dir,
    save_interim,
)

logger = logging.getLogger(__name__)
SOURCE = "wfp_hdx"

KEEP_COLUMNS = [
    "date",
    "admin1",
    "market",
    "latitude",
    "longitude",
    "category",
    "commodity",
    "unit",
    "pricetype",
    "currency",
    "price",
    "usdprice",
]
OBSERVATION_COLUMNS = ["iso3", *KEEP_COLUMNS]


def find_price_csv(client: httpx.Client, iso3: str) -> hdx.HdxResource:
    """Locate the market-level food price CSV for one country via CKAN."""
    packages = hdx.search_packages(client, config.WFP_HDX_ORGANIZATION, iso3, "food prices")
    candidates = [
        r
        for p in packages
        if p.get("name", "").startswith("wfp-food-prices-for-")
        for r in hdx.resources_of(p)
        if r.format == "CSV" and "food_prices" in (r.url + r.name).lower()
    ]
    if not candidates:
        raise SourceUnavailableError(f"No WFP food price CSV on HDX for {iso3}")
    # Prefer the full market-level file over aggregated ones ("qc" = quickcharts).
    candidates.sort(key=lambda r: ("qc" in r.url.lower(), -len(r.last_modified)))
    return candidates[0]


def parse_price_csv(path: Path, iso3: str) -> pd.DataFrame:
    """Read one WFP CSV into the standard observation table (one row per price)."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = [c.strip().lower() for c in df.columns]
    # Drop the HXL hashtag row(s).
    df = df[~df.iloc[:, 0].str.startswith("#")]
    missing = [c for c in KEEP_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: unexpected WFP schema, missing {missing}")
    out = df[KEEP_COLUMNS].copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    for col in ("latitude", "longitude", "price", "usdprice"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out.insert(0, "iso3", iso3.upper())
    out = out.dropna(subset=["date", "price"])
    return out[OBSERVATION_COLUMNS].reset_index(drop=True)


def ingest(countries: Sequence[str], client: httpx.Client | None = None) -> pd.DataFrame:
    """Download and parse WFP prices for the given countries; save to interim."""
    client = client or http_client()
    frames: list[pd.DataFrame] = []
    with ingestion_run(SOURCE) as run:
        folder = raw_dir(SOURCE)
        for iso3 in countries:
            try:
                res = find_price_csv(client, iso3)
            except SourceUnavailableError as exc:
                logger.warning("%s", exc)
                run.details.setdefault("missing", []).append(iso3)
                continue
            path = download(client, res.url, folder / f"{iso3.lower()}_{Path(res.url).name}")
            frames.append(parse_price_csv(path, iso3))
            run.details.setdefault("files", {})[iso3] = res.url
        if not frames:
            raise SourceUnavailableError("No WFP price data could be downloaded")
        obs = pd.concat(frames, ignore_index=True)
        run.rows = len(obs)
        save_interim(obs, "wfp_observations")
    return obs


def probe(iso3: str) -> None:
    """Print the live HDX resource list and the real CSV schema for one country."""
    with http_client() as client:
        packages = hdx.search_packages(client, config.WFP_HDX_ORGANIZATION, iso3, "food prices")
        for p in packages:
            for r in hdx.resources_of(p):
                print(f"{p['name']:45} {r.format:5} {r.last_modified[:10]} {r.url}")
        res = find_price_csv(client, iso3)
        path = download(client, res.url, raw_dir(SOURCE) / f"{iso3.lower()}_{Path(res.url).name}")
    raw = pd.read_csv(path, dtype=str, nrows=5)
    print("\nRaw header + first rows:\n", raw.to_string())
    obs = parse_price_csv(path, iso3)
    describe(obs, f"WFP observations {iso3}")
    print("\nCommodities:\n", obs.groupby("commodity")["date"].agg(["min", "max", "count"]))
    print("\nUnits:", sorted(obs["unit"].unique()))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--probe", action="store_true", help="print the live schema and exit")
    parser.add_argument("--countries", default="IND", help="comma-separated ISO3 codes")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    if args.probe:
        probe(countries[0])
    else:
        print(ingest(countries).groupby("iso3").size())


if __name__ == "__main__":
    main()
