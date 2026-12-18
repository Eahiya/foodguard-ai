"""Assemble the harmonised tables from interim files (real data) or from Demo Mode.

Outputs (``ml/data/processed/``): ``panel.parquet``, ``global_drivers.parquet``,
``country_drivers.parquet``, ``country_annual.parquet``, ``features.parquet``,
``labels.parquet``, ``series_choices.csv``; plus the coverage report ``docs/coverage.csv``.

A build is harmonise → features → labels (PROMPT.md §5.7).

The *modelled* series are those whose coverage row qualifies (≥ 60 months, ≤ 20%
missing). The country list is therefore taken from the coverage report, not guessed.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from foodguard_ml import config
from foodguard_ml.demo import demo_markets, generate_demo
from foodguard_ml.features import build_features
from foodguard_ml.harmonise.panel import harmonise_observations, harmonise_panel
from foodguard_ml.ingest.fx import implied_fx
from foodguard_ml.labels import build_labels
from foodguard_ml.schemas import (
    COUNTRY_ANNUAL_COLUMNS,
    COUNTRY_DRIVER_COLUMNS,
    GLOBAL_DRIVER_COLUMNS,
    PANEL_COLUMNS,
)
from foodguard_ml.validation import validate_harmonised

logger = logging.getLogger(__name__)


@dataclass
class BuildResult:
    """Everything one build produces."""

    panel: pd.DataFrame  # all series, gaps filled
    coverage: pd.DataFrame
    global_drivers: pd.DataFrame
    country_drivers: pd.DataFrame
    country_annual: pd.DataFrame
    choices: pd.DataFrame = field(default_factory=pd.DataFrame)
    notes: dict[str, object] = field(default_factory=dict)
    demo: bool = False
    features: pd.DataFrame = field(default_factory=pd.DataFrame)
    labels: pd.DataFrame = field(default_factory=pd.DataFrame)
    markets: pd.DataFrame = field(default_factory=pd.DataFrame)  # MARKET_COLUMNS

    @property
    def qualified_panel(self) -> pd.DataFrame:
        """Only the series that pass the coverage rule."""
        ok = self.coverage.loc[self.coverage["qualifies"], ["iso3", "commodity"]]
        return self.panel.merge(ok, on=["iso3", "commodity"])


def _read_interim(name: str) -> pd.DataFrame | None:
    path = config.INTERIM_DIR / f"{name}.parquet"
    return pd.read_parquet(path) if path.exists() else None


def _ensure(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Add any missing contract columns (as empty) and return them in order."""
    return df.reindex(columns=columns)


def derive(result: BuildResult) -> BuildResult:
    """Add the leakage-safe features and the labels to a harmonised build (in place)."""
    result.features = build_features(
        result.panel, result.global_drivers, result.country_drivers, result.country_annual
    )
    result.labels = build_labels(result.panel)
    result.notes["feature_set"] = config.FEATURE_SET
    result.notes["price_currency"] = config.PRICE_CURRENCY
    return result


def build_demo(end_month: str | None = None) -> BuildResult:
    """Build from the synthetic generator (no files or network needed)."""
    tables = generate_demo(end_month)
    panel, coverage = harmonise_panel(tables["panel"])
    return derive(
        BuildResult(
            panel=panel,
            coverage=coverage,
            global_drivers=tables["global_drivers"],
            country_drivers=tables["country_drivers"],
            country_annual=tables["country_annual"],
            notes={"mode": "demo", "warning": "synthetic data for demonstration only"},
            demo=True,
            markets=demo_markets(tables["panel"]),
        )
    )


