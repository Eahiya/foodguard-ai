"""Connector parsers and API flows, against fixture files in the documented formats.

These do not touch the network. Live formats are checked with each connector's
``--probe`` on a machine that can reach the sources (see docs/DATA_SOURCES.md).
"""

import io
import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import pytest
from openpyxl import Workbook

from foodguard_ml import config
from foodguard_ml.ingest import acled, faostat, fpma, fx, pinksheet, weather, wfp_hdx
from foodguard_ml.ingest.base import SourceUnavailableError


def _json_transport(routes: dict[str, Any]) -> httpx.MockTransport:
    """Answer requests whose URL contains a key with that key's JSON (or callable)."""

    def handler(request: httpx.Request) -> httpx.Response:
        for fragment, body in routes.items():
            if fragment in str(request.url):
                return body(request) if callable(body) else httpx.Response(200, json=body)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


# ------------------------------------------------------------------ WFP / HDX
def test_wfp_csv_parse_drops_hxl_row_and_keeps_columns(fixtures: Path) -> None:
    obs = wfp_hdx.parse_price_csv(fixtures / "wfp_food_prices_ind.csv", "ind")
    assert list(obs.columns) == wfp_hdx.OBSERVATION_COLUMNS
    assert (obs["iso3"] == "IND").all()
    assert len(obs) == 6  # HXL row and the row without a price are dropped
    assert obs["date"].dtype.kind == "M"
    assert obs["price"].notna().all()
    assert "Onions" in set(obs["commodity"])  # mapping to our commodities happens later


def test_wfp_resource_lookup_uses_ckan(fixtures: Path) -> None:
    package = {
        "name": "wfp-food-prices-for-india",
        "resources": [
            {"name": "QuickCharts", "format": "CSV", "url": "https://x/qc_wfp_food_prices_ind.csv"},
            {"name": "Prices", "format": "CSV", "url": "https://x/wfp_food_prices_ind.csv"},
        ],
    }
    client = httpx.Client(
        transport=_json_transport(
            {"package_search": {"success": True, "result": {"results": [package]}}}
        )
    )
    res = wfp_hdx.find_price_csv(client, "IND")
    assert res.url.endswith("/wfp_food_prices_ind.csv")


def test_wfp_lookup_raises_unavailable_when_no_dataset() -> None:
    client = httpx.Client(
        transport=_json_transport({"package_search": {"success": True, "result": {"results": []}}})
    )
    with pytest.raises(SourceUnavailableError):
        wfp_hdx.find_price_csv(client, "XXX")


# ------------------------------------------------------------------ Pink Sheet
def _pinksheet_workbook(path: Path) -> None:
    wb = Workbook()
    notes = wb.active
    notes.title = "Index"
    notes.append(["World Bank Commodity Price Data (The Pink Sheet)"])
    ws = wb.create_sheet("Monthly Prices")
    ws.append(["World Bank Commodity Price Data"])
    ws.append(["monthly prices in nominal US dollars"])
    ws.append([])
    ws.append([None, "Crude oil, average", "Crude oil, Brent", "Urea ", "Rice, Thai 5% ",
               "Wheat, US HRW", "Maize", "Palm oil", "Soybean oil"])  # fmt: skip
    ws.append(
        [None, "($/bbl)", "($/bbl)", "($/mt)", "($/mt)", "($/mt)", "($/mt)", "($/mt)", "($/mt)"]
    )
    ws.append(["2024M01", 78.0, 80.1, 330, 650, 280, 210, 900, 1000])
    ws.append(["2024M02", 79.0, 81.7, "…", 640, 275, 200, 910, 990])
    wb.save(path)


