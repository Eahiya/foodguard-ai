"""FAO GIEWS FPMA price series: manual CSV import (PROMPT.md §4.2).

FPMA has no stable public API, so series are exported by hand from the FPMA Tool and
placed in ``ml/data/manual/fpma/*.csv`` (steps in ``docs/DATA_SOURCES.md``). Exports
differ in layout, so columns are detected by name:

* date: ``date``, ``period`` or ``month``
* value: ``price``, ``value`` or ``price (usd/tonne)``-style headers
* series name: ``series``, ``commodity``, ``market`` or the file name
* optional: ``country``, ``unit``, ``currency``

Used to cross-check WFP series and as international reference prices (export
quotations for rice, wheat and maize). Output: interim/fpma_series.parquet.

Usage::

    python -m foodguard_ml.ingest.fpma --probe
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from foodguard_ml import config
from foodguard_ml.ingest.base import SourceUnavailableError, describe, ingestion_run, save_interim
from foodguard_ml.schemas import mid_month

logger = logging.getLogger(__name__)
SOURCE = "fpma_manual"
FPMA_COLUMNS = ["series", "country", "month", "value", "unit", "currency", "file"]


def _pick(columns: list[str], *candidates: str) -> str | None:
    for cand in candidates:
        for col in columns:
            if col == cand or col.startswith(cand):
                return col
    return None


def parse_fpma_csv(path: Path) -> pd.DataFrame:
    """Parse one manually exported FPMA CSV into the long FPMA table."""
    df = pd.read_csv(path, dtype=str)
    df.columns = [c.strip().lower() for c in df.columns]
    cols = list(df.columns)
    date_col = _pick(cols, "date", "period", "month")
    value_col = _pick(cols, "price", "value")
    if date_col is None or value_col is None:
        raise ValueError(f"{path.name}: need a date/period column and a price/value column")

    def optional(*names: str, default: str = "") -> pd.Series:
        col = _pick(cols, *names)
        return df[col] if col else pd.Series(default, index=df.index)

    out = pd.DataFrame(
        {
            "series": optional("series", "commodity", "market", default=path.stem),
            "country": optional("country"),
            "month": mid_month(pd.to_datetime(df[date_col], errors="coerce")).to_numpy(),
            "value": pd.to_numeric(df[value_col].str.replace(",", ""), errors="coerce"),
            "unit": optional("unit"),
            "currency": optional("currency"),
            "file": path.name,
        }
    )
    return out.dropna(subset=["month", "value"])[FPMA_COLUMNS].reset_index(drop=True)


def ingest(folder: Path | None = None) -> pd.DataFrame:
    """Import every CSV in the manual FPMA folder (none is fine: returns an empty table)."""
    folder = folder or config.MANUAL_DIR / "fpma"
    files = sorted(folder.glob("*.csv"))
    try:
        with ingestion_run(SOURCE) as run:
            if not files:
                raise SourceUnavailableError(f"No FPMA exports in {folder}")
            df = pd.concat([parse_fpma_csv(f) for f in files], ignore_index=True)
            run.rows = len(df)
            run.details["files"] = [f.name for f in files]
    except SourceUnavailableError as exc:
        logger.info("%s", exc)
        df = pd.DataFrame(columns=FPMA_COLUMNS)
    save_interim(df, "fpma_series")
    return df


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="FPMA manual CSV import")
    parser.add_argument("--probe", action="store_true", help="print the parsed schema")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    df = ingest()
    if args.probe:
        describe(df, "FPMA manual series")
        print(df.groupby("series")["month"].agg(["min", "max", "count"]))


if __name__ == "__main__":
    main()
