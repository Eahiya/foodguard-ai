"""Central configuration for the ML pipeline.

Everything that changes *what* the system models (countries, commodities, horizons,
thresholds, publication lags) lives here, so scaling from the MVP to 50+ countries is
a config change rather than a code change.

Phase 0 holds the fixed parts of the spec. The real-data country list is chosen in
Phase 1 from `docs/coverage.csv`, not guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ML_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
MANUAL_DIR = DATA_DIR / "manual"
ARTEFACTS_DIR = ML_ROOT / "artefacts"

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


@dataclass
class PipelineConfig:
    """Run-time switches for one pipeline run."""

    demo_mode: bool = True
    price_currency: str = "local"  # "local" (default) or "usd"
    countries: list[str] = field(default_factory=lambda: [c.iso3 for c in DEMO_COUNTRIES])
    commodities: list[str] = field(default_factory=lambda: list(COMMODITIES))
