"""Central configuration for the ML pipeline.

Everything that changes *what* the system models (countries, commodities, horizons,
thresholds, publication lags) lives here, so scaling from the MVP to 50+ countries is
a config change rather than a code change.

Phase 0 holds the fixed parts of the spec. The real-data country list is chosen in
Phase 1 from `docs/coverage.csv`, not guessed.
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
    To be verified against WFP's ALPS technical guidance note in Phase 2.
    """

    stress: float = 0.25
    alert: float = 1.0
    crisis: float = 2.0


ALPS = AlpsBands()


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
# Annual structural data (FAOSTAT) is joined from the previous completed year only.
STRUCTURAL_YEAR_LAG = 1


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
    price_currency: str = "local"  # "local" (default) or "usd"
    countries: list[str] = field(default_factory=lambda: [c.iso3 for c in DEMO_COUNTRIES])
    commodities: list[str] = field(default_factory=lambda: list(COMMODITIES))


# ---------------------------------------------------------------------------- sources
# Endpoints are configurable (env vars) because publishers move files. Connectors look up
# download links through these entry points instead of hard-coding file URLs where the
# source offers an index (HDX CKAN API).
HDX_API = os.getenv("HDX_API", "https://data.humdata.org/api/3/action")
WFP_HDX_ORGANIZATION = "wfp"
ACLED_HDX_ORGANIZATION = "acled"

# World Bank Pink Sheet monthly history. The file URL changes occasionally; override with
# PINKSHEET_URL. The probe locates the sheet and header row instead of assuming them.
PINKSHEET_URL = os.getenv(
    "PINKSHEET_URL",
    "https://thedocs.worldbank.org/en/doc/5d903e848db1d1b83e0ec8f744e55570-0350012021/"
    "related/CMO-Historical-Data-Monthly.xlsx",
)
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
FAOSTAT_ELEMENTS: dict[str, int] = {"production": 5510, "imports": 5610, "exports": 5910}
# FAO Food Price Index (monthly). FAO publishes it as a CSV on the World Food Situation
# page; the URL changes with each release, so it must be configured (or placed manually).
FAO_FFPI_URL = os.getenv("FAO_FFPI_URL", "")

WDI_API = os.getenv("WDI_API", "https://api.worldbank.org/v2")
WDI_FX_INDICATOR = "PA.NUS.FCRF"  # Official exchange rate (LCU per US$, period average)

OPEN_METEO_ARCHIVE = os.getenv(
    "OPEN_METEO_ARCHIVE", "https://archive-api.open-meteo.com/v1/archive"
)
ERA5_DATASET = "reanalysis-era5-single-levels-monthly-means"
CLIMATOLOGY_YEARS = (1991, 2020)

ACLED_TOKEN_URL = os.getenv("ACLED_TOKEN_URL", "https://acleddata.com/oauth/token")
ACLED_API_URL = os.getenv("ACLED_API_URL", "https://acleddata.com/api/acled/read")

HTTP_TIMEOUT_S = float(os.getenv("FOODGUARD_HTTP_TIMEOUT", "60"))
HTTP_USER_AGENT = "FoodGuardAI-research-prototype/0.1"

# First month of the modelled history.
HISTORY_START = "2010-01"
