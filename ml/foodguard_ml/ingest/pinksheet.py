"""World Bank Commodity Markets "Pink Sheet", monthly history (PROMPT.md §4.4). Licence: CC BY 4.0.

The Excel workbook has several sheets and a few title rows above the header, and their
positions have changed between releases. So we *locate* them: the monthly sheet is the
one with a row containing "Crude oil, Brent", and the date column is the one whose cells
look like ``1960M01``. Columns are matched by name prefix (see ``config.PINKSHEET_SERIES``).

Usage::

    python -m foodguard_ml.ingest.pinksheet --probe
    python -m foodguard_ml.ingest.pinksheet
"""

from __future__ import annotations

import argparse
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
import pandas as pd
from openpyxl import load_workbook

from foodguard_ml import config
from foodguard_ml.ingest.base import (
    describe,
    download,
    http_client,
    ingestion_run,
    raw_dir,
    save_interim,
)

logger = logging.getLogger(__name__)
SOURCE = "pinksheet"
_PERIOD_RE = re.compile(r"^\s*(\d{4})M(\d{2})\s*$")
_ANCHOR = "crude oil, brent"


@dataclass(frozen=True)
class SheetLayout:
    """Where the monthly table sits inside the workbook."""

    sheet: str
    header_row: int  # 0-based row index of the commodity-name header
    date_col: int  # 0-based column index of the YYYYMmm period column
    first_data_row: int


def _norm(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def locate_layout(path: Path, max_scan_rows: int = 40) -> SheetLayout:
    """Find the monthly-prices sheet, its header row and its period column."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(max_row=max_scan_rows + 20, values_only=True)]
            header = next(
                (
                    i
                    for i, r in enumerate(rows[:max_scan_rows])
                    if any(_norm(c).startswith(_ANCHOR) for c in r)
                ),
                None,
            )
            if header is None:
                continue
            for i in range(header + 1, len(rows)):
                for j, cell in enumerate(rows[i]):
                    if _PERIOD_RE.match(str(cell or "")):
                        return SheetLayout(ws.title, header, j, i)
        raise ValueError(f"{path.name}: no sheet with a '{_ANCHOR}' header and YYYYMmm dates")
    finally:
        wb.close()


def parse_workbook(path: Path) -> pd.DataFrame:
    """Return one row per month with our driver columns (brent, urea, intl_* prices)."""
    layout = locate_layout(path)
    raw = pd.read_excel(path, sheet_name=layout.sheet, header=None, dtype=object)
    header = [_norm(c) for c in raw.iloc[layout.header_row]]
    body = raw.iloc[layout.first_data_row :]
    periods = body.iloc[:, layout.date_col].astype(str).str.extract(_PERIOD_RE)
    keep = periods[0].notna()
    out = pd.DataFrame(
        {
            "month": pd.to_datetime(
                periods.loc[keep, 0] + "-" + periods.loc[keep, 1] + "-15", format="%Y-%m-%d"
            )
        }
    )
    for prefix, name in config.PINKSHEET_SERIES.items():
        col = next((j for j, h in enumerate(header) if h.startswith(prefix)), None)
        if col is None:
            logger.warning("Pink Sheet column starting with %r not found", prefix)
            out[name] = float("nan")
            continue
        out[name] = pd.to_numeric(body.loc[keep].iloc[:, col], errors="coerce").to_numpy()
    out["source"] = SOURCE
    return out.reset_index(drop=True)


def newest_url(client: httpx.Client, urls: Sequence[str] = config.PINKSHEET_URLS) -> str:
    """The candidate address whose copy was modified most recently (Last-Modified)."""
    if len(urls) == 1:
        return urls[0]
    found: list[tuple[datetime, str]] = []
    for url in urls:
        try:
            resp = client.head(url, follow_redirects=True)
        except httpx.HTTPError as exc:
            logger.info("Pink Sheet candidate unreachable: %s (%s)", url, exc)
            continue
        modified = resp.headers.get("last-modified")
        if resp.status_code == 200 and modified:
            found.append((parsedate_to_datetime(modified), url))
    if not found:
        raise RuntimeError(f"No Pink Sheet address answered: {', '.join(urls)}")
    when, url = max(found)
    logger.info("Pink Sheet: using %s (modified %s)", url, when.date())
    return url


def ingest(client: httpx.Client | None = None) -> pd.DataFrame:
    """Download the monthly workbook and save the parsed driver table to interim."""
    client = client or http_client()
    with ingestion_run(SOURCE) as run:
        url = newest_url(client)
        path = download(client, url, raw_dir(SOURCE) / "CMO-Historical-Monthly.xlsx")
        df = parse_workbook(path)
        run.rows = len(df)
        run.details = {
            "url": url,
            "sheet": locate_layout(path).sheet,
            "last_month": str(df["month"].max().date()) if len(df) else None,
        }
        save_interim(df, "pinksheet_monthly")
    return df


def probe() -> None:
    """Print every sheet's first rows, the detected layout and the parsed table."""
    with http_client() as client:
        url = newest_url(client)
        print("Using", url)
        path = download(client, url, raw_dir(SOURCE) / "CMO-Historical-Monthly.xlsx")
    wb = load_workbook(path, read_only=True, data_only=True)
    for ws in wb.worksheets:
        print(f"\n--- sheet {ws.title!r}")
        for r in ws.iter_rows(max_row=8, max_col=8, values_only=True):
            print(r)
    wb.close()
    print("\nDetected layout:", locate_layout(path))
    describe(parse_workbook(path), "Pink Sheet monthly drivers")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="World Bank Pink Sheet connector")
    parser.add_argument("--probe", action="store_true", help="print the live schema and exit")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    if args.probe:
        probe()
    else:
        print(ingest().tail())


if __name__ == "__main__":
    main()
