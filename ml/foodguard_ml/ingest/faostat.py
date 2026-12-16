"""FAOSTAT annual production/trade and the FAO Food Price Index (PROMPT.md §4.3).

Licence: CC BY 4.0 (FAO). Bulk "Normalized" zips have one row per
area × item × element × year with columns such as ``Area Code (M49)``, ``Item``,
``Item Code``, ``Element Code``, ``Year`` and ``Value``.

* Production uses the item codes in ``config.FAOSTAT_ITEMS``.
* Trade uses the item codes in ``config.FAOSTAT_TRADE_ITEMS`` (rice: item 30, total
  rice trade in milled equivalent). Rice production is paddy, so it is converted with
  ``config.RICE_MILLED_PER_PADDY`` before the two are combined. The probe prints the
  real item list so the codes can be checked.
* Import dependency = imports ÷ (production + imports − exports). The feature builder
  only uses the *previous completed* year (publication lag).

Usage::

    python -m foodguard_ml.ingest.faostat --probe
    python -m foodguard_ml.ingest.faostat --countries IND,BGD
"""

from __future__ import annotations

import argparse
import io
import logging
import zipfile
from collections.abc import Sequence
from pathlib import Path

import httpx
import pandas as pd

from foodguard_ml import config, reference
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
SOURCE = "faostat"


def read_normalized_zip(path: Path, m49_codes: set[int]) -> pd.DataFrame:
    """Read the CSV inside a FAOSTAT bulk zip, keeping only the given M49 areas."""
    with zipfile.ZipFile(path) as zf:
        member = next(n for n in zf.namelist() if n.endswith(".csv") and "normalized" in n.lower())
        frames = []
        with zf.open(member) as f:
            reader = pd.read_csv(
                io.TextIOWrapper(f, encoding="latin-1"), dtype=str, chunksize=500_000
            )
            for chunk in reader:
                # Some FAO areas (groupings such as '159.03') have non-integer codes; they
                # never match a country's M49 code, so parse leniently and filter.
                code = pd.to_numeric(chunk["Area Code (M49)"].str.lstrip("'"), errors="coerce")
                keep = code.isin(m49_codes)
                # Filter the new column too: pandas 3 gives an empty frame the index of a
                # Series assigned to it, which would bring back every unmatched row.
                frames.append(chunk[keep].assign(m49=code[keep].astype(int)))
    df = pd.concat(frames, ignore_index=True)
    df["Year"] = df["Year"].astype(int)
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df["Element Code"] = df["Element Code"].astype(int)
    df["Item Code"] = df["Item Code"].str.lstrip("'").astype(int)
    return df


def import_dependency(production: pd.DataFrame, trade: pd.DataFrame) -> pd.DataFrame:
    """Combine production and trade rows into the country_annual table."""
    m49_to_iso3 = {v: k for k, v in reference.iso3_to_m49().items()}
    parts = []
    for commodity, codes in config.FAOSTAT_ITEMS.items():
        prod = production[
            production["Item Code"].isin(codes)
            & (production["Element Code"] == config.FAOSTAT_ELEMENTS["production"])
        ]
        tr = trade[trade["Item Code"].isin(config.FAOSTAT_TRADE_ITEMS[commodity])]
        p = prod.groupby(["m49", "Year"])["Value"].sum().rename("production")
        if commodity == "rice":
            p = p * config.RICE_MILLED_PER_PADDY
        i = (
            tr[tr["Element Code"] == config.FAOSTAT_ELEMENTS["imports"]]
            .groupby(["m49", "Year"])["Value"]
            .sum()
            .rename("imports")
        )
        e = (
            tr[tr["Element Code"] == config.FAOSTAT_ELEMENTS["exports"]]
            .groupby(["m49", "Year"])["Value"]
            .sum()
            .rename("exports")
        )
        df = pd.concat([p, i, e], axis=1).fillna(0.0).reset_index()
        df["commodity"] = commodity
        parts.append(df)
    out = pd.concat(parts, ignore_index=True)
    supply = out["production"] + out["imports"] - out["exports"]
    out["import_dependency"] = (out["imports"] / supply.where(supply > 0)).clip(0, 1)
    out["iso3"] = out["m49"].map(m49_to_iso3)
    out = out.rename(columns={"Year": "year"})
    out["source"] = SOURCE
    return out[
        [
            "iso3",
            "commodity",
            "year",
            "production",
            "imports",
            "exports",
            "import_dependency",
            "source",
        ]
    ]


