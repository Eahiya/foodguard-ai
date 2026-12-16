"""No feature may use data after t − lag (PROMPT.md §5.3, §10).

Three checks on Demo Mode tables:

1. **Future removed** (the spec's test): every source after a cut-off month T is set to
   NaN or dropped; features for origins ≤ T must be identical.
2. **Per-group lag**: for each feature group, its source data dated after T − lag is
   replaced with random values; every feature for origins ≤ T must be identical.
3. **Not vacuous**: changing the source at exactly T − lag *does* change that group's
   features at T, so check 2 cannot pass by accident and the lag is not larger than set.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import config
from foodguard_ml.demo import generate_demo
from foodguard_ml.features import build_features, feature_specs
from foodguard_ml.harmonise.panel import harmonise_panel

Tables = dict[str, pd.DataFrame]
CUTOFFS = ["2014-06", "2015-11"]

# Which table and columns feed each lag group.
GROUP_SOURCES: dict[str, tuple[str, list[str]]] = {
    "price_history": ("panel", ["price_local", "price_usd", "imputed"]),
    "data_quality": ("panel", ["n_markets", "imputed"]),
    "international": (
        "global_drivers",
        ["intl_rice", "intl_wheat", "intl_maize", "intl_palm_oil", "intl_soybean_oil"],
    ),
    "fuel": ("global_drivers", ["brent"]),
    "fertiliser": ("global_drivers", ["urea"]),
    "fao_food_price_index": ("global_drivers", ["ffpi"]),
    "exchange_rate": ("country_drivers", ["fx_implied"]),
    "weather": ("country_drivers", ["precip_mm", "temp_c"]),
    "conflict": ("country_drivers", ["conflict_events", "conflict_fatalities"]),
}


@pytest.fixture(scope="module")
def tables() -> Tables:
    demo = generate_demo("2016-12")
    panel, _ = harmonise_panel(demo["panel"])
    return {**demo, "panel": panel}


def _features(t: Tables, lags: dict[str, int] | None = None) -> pd.DataFrame:
    return build_features(
        t["panel"], t["global_drivers"], t["country_drivers"], t["country_annual"], lags=lags
    ).set_index(["iso3", "commodity", "month"])


def _upto(df: pd.DataFrame, cutoff: str) -> pd.DataFrame:
    end = pd.Period(cutoff, freq="M").end_time
    return df[df.index.get_level_values("month") <= end]


def _copy(t: Tables) -> Tables:
    return {k: v.copy() for k, v in t.items()}


def _garbage(
    df: pd.DataFrame, columns: list[str], mask: pd.Series, rng: np.random.Generator
) -> None:
    """Overwrite the masked rows with random but valid-looking values (in place)."""
    for col in columns:
        if col == "imputed":
            df.loc[mask, col] = ~df.loc[mask, col].astype(bool)
        else:
            values = pd.to_numeric(df.loc[mask, col], errors="coerce")
            new = values * rng.uniform(0.3, 3.0, int(mask.sum())) + 1.0
            if pd.api.types.is_integer_dtype(df[col]):
                new = new.round().astype(df[col].dtype)
            df.loc[mask, col] = new


def _month_mask(df: pd.DataFrame, pred: Callable[[pd.Series], pd.Series]) -> pd.Series:
    return pred(pd.to_datetime(df["month"]).dt.to_period("M"))


@pytest.mark.parametrize("cutoff", CUTOFFS)
def test_features_identical_when_the_future_is_removed(tables: Tables, cutoff: str) -> None:
    base = _upto(_features(tables), cutoff)
    cut = pd.Period(cutoff, freq="M")
    t = _copy(tables)
    t["panel"] = t["panel"][_month_mask(t["panel"], lambda p: p <= cut)]
    for name in ("global_drivers", "country_drivers"):
        future = _month_mask(t[name], lambda p: p > cut)
        value_cols = [
            c for c in t[name].columns if c not in ("iso3", "month") and "source" not in c
        ]
        t[name].loc[future, value_cols] = np.nan
    t["country_annual"] = t["country_annual"][t["country_annual"]["year"] <= cut.year]
    after = _upto(_features(t), cutoff)
    assert len(base) > 100
    pd.testing.assert_frame_equal(base, after)


@pytest.mark.parametrize("cutoff", CUTOFFS)
@pytest.mark.parametrize("group", sorted(GROUP_SOURCES))
def test_group_ignores_data_after_its_lag(tables: Tables, group: str, cutoff: str) -> None:
    lag = config.PUBLICATION_LAG_MONTHS[group]
    table, columns = GROUP_SOURCES[group]
    limit = pd.Period(cutoff, freq="M") - lag
    t = _copy(tables)
    _garbage(
        t[table], columns, _month_mask(t[table], lambda p: p > limit), np.random.default_rng(1)
    )
    pd.testing.assert_frame_equal(_upto(_features(tables), cutoff), _upto(_features(t), cutoff))


@pytest.mark.parametrize("cutoff", CUTOFFS)
def test_structural_uses_only_published_years(tables: Tables, cutoff: str) -> None:
    year = pd.Period(cutoff, freq="M").year
    t = _copy(tables)
    annual = t["country_annual"]
    late = annual["year"] > year - config.STRUCTURAL_YEAR_LAG
    annual.loc[late, "import_dependency"] = np.random.default_rng(2).uniform(0, 1, int(late.sum()))
    pd.testing.assert_frame_equal(_upto(_features(tables), cutoff), _upto(_features(t), cutoff))


@pytest.mark.parametrize("group", sorted(GROUP_SOURCES))
def test_group_does_use_data_at_its_lag(tables: Tables, group: str) -> None:
    """Changing the source at exactly T − lag changes that group's features at T."""
    cutoff = CUTOFFS[-1]
    lag = config.PUBLICATION_LAG_MONTHS[group]
    table, columns = GROUP_SOURCES[group]
    at = pd.Period(cutoff, freq="M") - lag
    t = _copy(tables)
    _garbage(t[table], columns, _month_mask(t[table], lambda p: p == at), np.random.default_rng(3))
    names = [s.name for s in feature_specs() if s.group == group]
    when = pd.Period(cutoff, freq="M").start_time + pd.Timedelta(days=14)
    base = pd.DataFrame(_features(tables).xs(when, level="month")[names])
    changed = pd.DataFrame(_features(t).xs(when, level="month")[names])
    assert not base.equals(changed), f"{group}: features at T ignore data at T − {lag}"


def test_lags_come_from_config(tables: Tables) -> None:
    """A longer weather lag renames the features and ignores the extra month."""
    lags = {"weather": 2}
    names = list(_features(tables, lags).columns)
    assert {"rain_anom_l2", "rain_anom_l3", "rain_anom_l4"} <= set(names)
    assert "rain_anom_l1" not in names
    cutoff = CUTOFFS[0]
    limit = pd.Period(cutoff, freq="M") - 2
    t = _copy(tables)
    mask = _month_mask(t["country_drivers"], lambda p: p > limit)
    _garbage(t["country_drivers"], ["precip_mm", "temp_c"], mask, np.random.default_rng(4))
    pd.testing.assert_frame_equal(
        _upto(_features(tables, lags), cutoff), _upto(_features(t, lags), cutoff)
    )
