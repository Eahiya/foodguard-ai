"""Reference tables shipped with the package: countries and the WFP commodity map."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import pandas as pd


@lru_cache
def countries() -> pd.DataFrame:
    """All known countries: iso3, m49, name, region, lat/lon of a sample point (capital).

    The lat/lon is the capital city, used only as the Open-Meteo weather fallback point.
    """
    with resources.files(__package__).joinpath("countries.csv").open() as f:
        return pd.read_csv(f, dtype={"iso3": str, "m49": int})


@lru_cache
def commodity_map() -> pd.DataFrame:
    """WFP commodity name -> canonical commodity (rice, wheat, maize, vegetable_oil)."""
    with resources.files(__package__).joinpath("commodity_map.csv").open() as f:
        return pd.read_csv(f, dtype=str, keep_default_na=False)


def canonical_commodity(wfp_name: str) -> str | None:
    """Map one WFP commodity name to a canonical commodity, or None if not modelled."""
    table = commodity_map()
    match = table.loc[table["wfp_commodity"].str.lower() == str(wfp_name).strip().lower()]
    return None if match.empty else str(match["canonical"].iloc[0])


def iso3_to_m49() -> dict[str, int]:
    """ISO3 -> UN M49 numeric code (FAOSTAT identifies countries by M49)."""
    df = countries()
    return dict(zip(df["iso3"], df["m49"], strict=True))


@lru_cache
def population() -> pd.DataFrame:
    """Latest World Bank population and poverty rate per country (``population.csv``).

    Refreshed with ``python -m foodguard_ml.reference.fetch_population``; blanks stay
    blank (no imputation). Source: World Bank WDI, CC BY 4.0.
    """
    dtypes: dict[str, str] = {
        "iso3": "str",
        "population": "Int64",
        "population_year": "Int64",
        "poverty_year": "Int64",
        "poverty_line": "str",
        "retrieved": "str",
    }
    with resources.files(__package__).joinpath("population.csv").open() as f:
        return pd.read_csv(f, dtype=dtypes)