def build_real() -> BuildResult:
    """Build from the interim files written by the connectors."""
    obs = _read_interim("wfp_observations")
    if obs is None:
        raise FileNotFoundError("No WFP observations: run `pipeline ingest` first")
    prices = harmonise_observations(obs)
    notes: dict[str, object] = {"mode": "real", "dropped_rows": prices.dropped}

    # Global drivers: Pink Sheet + FAO Food Price Index (both optional).
    pink = _read_interim("pinksheet_monthly")
    ffpi = _read_interim("fao_ffpi")
    if pink is None:
        notes["pinksheet"] = "unavailable"
        pink = pd.DataFrame({"month": pd.Series(dtype="datetime64[ns]")})
    glob = pink.drop(columns=["source"], errors="ignore")
    if ffpi is not None:
        glob = glob.merge(ffpi, on="month", how="outer")
    else:
        notes["ffpi"] = "unavailable"
    glob["source"] = "pinksheet"
    glob = _ensure(glob, GLOBAL_DRIVER_COLUMNS)

    # Country drivers: implied FX (from WFP) + weather + conflict.
    drivers = implied_fx(obs)
    weather = _read_interim("weather_monthly")
    if weather is not None and not weather.empty:
        drivers = drivers.merge(weather, on=["iso3", "month"], how="outer")
        notes["weather"] = sorted(weather["weather_source"].unique().tolist())
    else:
        notes["weather"] = "unavailable"
    conflict = _read_interim("conflict_monthly")
    if conflict is not None and not conflict.empty:
        drivers = drivers.merge(conflict, on=["iso3", "month"], how="outer")
        notes["conflict"] = sorted(conflict["conflict_source"].unique().tolist())
    else:
        notes["conflict"] = "unavailable: conflict features dropped"
    drivers = _ensure(drivers, COUNTRY_DRIVER_COLUMNS)
    for col in ("weather_source", "conflict_source"):
        drivers[col] = drivers[col].astype("object").fillna("")

    annual = _read_interim("faostat_annual")
    if annual is None:
        notes["faostat"] = "unavailable"
        annual = pd.DataFrame(columns=COUNTRY_ANNUAL_COLUMNS)

    result = BuildResult(
        panel=prices.panel,
        coverage=prices.coverage,
        global_drivers=glob.sort_values("month").reset_index(drop=True),
        country_drivers=drivers.sort_values(["iso3", "month"]).reset_index(drop=True),
        country_annual=annual[COUNTRY_ANNUAL_COLUMNS],
        choices=prices.choices,
        notes=notes,
        markets=prices.markets,
    )
    return derive(result)


def write_outputs(
    result: BuildResult, processed: Path | None = None, docs: Path | None = None
) -> None:
    """Check the four harmonised tables (``foodguard_ml.validation``), then save them, the
    series choices and ``docs/coverage.csv``. Nothing is written if a check fails."""
    validate_harmonised(result.panel[PANEL_COLUMNS], "panel")
    validate_harmonised(result.global_drivers, "global_drivers")
    validate_harmonised(result.country_drivers, "country_drivers")
    validate_harmonised(result.country_annual, "country_annual")
    processed = processed or config.PROCESSED_DIR
    docs = docs or config.DOCS_DIR
    processed.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)
    result.panel[PANEL_COLUMNS].to_parquet(processed / "panel.parquet", index=False)
    result.global_drivers.to_parquet(processed / "global_drivers.parquet", index=False)
    result.country_drivers.to_parquet(processed / "country_drivers.parquet", index=False)
    result.country_annual.to_parquet(processed / "country_annual.parquet", index=False)
    if not result.choices.empty:
        result.choices.to_csv(processed / "series_choices.csv", index=False)
    if not result.features.empty:
        result.features.to_parquet(processed / "features.parquet", index=False)
    if not result.labels.empty:
        result.labels.to_parquet(processed / "labels.parquet", index=False)
    if not result.markets.empty:
        result.markets.to_parquet(processed / "markets.parquet", index=False)
    (processed / "build_notes.json").write_text(json.dumps(result.notes, indent=2, default=str))
    coverage = result.coverage.assign(source="demo" if result.demo else "wfp_hdx")
    # Demo coverage stays out of docs/ so the committed report always describes real data.
    name = "coverage_demo.csv" if result.demo else "coverage.csv"
    coverage.to_csv((processed if result.demo else docs) / name, index=False)
    logger.info(
        "Built %d series (%d qualify), %d panel rows",
        len(result.coverage),
        int(result.coverage["qualifies"].sum()),
        len(result.panel),
    )


def load_processed(processed: Path | None = None) -> BuildResult:
    """Read the last build back from disk."""
    processed = processed or config.PROCESSED_DIR
    notes = json.loads((processed / "build_notes.json").read_text())
    demo = notes.get("mode") == "demo"
    cov_path = processed / "coverage_demo.csv" if demo else config.DOCS_DIR / "coverage.csv"

    def optional(name: str) -> pd.DataFrame:
        path = processed / name
        return pd.read_parquet(path) if path.exists() else pd.DataFrame()

    return BuildResult(
        panel=pd.read_parquet(processed / "panel.parquet"),
        coverage=pd.read_csv(cov_path),
        global_drivers=pd.read_parquet(processed / "global_drivers.parquet"),
        country_drivers=pd.read_parquet(processed / "country_drivers.parquet"),
        country_annual=pd.read_parquet(processed / "country_annual.parquet"),
        notes=notes,
        demo=demo,
        features=optional("features.parquet"),
        labels=optional("labels.parquet"),
        markets=optional("markets.parquet"),
    )
