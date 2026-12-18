"""Data checks on every table that enters the pipeline (pandera).

Each source's parsed table is checked before it is saved to ``data/interim`` (see
``ingest.base.save_interim``), and the four harmonised tables are checked before they are
written to ``data/processed`` (see ``harmonise.build.write_outputs``). A source that
changes its format, or sends impossible values, stops the run with a message that names
the table, the column, the rule and a few offending values, instead of quietly producing
wrong forecasts.

Limits are wide on purpose: they reject values that cannot be right (a negative price, a
latitude of 200, a month in the future, two rows for one country-month), not values that
are merely unusual. They were set from the real downloads (``ml/data/interim``).
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

from foodguard_ml.config import COMMODITIES

# Rows that can be shown in an error message before it gets too long to read.
MAX_EXAMPLES = 5


class DataValidationError(ValueError):
    """A table broke its data contract; the message lists what and where."""


# --- reusable column rules ------------------------------------------------------------


def _numeric() -> pa.Check:
    return pa.Check(
        lambda s: pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s),
        element_wise=False,
        error="is a number",
    )


def _not_future_month() -> pa.Check:
    # A month can be the current one (WFP dates mid-month), never a later one.
    def ok(s: pd.Series) -> pd.Series:
        last = pd.Timestamp(date.today()).to_period("M").end_time
        return s <= last

    return pa.Check(ok, error="is not after the current month")


def iso3(nullable: bool = False) -> pa.Column:
    return pa.Column(checks=pa.Check.str_matches(r"^[A-Z]{3}$"), nullable=nullable)


def text(nullable: bool = False) -> pa.Column:
    return pa.Column(checks=pa.Check.str_length(min_value=1), nullable=nullable)


def month(mid: bool = True) -> pa.Column:
    checks = [_not_future_month(), pa.Check.ge(pd.Timestamp("1950-01-01"))]
    if mid:
        checks.append(pa.Check(lambda s: s.dt.day == 15, error="is mid-month (the 15th)"))
    return pa.Column("datetime64[us]", checks=checks, coerce=True)


def number(
    ge: float | None = None,
    gt: float | None = None,
    le: float | None = None,
    nullable: bool = False,
) -> pa.Column:
    checks = [_numeric()]
    if ge is not None:
        checks.append(pa.Check.ge(ge))
    if gt is not None:
        checks.append(pa.Check.gt(gt))
    if le is not None:
        checks.append(pa.Check.le(le))
    return pa.Column(checks=checks, nullable=nullable)


def year() -> pa.Column:
    return number(ge=1950, le=date.today().year + 1)


def schema(columns: dict[str, pa.Column], unique: list[str] | None = None) -> pa.DataFrameSchema:
    """A table schema; extra columns are allowed (connectors may keep raw ones)."""
    return pa.DataFrameSchema(columns, unique=unique, strict=False)


# --- sources (checked before ``save_interim``) -----------------------------------------

SOURCES: dict[str, pa.DataFrameSchema] = {
    "wfp_observations": schema(
        {
            "iso3": iso3(),
            "date": month(),
            # Empty for national-average series (no region, no coordinates).
            "admin1": pa.Column(nullable=True),
            "market": text(),
            "latitude": number(ge=-90, le=90, nullable=True),
            "longitude": number(ge=-180, le=180, nullable=True),
            "commodity": text(),
            "unit": text(),
            "pricetype": text(),
            "currency": text(),
            "price": number(gt=0),
            "usdprice": number(gt=0, nullable=True),
        }
    ),
    "pinksheet_monthly": schema(
        {
            "month": month(),
            **{
                c: number(gt=0, nullable=True)
                for c in (
                    "brent",
                    "urea",
                    "intl_rice",
                    "intl_wheat",
                    "intl_maize",
                    "intl_palm_oil",
                    "intl_soybean_oil",
                )
            },
        },
        unique=["month"],
    ),
    "fao_ffpi": schema({"month": month(), "ffpi": number(gt=0)}, unique=["month"]),
    "faostat_annual": schema(
        {
            "iso3": iso3(),
            "commodity": pa.Column(checks=pa.Check.isin(COMMODITIES)),
            "year": year(),
            "production": number(ge=0, nullable=True),
            "imports": number(ge=0, nullable=True),
            "exports": number(ge=0, nullable=True),
            "import_dependency": number(ge=0, le=1, nullable=True),
        },
        unique=["iso3", "commodity", "year"],
    ),
    "wdi_fx": schema(
        {"iso3": iso3(), "year": year(), "fx_official": number(gt=0)},
        unique=["iso3", "year"],
    ),
    "weather_monthly": schema(
        {
            "iso3": iso3(),
            "month": month(),
            "precip_mm": number(ge=0, le=5000, nullable=True),
            "temp_c": number(ge=-60, le=60, nullable=True),
            "weather_source": text(),
        },
        unique=["iso3", "month"],
    ),
    "conflict_monthly": schema(
        {
            "iso3": iso3(),
            "month": month(),
            "conflict_events": number(ge=0),
            "conflict_fatalities": number(ge=0),
            "conflict_source": text(),
        },
        unique=["iso3", "month"],
    ),
    "fpma_series": schema(
        {
            "series": text(),
            "country": text(),
            "month": month(mid=False),
            "value": number(gt=0, nullable=True),
            "unit": text(nullable=True),
            "currency": text(nullable=True),
        }
    ),
}

# --- harmonised tables (checked before ``write_outputs``) -------------------------------

_GLOBAL = (
    "brent",
    "urea",
    "intl_rice",
    "intl_wheat",
    "intl_maize",
    "intl_palm_oil",
    "intl_soybean_oil",
    "ffpi",
)

HARMONISED: dict[str, pa.DataFrameSchema] = {
    "panel": schema(
        {
            "iso3": iso3(),
            "commodity": pa.Column(checks=pa.Check.isin(COMMODITIES)),
            "month": month(),
            "price_local": number(gt=0),
            "price_usd": number(gt=0, nullable=True),
            "currency": text(),
            "unit": pa.Column(checks=pa.Check.isin(["KG", "L"])),
            "pricetype": pa.Column(checks=pa.Check.isin(["Retail", "Wholesale"])),
            "source_commodity": text(),
            "n_markets": number(ge=0),
            "imputed": pa.Column(bool),
            "source": text(),
        },
        unique=["iso3", "commodity", "month"],
    ),
    "global_drivers": schema(
        {"month": month(), **{c: number(gt=0, nullable=True) for c in _GLOBAL}},
        unique=["month"],
    ),
    "country_drivers": schema(
        {
            "iso3": iso3(),
            "month": month(),
            "fx_implied": number(gt=0, nullable=True),
            "precip_mm": number(ge=0, le=5000, nullable=True),
            "temp_c": number(ge=-60, le=60, nullable=True),
            "conflict_events": number(ge=0, nullable=True),
            "conflict_fatalities": number(ge=0, nullable=True),
        },
        unique=["iso3", "month"],
    ),
    "country_annual": schema(
        {
            "iso3": iso3(),
            "commodity": pa.Column(checks=pa.Check.isin(COMMODITIES)),
            "year": year(),
            "production": number(ge=0, nullable=True),
            "imports": number(ge=0, nullable=True),
            "exports": number(ge=0, nullable=True),
            "import_dependency": number(ge=0, le=1, nullable=True),
        },
        unique=["iso3", "commodity", "year"],
    ),
}


def _explain(name: str, err: SchemaErrors) -> str:
    cases = err.failure_cases
    lines = [f"{name}: {len(cases)} value(s) broke the data contract"]
    for (column, check), group in cases.groupby(["column", "check"], dropna=False, sort=False):
        examples = group["failure_case"].astype(str).unique()[:MAX_EXAMPLES]
        where = column if isinstance(column, str) else "table"
        if check == "multiple_fields_uniqueness":
            check = "is repeated: more than one row for the same key"
        lines.append(f"  - {where}: {check} ({len(group)} row(s); e.g. {', '.join(examples)})")
    return "\n".join(lines)


def validate(df: pd.DataFrame, name: str, schemas: dict[str, pa.DataFrameSchema]) -> pd.DataFrame:
    """Check ``df`` against the named schema and return it unchanged.

    An empty table is only checked for its columns (a source with nothing new). Raises
    ``DataValidationError`` listing every broken rule, not just the first.
    """
    contract = schemas.get(name)
    if contract is None:
        return df
    if df.empty:
        missing = [c for c in contract.columns if c not in df.columns]
        if missing:
            raise DataValidationError(f"{name} is missing columns: {missing}")
        return df
    try:
        # Fresh row labels: pandera cannot report failures on a repeated index.
        contract.validate(df.reset_index(drop=True), lazy=True)
    except SchemaErrors as err:
        raise DataValidationError(_explain(name, err)) from None
    return df


def validate_source(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Check a connector's parsed table (no-op for a table without a schema)."""
    return validate(df, name, SOURCES)


def validate_harmonised(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Check one of the four harmonised tables."""
    return validate(df, name, HARMONISED)