def test_pinksheet_locates_sheet_header_and_dates(tmp_path: Path) -> None:
    path = tmp_path / "cmo.xlsx"
    _pinksheet_workbook(path)
    layout = pinksheet.locate_layout(path)
    assert layout.sheet == "Monthly Prices"
    assert layout.header_row == 3
    assert layout.date_col == 0

    df = pinksheet.parse_workbook(path)
    assert list(df["month"]) == [pd.Timestamp("2024-01-15"), pd.Timestamp("2024-02-15")]
    assert df.loc[0, "brent"] == pytest.approx(80.1)  # Brent, not the "average" column
    assert df.loc[1, "intl_rice"] == 640
    assert pd.isna(df.loc[1, "urea"])  # non-numeric cell -> NaN
    assert set(config.PINKSHEET_SERIES.values()) <= set(df.columns)


# ------------------------------------------------------------------ FAOSTAT
def _faostat_zip(path: Path, rows: list[dict[str, object]], name: str) -> None:
    buf = io.StringIO()
    pd.DataFrame(rows).to_csv(buf, index=False)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(f"{name}_E_All_Data_(Normalized).csv", buf.getvalue().encode("latin-1"))


def _row(
    m49: str, item_code: str, item: str, element: int, year: int, value: float
) -> dict[str, object]:
    return {
        "Area Code": 100, "Area Code (M49)": m49, "Area": "Bangladesh",
        "Item Code": item_code, "Item": item, "Element Code": element, "Element": "x",
        "Year Code": year, "Year": year, "Unit": "t", "Value": value, "Flag": "A",
    }  # fmt: skip


def test_faostat_import_dependency(tmp_path: Path) -> None:
    prod = tmp_path / "prod.zip"
    trade = tmp_path / "trade.zip"
    _faostat_zip(prod, [
        _row("'050", "'15", "Wheat", 5510, 2022, 1_000_000),
        _row("'356", "'15", "Wheat", 5510, 2022, 9_999),  # other country, filtered out
    ], "Production_Crops_Livestock")  # fmt: skip
    _faostat_zip(trade, [
        _row("'050", "'15", "Wheat", 5610, 2022, 6_000_000),
        _row("'050", "'15", "Wheat", 5910, 2022, 0),
    ], "Trade_CropsLivestock")  # fmt: skip
    p = faostat.read_normalized_zip(prod, {50})
    t = faostat.read_normalized_zip(trade, {50})
    annual = faostat.import_dependency(p, t)
    wheat = annual[(annual["commodity"] == "wheat") & (annual["iso3"] == "BGD")].iloc[0]
    assert wheat["import_dependency"] == pytest.approx(6 / 7)
    assert wheat["year"] == 2022


def test_faostat_rice_uses_milled_equivalent_trade_once(tmp_path: Path) -> None:
    """Rice trade counts item 30 only, and paddy production is converted to milled rice."""
    prod = tmp_path / "prod.zip"
    trade = tmp_path / "trade.zip"
    _faostat_zip(prod, [
        _row("'050", "27", "Rice", 5510, 2022, 3_000_000),  # paddy
        _row("159.03", "27", "Rice", 5510, 2022, 5),  # FAO grouping: non-integer code
    ], "Production_Crops_Livestock")  # fmt: skip
    _faostat_zip(trade, [
        _row("'050", "30", "Rice, paddy (rice milled equivalent)", 5610, 2022, 1_000_000),
        _row("'050", "31", "Rice, milled", 5610, 2022, 900_000),  # part of item 30
        _row("'050", "30", "Rice, paddy (rice milled equivalent)", 5910, 2022, 0),
    ], "Trade_CropsLivestock")  # fmt: skip
    p = faostat.read_normalized_zip(prod, {50})
    t = faostat.read_normalized_zip(trade, {50})
    assert set(p["m49"]) == {50}
    annual = faostat.import_dependency(p, t)
    rice = annual[(annual["commodity"] == "rice") & (annual["iso3"] == "BGD")].iloc[0]
    milled = 3_000_000 * config.RICE_MILLED_PER_PADDY
    assert rice["imports"] == pytest.approx(1_000_000)
    assert rice["import_dependency"] == pytest.approx(1_000_000 / (milled + 1_000_000))


