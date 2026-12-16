"""ACLED conflict indicators (PROMPT.md §4.7). Optional.

Order of preference:

1. **ACLED API with OAuth.** A myACLED account (``ACLED_EMAIL`` / ``ACLED_PASSWORD``)
   gets an access token from ``https://acleddata.com/oauth/token`` (password grant,
   ``client_id=acled``). The token is refreshed with the refresh token when it expires.
   What the API returns depends on the account's access level; a personal account may
   only get public-level data.
2. **ACLED's country-month aggregates on HDX** (organisation ``acled``). Format checked
   on 2026-12-16: one dataset per country with xlsx files per event family
   (``…_political_violence_events_and_fatalities_by_month-year_as-of-<date>.xlsx``,
   ``…_civilian_targeting_…`` and ``…_demonstration_events_…``). Each workbook has a
   terms-of-use sheet and a ``Data`` sheet with Country, Month, Year, Events,
   Fatalities. Only the political-violence file is used: civilian targeting is part of
   it, so adding the files together would count events twice, and demonstrations are a
   different signal. The month of the download is dropped because it is incomplete.
   (The API path counts every event type, so the two sources are not interchangeable
   within one model; each run uses one of them.)
3. **Nothing:** conflict features are dropped and the model metadata records that.

Output: iso3, month, conflict_events, conflict_fatalities, conflict_source.
Licence/terms: ACLED terms of use; attribution required.

Usage::

    python -m foodguard_ml.ingest.acled --probe --countries KEN
"""

from __future__ import annotations

import argparse
import logging
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx
import pandas as pd

from foodguard_ml import config, reference
from foodguard_ml.ingest import hdx
from foodguard_ml.ingest.base import (
    SourceUnavailableError,
    describe,
    download,
    http_client,
    ingestion_run,
    raw_dir,
    save_interim,
    write_json,
)
from foodguard_ml.schemas import mid_month

logger = logging.getLogger(__name__)
CONFLICT_COLUMNS = ["iso3", "month", "conflict_events", "conflict_fatalities", "conflict_source"]
_MONTHS = {
    m.lower(): i
    for i, m in enumerate(pd.date_range("2000-01", periods=12, freq="MS").strftime("%B"), 1)
}


@dataclass
class AcledAuth:
    """OAuth password-grant client for the ACLED API, with automatic refresh."""

    email: str
    password: str
    client: httpx.Client
    access_token: str | None = None
    refresh_token: str | None = None
    expires_at: float = 0.0

    @classmethod
    def from_env(cls, client: httpx.Client) -> AcledAuth:
        email, password = os.getenv("ACLED_EMAIL"), os.getenv("ACLED_PASSWORD")
        if not email or not password:
            raise SourceUnavailableError("ACLED_EMAIL / ACLED_PASSWORD not set")
        return cls(email, password, client)

    def _request(self, data: dict[str, str]) -> None:
        resp = self.client.post(config.ACLED_TOKEN_URL, data={**data, "client_id": "acled"})
        if resp.status_code in (400, 401, 403):
            raise SourceUnavailableError(f"ACLED token request refused ({resp.status_code})")
        resp.raise_for_status()
        body = resp.json()
        self.access_token = body["access_token"]
        self.refresh_token = body.get("refresh_token", self.refresh_token)
        self.expires_at = time.time() + float(body.get("expires_in", 3600)) - 60

    def token(self) -> str:
        """A valid access token, logging in or refreshing as needed."""
        if self.access_token and time.time() < self.expires_at:
            return self.access_token
        if self.refresh_token:
            try:
                self._request({"grant_type": "refresh_token", "refresh_token": self.refresh_token})
                assert self.access_token
                return self.access_token
            except (SourceUnavailableError, httpx.HTTPError):
                logger.info("ACLED refresh failed; logging in again")
        self._request(
            {
                "grant_type": "password",
                "username": self.email,
                "password": self.password,
                "scope": "authenticated",
            }
        )
        assert self.access_token
        return self.access_token


def aggregate_events(events: pd.DataFrame, iso3: str, source: str) -> pd.DataFrame:
    """Event-level rows (event_date, fatalities) -> monthly counts and fatality sums."""
    if events.empty:
        return pd.DataFrame(columns=CONFLICT_COLUMNS)
    df = events.assign(
        month=mid_month(pd.to_datetime(events["event_date"])).to_numpy(),
        fatalities=pd.to_numeric(events["fatalities"], errors="coerce").fillna(0),
    )
    out = df.groupby("month").agg(
        conflict_events=("event_date", "size"), conflict_fatalities=("fatalities", "sum")
    )
    out = out.reset_index()
    out.insert(0, "iso3", iso3)
    out["conflict_source"] = source
    return out[CONFLICT_COLUMNS]


