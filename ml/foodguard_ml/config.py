"""Central configuration for the ML pipeline.

Everything that changes *what* the system models (countries, commodities, horizons,
thresholds, publication lags) lives here, so scaling from the MVP to 50+ countries is
a config change rather than a code change.

The real-data country list is chosen from `docs/coverage.csv`, not guessed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ML_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
MANUAL_DIR = DATA_DIR / "manual"
ARTEFACTS_DIR = ML_ROOT / "artefacts"
REPO_ROOT = ML_ROOT.parent
DOCS_DIR = REPO_ROOT / "docs"

COMMODITIES: tuple[str, ...] = ("rice", "wheat", "maize", "vegetable_oil")
COMMODITY_LABELS: dict[str, str] = {
    "rice": "Rice",
    "wheat": "Wheat",
    "maize": "Maize",
    "vegetable_oil": "Vegetable oil",
}

HORIZONS_MONTHS: tuple[int, ...] = (1, 3)
SPIKE_HORIZON_MONTHS = 3
RANDOM_SEED = 42


@dataclass(frozen=True)
class AlpsBands:
    """ALPS-style band thresholds on the standardised price deviation.

    Normal < stress, Stress [stress, alert), Alert [alert, crisis), Crisis >= crisis.
    Values are from PROMPT.md §5.1. NOT yet checked against WFP's ALPS Technical Guidance
    Note (2014): the WFP manuals host was unreachable from the build environment. See
    docs/FEATURES.md ("ALPS labels") for what to verify.
    """

    stress: float = 0.25
    alert: float = 1.0
    crisis: float = 2.0


ALPS = AlpsBands()
ALPS_BAND_NAMES: tuple[str, ...] = ("Normal", "Stress", "Alert", "Crisis")


@dataclass(frozen=True)
class AlpsFit:
    """How the expected seasonal trend is fitted for the ALPS indicator.

    For month m the trend is an OLS fit of log price on an intercept, a polynomial time
    trend and calendar-month dummies, using only observed (not imputed) months in the
    ``window`` months *before* m. The indicator is (log p_m - fitted_m) / residual SD.
    """

    window_months: int = 60
    min_observations: int = 36
    min_per_calendar_month: int = 2
    trend_degree: int = 1


ALPS_FIT = AlpsFit()


@dataclass(frozen=True)
class CoverageRule:
    """A series qualifies for modelling only if it meets both limits."""

    min_months: int = 60
    max_missing_share: float = 0.20
    max_ffill_months: int = 2


COVERAGE = CoverageRule()

# Publication lag in months per feature group: a feature for origin month t may only use
# source data dated <= t - lag. Enforced by the feature builder (Phase 2).
PUBLICATION_LAG_MONTHS: dict[str, int] = {
    "price_history": 0,
    "seasonality": 0,
    "international": 1,
    "fuel": 1,
    "fertiliser": 1,
    "exchange_rate": 0,
    "weather": 1,
    "conflict": 1,
    "fao_food_price_index": 1,
    "data_quality": 0,
}
# Annual structural data (FAOSTAT): an origin in year Y uses year Y - 2. FAOSTAT publishes
# year Y around the end of Y + 1, so "the previous complete year" as it was available at
# the time is Y - 2; using Y - 1 would leak data that was not yet published.
STRUCTURAL_YEAR_LAG = 2

# Weather anomalies: same-calendar-month climatology from *earlier years only* (expanding),
# so an anomaly never depends on later weather. Needs this many earlier years; weather is
# fetched from 1991 so anomalies exist for the whole 2010+ panel.
WEATHER_HISTORY_START = "1991-01"
CLIMATE_MIN_YEARS = 10

# Seasonality context (PROMPT.md §5.3 and §11). Approximate calendars, used only as flags.
# South Asia: Kharif sown Jun–Jul, harvested Sep–Oct; Rabi sown Oct–Dec, harvested Mar–Apr
# ("General agricultural calendar; refine with local sources").
SOUTH_ASIA: tuple[str, ...] = ("AFG", "BGD", "BTN", "IND", "LKA", "MDV", "NPL", "PAK")
KHARIF_SOWING_MONTHS: tuple[int, ...] = (6, 7)
KHARIF_HARVEST_MONTHS: tuple[int, ...] = (9, 10)
RABI_SOWING_MONTHS: tuple[int, ...] = (10, 11, 12)
RABI_HARVEST_MONTHS: tuple[int, ...] = (3, 4)
# Generic lean season (months before the main harvest when household stocks run low).
# Approximate, from general knowledge of FEWS NET-style seasonal calendars; refine per
# country with local sources. Countries not listed get lean_season = 0.
LEAN_SEASON_MONTHS: dict[str, tuple[int, ...]] = {
    "NER": (6, 7, 8, 9),
    "MLI": (6, 7, 8, 9),
    "BFA": (6, 7, 8, 9),
    "TCD": (6, 7, 8, 9),
    "NGA": (6, 7, 8),
    "ETH": (6, 7, 8, 9),
    "SSD": (5, 6, 7, 8),
    "MWI": (11, 12, 1, 2, 3),
    "ZMB": (11, 12, 1, 2, 3),
    "MOZ": (11, 12, 1, 2, 3),
}

# International reference price (Pink Sheet column) for each commodity.
INTL_SERIES: dict[str, str] = {
    "rice": "intl_rice",
    "wheat": "intl_wheat",
    "maize": "intl_maize",
    "vegetable_oil": "intl_palm_oil",
}

# ---------------------------------------------------------------------------- models
MODEL_NAME = "foodguard-global"  # pooled model across countries and commodities
POINT_MODEL = os.getenv("FOODGUARD_POINT_MODEL", "lightgbm")  # model whose p50 is published
INTERVAL_ALPHA = 0.2  # 80 % prediction interval (p10–p90)
QUANTILES: tuple[float, float, float] = (0.1, 0.5, 0.9)
SPIKE_THRESHOLD = 0.5  # operating threshold for precision/recall and lead time
ISOTONIC_MIN_POSITIVES = 200  # else Platt scaling (PROMPT.md §5.2)
STL_Z_THRESHOLD = 3.0  # |STL residual z| at or above this flags an anomaly
ISOLATION_CONTAMINATION = 0.02  # share of training months the Isolation Forest treats as unusual
RISK_WORDS: tuple[tuple[float, str], ...] = ((0.6, "high"), (0.3, "moderate"), (0.0, "low"))


@dataclass(frozen=True)
class BacktestConfig:
    """Rolling-origin back-test (PROMPT.md §5.4)."""

    first_origin: str = "2015-01"
    step_months: int = 6  # a new origin every 6 months
    gap_months: int = 3  # training rows end 3 months before the origin (targets known)
    holdout_months: int = 24  # final hold-out, never used for tuning
    validation_months: int = 12  # end of each training window: conformal + calibration
    tune_trials: int = int(os.getenv("FOODGUARD_TUNE_TRIALS", "20"))
    models: tuple[str, ...] = (
        "seasonal_naive",
        "elastic_net",
        "random_forest",
        "xgboost",
        "lightgbm",
        "lightgbm_per_commodity",
    )


BACKTEST = BacktestConfig()

# MLflow: a local file store by default (the compose `mlflow` service shows the same folder).
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", (ML_ROOT / "mlruns").as_uri())

# Price the models work on: "local" (default, PROMPT.md §4.9) or "usd".
PRICE_CURRENCY = os.getenv("FOODGUARD_PRICE_CURRENCY", "local")
FEATURE_SET = "v1"


@dataclass(frozen=True)
class Country:
    """A country the pipeline models."""

    iso3: str
    name: str
    region: str


# Synthetic Demo Mode panel (Section 4.8): 6 example countries.
DEMO_COUNTRIES: tuple[Country, ...] = (
    Country("IND", "India", "South Asia"),
    Country("BGD", "Bangladesh", "South Asia"),
    Country("PAK", "Pakistan", "South Asia"),
    Country("KEN", "Kenya", "East Africa"),
    Country("ETH", "Ethiopia", "East Africa"),
    Country("NGA", "Nigeria", "West Africa"),
)


# Real-data candidates: India, South Asia and East Africa first (PROMPT.md §4.9), plus
# other countries with long WFP histories. The *modelled* set is whatever passes the
# coverage rule in docs/coverage.csv; override the candidates with FOODGUARD_COUNTRIES.
# Scaling to 50+ countries = adding ISO3 codes here (all must exist in countries.csv).
CANDIDATE_COUNTRIES: tuple[str, ...] = (
    "IND", "BGD", "PAK", "NPL", "LKA", "AFG", "MMR",
    "KEN", "ETH", "UGA", "TZA", "RWA", "SOM", "SSD",
    "MWI", "NGA", "NER", "MLI", "YEM", "PHL",
)  # fmt: skip


@dataclass
class PipelineConfig:
    """Run-time switches for one pipeline run."""

    demo_mode: bool = True
    price_currency: str = PRICE_CURRENCY  # "local" (default) or "usd"
    countries: list[str] = field(default_factory=lambda: [c.iso3 for c in DEMO_COUNTRIES])
    commodities: list[str] = field(default_factory=lambda: list(COMMODITIES))


# ---------------------------------------------------------------------------- sources
# Endpoints are configurable (env vars) because publishers move files. Connectors look up
# download links through these entry points instead of hard-coding file URLs where the
# source offers an index (HDX CKAN API).
HDX_API = os.getenv("HDX_API", "https://data.humdata.org/api/3/action")
WFP_HDX_ORGANIZATION = "wfp"
ACLED_HDX_ORGANIZATION = "acled"

# World Bank Pink Sheet monthly history. The World Bank republishes the workbook under a
# new address from time to time and leaves the old copies online, frozen. So we know
# several addresses and use whichever copy the server says was modified most recently
# (Last-Modified). PINKSHEET_URL, if set, is used alone. The probe locates the sheet and
# header row instead of assuming them.
_PINKSHEET_DOCS = "https://thedocs.worldbank.org/en/doc/"
PINKSHEET_URLS: tuple[str, ...] = tuple(
    [u for u in [os.getenv("PINKSHEET_URL", "")] if u]
    or [
        _PINKSHEET_DOCS + d + "/related/CMO-Historical-Data-Monthly.xlsx"
        for d in (
            "74e8be41ceb20fa0da750cda2f6b9e4e-0050012026",  # updated monthly in 2026
            "18675f1d1639c7a34d463f59263ba0a2-0050012025",
            "5d903e848db1d1b83e0ec8f744e55570-0350012021",  # frozen in January 2025
        )
    ]
)
PINKSHEET_URL = PINKSHEET_URLS[0]  # kept for callers that need one address
# Pink Sheet column (prefix, case-insensitive) -> our driver name.
PINKSHEET_SERIES: dict[str, str] = {
    "crude oil, brent": "brent",
    "urea": "urea",
    "rice, thai 5%": "intl_rice",
    "wheat, us hrw": "intl_wheat",
    "maize": "intl_maize",
    "palm oil": "intl_palm_oil",
    "soybean oil": "intl_soybean_oil",
}

FAOSTAT_BULK = os.getenv("FAOSTAT_BULK", "https://bulks-faostat.fao.org/production")
FAOSTAT_FILES: dict[str, str] = {
    "production": "Production_Crops_Livestock_E_All_Data_(Normalized).zip",
    "trade": "Trade_CropsLivestock_E_All_Data_(Normalized).zip",
}
# FAOSTAT item codes per canonical commodity (production uses primary crops; trade uses
# the same codes where FAOSTAT reports them).
FAOSTAT_ITEMS: dict[str, tuple[int, ...]] = {
    "rice": (27,),  # Rice (paddy)
    "wheat": (15,),  # Wheat
    "maize": (56,),  # Maize (corn)
    "vegetable_oil": (257, 237, 268),  # Palm oil, Soya bean oil, Sunflower-seed oil
}
# Trade item codes, checked against the live bulk file (probe, 2026-12-16). Rice trade
# uses item 30, "Rice, paddy (rice milled equivalent)": FAOSTAT's total of paddy, husked,
# milled and broken rice, expressed as milled rice. Adding items 27/28/31/32 to it would
# count rice twice.
FAOSTAT_TRADE_ITEMS: dict[str, tuple[int, ...]] = {
    "rice": (30,),
    "wheat": (15,),
    "maize": (56,),
    "vegetable_oil": (257, 237, 268),
}
# Production reports rice as paddy (item 27); trade reports it as milled equivalent. To
# put both on one footing, paddy is converted with FAO's conventional milling rate of
# about two thirds (an approximation: actual rates vary by country and year).
RICE_MILLED_PER_PADDY = 0.667
FAOSTAT_ELEMENTS: dict[str, int] = {"production": 5510, "imports": 5610, "exports": 5910}
# FAO Food Price Index (monthly), linked from fao.org/worldfoodsituation/foodpricesindex.
# The file keeps this address between releases (checked 2026-12-16); only a "?sfvrsn="
# version suffix changes, and the address works without it. Override if FAO moves it.
FAO_FFPI_DEFAULT_URL = (
    "https://www.fao.org/media/docs/worldfoodsituationlibraries/wfs-library/"
    "food_price_indices_data.csv"
)
FAO_FFPI_URL = os.getenv("FAO_FFPI_URL") or FAO_FFPI_DEFAULT_URL

WDI_API = os.getenv("WDI_API", "https://api.worldbank.org/v2")
WDI_FX_INDICATOR = "PA.NUS.FCRF"  # Official exchange rate (LCU per US$, period average)

OPEN_METEO_ARCHIVE = os.getenv(
    "OPEN_METEO_ARCHIVE", "https://archive-api.open-meteo.com/v1/archive"
)
ERA5_DATASET = "reanalysis-era5-single-levels-monthly-means"

ACLED_TOKEN_URL = os.getenv("ACLED_TOKEN_URL", "https://acleddata.com/oauth/token")
ACLED_API_URL = os.getenv("ACLED_API_URL", "https://acleddata.com/api/acled/read")

HTTP_TIMEOUT_S = float(os.getenv("FOODGUARD_HTTP_TIMEOUT", "120"))
HTTP_USER_AGENT = "FoodGuardAI-research-prototype/0.1"

# First month of the modelled history.
HISTORY_START = "2010-01"

# Market-level detail: months of market prices kept per series (the latest ones).
MARKET_MONTHS = 60