def test_faostat_reader_skips_chunks_without_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A chunk with no matching area must not bring back empty rows (pandas 3)."""
    path = tmp_path / "prod.zip"
    rows = [_row("'004", "15", "Wheat", 5510, 2000 + i, 1.0) for i in range(5)]
    rows.append(_row("'050", "15", "Wheat", 5510, 2022, 7.0))
    _faostat_zip(path, rows, "Production_Crops_Livestock")
    orig = pd.read_csv

    def small_chunks(*args: Any, **kwargs: Any) -> Any:
        kwargs["chunksize"] = 2
        return orig(*args, **kwargs)

    monkeypatch.setattr(pd, "read_csv", small_chunks)
    df = faostat.read_normalized_zip(path, {50})
    assert len(df) == 1 and df["Year"].tolist() == [2022]


def test_ffpi_parse_finds_header(fixtures: Path) -> None:
    df = faostat.parse_ffpi_csv(fixtures / "ffpi.csv")
    assert list(df["month"]) == [pd.Timestamp("2024-01-15"), pd.Timestamp("2024-02-15")]
    assert df["ffpi"].tolist() == [118.0, 117.4]


# ------------------------------------------------------------------ FX
def test_implied_fx_is_median_price_over_usdprice(fixtures: Path) -> None:
    obs = wfp_hdx.parse_price_csv(fixtures / "wfp_food_prices_ind.csv", "IND")
    rates = fx.implied_fx(obs)
    jan = rates[rates["month"] == pd.Timestamp("2020-01-15")]["fx_implied"].iloc[0]
    expected = pd.Series([34 / 0.4783, 38 / 0.5345, 27 / 0.3798, 120 / 1.688, 40 / 0.5627]).median()
    assert jan == pytest.approx(expected)
    feb = rates[rates["month"] == pd.Timestamp("2020-02-15")]["fx_implied"].iloc[0]
    assert feb == pytest.approx(35 / 0.4895)  # row without usdprice ignored


def test_wdi_parse() -> None:
    payload = [
        {"page": 1},
        [
            {"countryiso3code": "IND", "date": "2023", "value": 82.6},
            {"countryiso3code": "IND", "date": "2024", "value": None},
        ],
    ]
    df = fx.parse_wdi(payload)
    assert df.to_dict("records") == [{"iso3": "IND", "year": 2023, "fx_official": 82.6}]
    assert fx.parse_wdi([{"message": "error"}]).empty


# ------------------------------------------------------------------ Weather
def test_open_meteo_monthly_aggregation() -> None:
    days = pd.date_range("2024-01-01", "2024-02-10", freq="D")
    payload = {
        "daily": {
            "time": [d.strftime("%Y-%m-%d") for d in days],
            "precipitation_sum": [1.0] * len(days),
            "temperature_2m_mean": [20.0] * 31 + [10.0] * 10,
        }
    }
    df = weather.parse_open_meteo(payload, "IND")
    assert len(df) == 1  # incomplete February dropped
    row = df.iloc[0]
    assert row["month"] == pd.Timestamp("2024-01-15")
    assert row["precip_mm"] == pytest.approx(31.0)
    assert row["temp_c"] == pytest.approx(20.0)
    assert row["weather_source"] == "open_meteo"


def test_weather_falls_back_to_open_meteo_without_cds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CDSAPI_KEY", raising=False)
    monkeypatch.setattr(weather, "era5_configured", lambda: False)
    days = pd.date_range("2024-01-01", "2024-01-31", freq="D")
    payload = {
        "daily": {
            "time": [d.strftime("%Y-%m-%d") for d in days],
            "precipitation_sum": [0.5] * 31,
            "temperature_2m_mean": [25.0] * 31,
        }
    }
    client = httpx.Client(transport=_json_transport({"archive": payload}))
    df = weather.ingest(["IND"], client)
    assert (df["weather_source"] == "open_meteo").all()
    assert (config.INTERIM_DIR / "weather_monthly.parquet").exists()


# ------------------------------------------------------------------ ACLED
def test_acled_oauth_login_refresh_and_paging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACLED_EMAIL", "me@example.org")
    monkeypatch.setenv("ACLED_PASSWORD", "pw")
    grants: list[str] = []

    def token(request: httpx.Request) -> httpx.Response:
        form = dict(x.split("=", 1) for x in request.content.decode().split("&"))
        grants.append(form["grant_type"])
        assert form["client_id"] == "acled"
        expires = 0 if len(grants) == 1 else 3600  # first token expires immediately
        return httpx.Response(
            200,
            json={"access_token": f"t{len(grants)}", "refresh_token": "r", "expires_in": expires},
        )

    pages = {
        1: [{"event_date": "2023-01-03", "fatalities": "2"}] * 2,
        2: [{"event_date": "2023-02-01", "fatalities": "0"}],
    }

    def read(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"].startswith("Bearer t")
        page = int(request.url.params["page"])
        return httpx.Response(200, json={"success": True, "data": pages[page]})

    client = httpx.Client(transport=_json_transport({"oauth/token": token, "acled/read": read}))
    auth = acled.AcledAuth.from_env(client)
    df = acled.fetch_api(auth, "KEN", page_size=2)
    assert grants[0] == "password" and "refresh_token" in grants[1:]
    assert df["conflict_events"].tolist() == [2, 1]
    assert df["conflict_fatalities"].tolist() == [4, 0]
    assert (df["conflict_source"] == "acled_api").all()


def test_acled_without_credentials_falls_back_to_hdx(
    fixtures: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ACLED_EMAIL", raising=False)
    package = {
        "name": "kenya-acled-data",
        "resources": [
            {"name": "Conflict data", "format": "CSV", "url": "https://x/conflict_data_ken.csv"}
        ],
    }

    def file(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=(fixtures / "acled_hdx_ken.csv").read_bytes())

    client = httpx.Client(
        transport=_json_transport(
            {
                "package_search": {"success": True, "result": {"results": [package]}},
                "conflict_data_ken.csv": file,
            }
        )
    )
    df = acled.ingest(["KEN"], client)
    assert df["conflict_source"].unique().tolist() == ["acled_hdx"]
    jan = df[df["month"] == pd.Timestamp("2023-01-15")].iloc[0]
    assert jan["conflict_events"] == 15 and jan["conflict_fatalities"] == 1


def test_acled_unavailable_everywhere_returns_empty(
    monkeypatch: pytest.MonkeyPatch, isolated_data_dirs: Path
) -> None:
    monkeypatch.delenv("ACLED_EMAIL", raising=False)
    client = httpx.Client(
        transport=_json_transport({"package_search": {"success": True, "result": {"results": []}}})
    )
    df = acled.ingest(["KEN"], client)
    assert df.empty
    assert list(df.columns) == acled.CONFLICT_COLUMNS
    log = (isolated_data_dirs / "runs.jsonl").read_text().splitlines()
    runs = [json.loads(line) for line in log]
    assert [(r["source"], r["status"]) for r in runs] == [
        ("acled_api", "unavailable"),
        ("acled_hdx", "unavailable"),
    ]


# ------------------------------------------------------------------ FPMA
def test_fpma_manual_import(fixtures: Path) -> None:
    folder = config.MANUAL_DIR / "fpma"
    folder.mkdir()
    shutil.copy(fixtures / "fpma_export.csv", folder)
    df = fpma.ingest(folder)
    assert len(df) == 3
    assert df["month"].min() == pd.Timestamp("2023-01-15")
    assert set(df["currency"]) == {"USD"}
    assert df["series"].str.contains("Thai").sum() == 2


def test_fpma_with_no_files_is_empty_not_an_error() -> None:
    folder = config.MANUAL_DIR / "fpma"
    folder.mkdir()
    assert fpma.ingest(folder).empty


def _acled_workbook(rows: list[tuple[str, int, int, int]]) -> bytes:
    """An xlsx shaped like ACLED's HDX files: a terms sheet, then a Data sheet."""
    wb = Workbook()
    tou = wb.active
    assert tou is not None
    tou.title = "TOU"
    tou.append(["Licensing"])
    tou.append(["By using ACLED data you agree to abide by the Terms of Use."])
    data = wb.create_sheet("Data")
    data.append(["Country", "Month", "Year", "Events", "Fatalities"])
    for month, year, events, fatalities in rows:
        data.append(["Kenya", month, year, events, fatalities])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_acled_hdx_current_format(monkeypatch: pytest.MonkeyPatch) -> None:
    """Political-violence file only, Data sheet, and the download month dropped."""
    monkeypatch.delenv("ACLED_EMAIL", raising=False)
    base = "https://data.humdata.org/dataset/x/resource"
    names = [
        "kenya_political_violence_events_and_fatalities_by_month-year",
        "kenya_civilian_targeting_events_and_fatalities_by_month-year",
        "kenya_demonstration_events_by_month-year",
    ]
    package = {
        "name": "kenya-acled-conflict-data",
        "resources": [
            {"name": n, "format": "XLSX", "url": f"{base}/{i}/download/{n}_as-of-16dec2026.xlsx"}
            for i, n in enumerate(names)
        ],
    }
    violence = _acled_workbook([("November", 2026, 144, 87), ("December", 2026, 38, 26)])
    other = _acled_workbook([("November", 2026, 999, 999)])
    client = httpx.Client(
        transport=_json_transport(
            {
                "package_search": {"success": True, "result": {"results": [package]}},
                "political_violence": lambda r: httpx.Response(200, content=violence),
                "civilian_targeting": lambda r: httpx.Response(200, content=other),
                "demonstration": lambda r: httpx.Response(200, content=other),
            }
        )
    )
    monkeypatch.setattr(acled, "_today", lambda: pd.Timestamp("2026-12-16"))
    df = acled.ingest(["KEN"], client)
    assert df["month"].tolist() == [pd.Timestamp("2026-11-15")]
    assert df.iloc[0]["conflict_events"] == 144 and df.iloc[0]["conflict_fatalities"] == 87