def fetch_api(
    auth: AcledAuth, iso3: str, start: str = config.HISTORY_START, page_size: int = 5000
) -> pd.DataFrame:
    """Page through the ACLED API for one country and aggregate to months."""
    name = str(reference.countries().set_index("iso3").loc[iso3, "name"])
    folder = raw_dir("acled_api")
    rows: list[dict[str, object]] = []
    page = 1
    while True:
        resp = auth.client.get(
            config.ACLED_API_URL,
            params={
                "_format": "json",
                "country": name,
                "event_date": f"{start}-01|{pd.Timestamp.today():%Y-%m-%d}",
                "event_date_where": "BETWEEN",
                "fields": "event_date|fatalities|iso",
                "limit": page_size,
                "page": page,
            },
            headers={"Authorization": f"Bearer {auth.token()}"},
        )
        if resp.status_code in (401, 403):
            raise SourceUnavailableError(f"ACLED API refused access ({resp.status_code})")
        resp.raise_for_status()
        body = resp.json()
        write_json(folder / f"{iso3.lower()}_p{page}.json", body)
        data = body.get("data") or []
        rows.extend(data)
        if len(data) < page_size:
            break
        page += 1
    return aggregate_events(
        pd.DataFrame(rows, columns=["event_date", "fatalities"]), iso3, "acled_api"
    )


def parse_hdx_aggregates(path: Path, iso3: str, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Parse ACLED's HDX country-month file (csv or xlsx; columns detected by name)."""
    if path.suffix.lower() in {".xlsx", ".xls"}:
        sheets = pd.ExcelFile(path).sheet_names
        df = pd.read_excel(path, sheet_name="Data" if "Data" in sheets else 0)
    else:
        df = pd.read_csv(path)
    df.columns = [str(c).strip().lower() for c in df.columns]
    df = df[~df.iloc[:, 0].astype(str).str.startswith("#")]  # HXL row, if present
    month = df["month"].astype(str).str.strip().str.lower()
    month_num = pd.to_numeric(month, errors="coerce").fillna(month.map(_MONTHS))
    events_col = next(c for c in df.columns if c in {"events", "event_count", "number of events"})
    stamp = pd.to_datetime(
        {"year": pd.to_numeric(df["year"], errors="coerce"), "month": month_num, "day": 15},
        errors="coerce",
    )
    out = pd.DataFrame(
        {
            "month": stamp,
            "events": pd.to_numeric(df[events_col], errors="coerce").fillna(0),
            "fatalities": (
                pd.to_numeric(df["fatalities"], errors="coerce").fillna(0)
                if "fatalities" in df.columns
                else 0.0
            ),
        }
    ).dropna(subset=["month"])
    if as_of is not None:  # the month of the download is still being filled in
        out = out[out["month"] < pd.Timestamp(as_of).to_period("M").to_timestamp()]
    # Older files were split by admin area / event type: sum to country-month.
    monthly = out.groupby("month", as_index=False).agg(
        conflict_events=("events", "sum"), conflict_fatalities=("fatalities", "sum")
    )
    monthly.insert(0, "iso3", iso3)
    monthly["conflict_source"] = "acled_hdx"
    return monthly[CONFLICT_COLUMNS]


def _today() -> pd.Timestamp:
    return pd.Timestamp.today()


def fetch_hdx(client: httpx.Client, iso3: str) -> pd.DataFrame:
    """Download and parse ACLED's aggregated country-month data from HDX."""
    packages = hdx.search_packages(client, config.ACLED_HDX_ORGANIZATION, iso3, "conflict")
    tables = [r for p in packages for r in hdx.resources_of(p) if r.format in {"CSV", "XLSX"}]
    # Current naming: one file per event family; older datasets had one "conflict" file.
    resources = [r for r in tables if "political_violence" in r.name.lower()] or [
        r for r in tables if "conflict" in (r.url + r.name).lower()
    ]
    if not resources:
        raise SourceUnavailableError(f"No ACLED aggregate on HDX for {iso3}")
    res = resources[0]
    path = download(client, res.url, raw_dir("acled_hdx") / f"{iso3.lower()}_{Path(res.url).name}")
    return parse_hdx_aggregates(path, iso3, as_of=_today())


def ingest(countries: Sequence[str], client: httpx.Client | None = None) -> pd.DataFrame:
    """API → HDX → nothing. Returns an empty frame when conflict data is unavailable."""
    client = client or http_client()
    try:
        with ingestion_run("acled_api") as run:
            auth = AcledAuth.from_env(client)
            df = pd.concat([fetch_api(auth, c) for c in countries], ignore_index=True)
            run.rows = len(df)
    except SourceUnavailableError as exc:
        logger.warning("ACLED API unavailable (%s); trying HDX aggregates", exc)
        try:
            with ingestion_run("acled_hdx") as run:
                frames = []
                for c in countries:
                    try:
                        frames.append(fetch_hdx(client, c))
                    except SourceUnavailableError as missing:
                        run.details.setdefault("missing", []).append(c)
                        logger.warning("%s", missing)
                if not frames:
                    raise SourceUnavailableError("No ACLED aggregates on HDX for any country")
                df = pd.concat(frames, ignore_index=True)
                run.rows = len(df)
        except (SourceUnavailableError, httpx.HTTPError) as exc2:
            logger.warning(
                "Conflict data unavailable (%s); conflict features will be dropped", exc2
            )
            df = pd.DataFrame(columns=CONFLICT_COLUMNS)
    save_interim(df, "conflict_monthly")
    return df


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ACLED connector (OAuth API, HDX fallback)")
    parser.add_argument("--probe", action="store_true", help="print the live schema and exit")
    parser.add_argument("--countries", default="KEN")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    df = ingest([c.strip().upper() for c in args.countries.split(",")])
    if args.probe:
        describe(df, "ACLED monthly conflict")
    else:
        print(df.tail())


if __name__ == "__main__":
    main()