def parse_ffpi_csv(path: Path) -> pd.DataFrame:
    """Parse FAO's Food Price Index CSV: find the header row, keep date + overall index."""
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    header_idx = next(
        i
        for i, line in enumerate(lines)
        if "food price index" in line.lower() and "date" in line.lower()
    )
    df = pd.read_csv(io.StringIO("\n".join(lines[header_idx:])), dtype=str)
    df.columns = [c.strip().lower() for c in df.columns]
    date_col = next(c for c in df.columns if c.startswith("date"))
    value_col = next(c for c in df.columns if "food price index" in c)
    out = pd.DataFrame(
        {
            "month": pd.to_datetime(df[date_col], errors="coerce").dt.to_period("M").dt.start_time
            + pd.Timedelta(days=14),
            "ffpi": pd.to_numeric(df[value_col], errors="coerce"),
        }
    ).dropna()
    return out.reset_index(drop=True)


def ingest(countries: Sequence[str], client: httpx.Client | None = None) -> pd.DataFrame:
    """Download the bulk zips, compute import dependency, and fetch the FFPI if configured."""
    client = client or http_client()
    m49 = {reference.iso3_to_m49()[c] for c in countries}
    with ingestion_run(SOURCE) as run:
        folder = raw_dir(SOURCE)
        paths = {
            k: download(client, f"{config.FAOSTAT_BULK}/{fname}", folder / fname)
            for k, fname in config.FAOSTAT_FILES.items()
        }
        annual = import_dependency(
            read_normalized_zip(paths["production"], m49), read_normalized_zip(paths["trade"], m49)
        )
        save_interim(annual, "faostat_annual")
        run.rows = len(annual)
        ffpi_path = _ffpi_file(client, folder)
        if ffpi_path is not None:
            ffpi = parse_ffpi_csv(ffpi_path)
            save_interim(ffpi, "fao_ffpi")
            run.details["ffpi_rows"] = len(ffpi)
        else:
            run.details["ffpi"] = (
                "not configured (set FAO_FFPI_URL or place ml/data/manual/ffpi.csv)"
            )
    return annual


def _ffpi_file(client: httpx.Client, folder: Path) -> Path | None:
    manual = config.MANUAL_DIR / "ffpi.csv"
    if manual.exists():
        return manual
    if config.FAO_FFPI_URL:
        return download(client, config.FAO_FFPI_URL, folder / "food_price_indices.csv")
    return None


def probe() -> None:
    """Print the real columns and item names of both bulk files (India only)."""
    with http_client() as client:
        folder = raw_dir(SOURCE)
        for key, fname in config.FAOSTAT_FILES.items():
            path = download(client, f"{config.FAOSTAT_BULK}/{fname}", folder / fname)
            df = read_normalized_zip(path, {356})
            describe(df, f"FAOSTAT {key} (India)")
            print(df.groupby(["Item Code", "Item"]).size().head(60).to_string())
            print(df.groupby(["Element Code", "Element"]).size().to_string())
        ffpi = _ffpi_file(client, folder)
        if ffpi is None:
            raise SourceUnavailableError("FFPI not configured")
        describe(parse_ffpi_csv(ffpi), "FAO Food Price Index")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="FAOSTAT connector")
    parser.add_argument("--probe", action="store_true", help="print the live schema and exit")
    parser.add_argument("--countries", default="IND")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    if args.probe:
        probe()
    else:
        print(ingest([c.strip().upper() for c in args.countries.split(",")]).tail())


if __name__ == "__main__":
    main()