def test_retrying_client_retries_gateway_errors_then_succeeds() -> None:
    from foodguard_ml.ingest.base import RetryingClient

    answers = iter([502, 504, 200])
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        status = next(answers)
        calls.append(status)
        return httpx.Response(status, json={"ok": status == 200})

    client = RetryingClient(transport=httpx.MockTransport(handler), backoff_s=0)
    assert client.get("https://example.org/x").json() == {"ok": True}
    assert calls == [502, 504, 200]


def test_retrying_client_does_not_retry_client_errors_and_gives_up() -> None:
    from foodguard_ml.ingest.base import RetryingClient

    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(404 if "missing" in str(request.url) else 503)

    client = RetryingClient(transport=httpx.MockTransport(handler), retries=2, backoff_s=0)
    assert client.get("https://example.org/missing").status_code == 404
    assert len(calls) == 1
    assert client.get("https://example.org/down").status_code == 503
    assert len(calls) == 4  # 1 + (1 try + 2 retries)


def test_pinksheet_uses_the_most_recently_modified_copy() -> None:
    modified = {
        "https://x.test/old.xlsx": "Fri, 03 Jan 2025 21:53:39 GMT",
        "https://x.test/new.xlsx": "Wed, 02 Dec 2026 20:08:47 GMT",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://x.test/gone.xlsx":
            return httpx.Response(404)
        return httpx.Response(200, headers={"last-modified": modified[url]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    urls = ["https://x.test/old.xlsx", "https://x.test/gone.xlsx", "https://x.test/new.xlsx"]
    assert pinksheet.newest_url(client, urls) == "https://x.test/new.xlsx"
    assert pinksheet.newest_url(client, ["https://x.test/only.xlsx"]) == "https://x.test/only.xlsx"
