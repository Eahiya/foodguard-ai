"""Feature builder behaviour (leakage is covered in test_leakage.py)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import config
from foodguard_ml.demo import generate_demo
from foodguard_ml.features import (
    FAMILIES,
    KEY_COLUMNS,
    build_features,
    feature_family,
    feature_names,
    feature_specs,
)
from foodguard_ml.harmonise.panel import harmonise_panel


def _num(value: object) -> float:
    """A pandas scalar as float (keeps mypy happy about .loc lookups)."""
    return float(str(value))


Tables = dict[str, pd.DataFrame]


@pytest.fixture(scope="module")
def tables() -> Tables:
    demo = generate_demo("2016-12")
    panel, _ = harmonise_panel(demo["panel"])
    return {**demo, "panel": panel}


@pytest.fixture(scope="module")
def features(tables: Tables) -> pd.DataFrame:
    return build_features(
        tables["panel"],
        tables["global_drivers"],
        tables["country_drivers"],
        tables["country_annual"],
    )


def _row(features: pd.DataFrame, iso3: str, commodity: str, month: str) -> pd.Series:
    when = pd.Period(month, freq="M").start_time + pd.Timedelta(days=14)
    hit = features[
        (features["iso3"] == iso3)
        & (features["commodity"] == commodity)
        & (features["month"] == when)
    ]
    assert len(hit) == 1
    return hit.iloc[0]


def test_columns_follow_the_registry(features: pd.DataFrame) -> None:
    assert list(features.columns) == KEY_COLUMNS + feature_names()
    specs = feature_specs()
    assert len({s.name for s in specs}) == len(specs)
    assert {s.family for s in specs} <= set(FAMILIES)
    groups = {s.group for s in specs}
    assert groups - {"structural"} <= set(config.PUBLICATION_LAG_MONTHS)
    assert set(feature_family()) == set(feature_names())


def test_one_row_per_series_month_with_a_price(tables: Tables, features: pd.DataFrame) -> None:
    keys = features[KEY_COLUMNS]
    assert not keys.duplicated().any()
    assert features["logp_l0"].notna().all()
    assert len(features) == len(tables["panel"])  # the panel holds every priced month


def test_price_history_values(tables: Tables, features: pd.DataFrame) -> None:
    panel = tables["panel"].set_index(["iso3", "commodity", "month"])
    row = _row(features, "KEN", "maize", "2015-06")
    price = _num(panel.loc[("KEN", "maize", pd.Timestamp("2015-06-15")), "price_local"])
    before = _num(panel.loc[("KEN", "maize", pd.Timestamp("2015-03-15")), "price_local"])
    assert row["logp_l0"] == pytest.approx(np.log(price))
    assert row["mom_3m"] == pytest.approx(np.log(price) - np.log(before))
    assert row["dist_12m_max"] <= 0


def test_seasonal_flags(features: pd.DataFrame) -> None:
    ind_july = _row(features, "IND", "rice", "2014-07")
    assert ind_july["kharif_sowing"] == 1 and ind_july["rabi_harvest"] == 0
    ind_march = _row(features, "IND", "wheat", "2014-03")
    assert ind_march["rabi_harvest"] == 1
    ken_july = _row(features, "KEN", "rice", "2014-07")
    assert ken_july["kharif_sowing"] == 0  # not South Asia
    eth_july = _row(features, "ETH", "maize", "2014-07")
    assert eth_july["lean_season"] == 1
    assert np.hypot(ind_july["month_sin"], ind_july["month_cos"]) == pytest.approx(1.0)


def test_structural_uses_year_minus_lag(tables: Tables, features: pd.DataFrame) -> None:
    annual = tables["country_annual"].set_index(["iso3", "commodity", "year"])
    row = _row(features, "BGD", "wheat", "2015-02")
    expected = annual.loc[("BGD", "wheat", 2015 - config.STRUCTURAL_YEAR_LAG), "import_dependency"]
    assert row["import_dependency"] == pytest.approx(expected)


def test_weather_anomalies_need_earlier_years(tables: Tables) -> None:
    drivers = tables["country_drivers"]
    late = drivers[pd.to_datetime(drivers["month"]) >= pd.Timestamp("2008-01-01")]
    feats = build_features(
        tables["panel"], tables["global_drivers"], late, tables["country_annual"]
    )
    # Weather starting in 2008 gives no anomaly until CLIMATE_MIN_YEARS earlier years exist.
    assert feats["rain_anom_l1"].isna().all()
    full = build_features(
        tables["panel"], tables["global_drivers"], drivers, tables["country_annual"]
    )
    assert full["rain_anom_l1"].notna().mean() > 0.95


def test_missing_sources_give_nan_not_zero(tables: Tables) -> None:
    drivers = tables["country_drivers"].copy()
    drivers[["conflict_events", "conflict_fatalities"]] = np.nan
    glob = tables["global_drivers"].copy()
    glob["ffpi"] = np.nan
    feats = build_features(tables["panel"], glob, drivers, tables["country_annual"].iloc[0:0])
    for col in ("conflict_events_l1", "conflict_events_3m", "ffpi_log_l1", "import_dependency"):
        assert feats[col].isna().all(), col
    assert feats["brent_log_l1"].notna().any()


def test_usd_switch(tables: Tables) -> None:
    usd = build_features(
        tables["panel"],
        tables["global_drivers"],
        tables["country_drivers"],
        tables["country_annual"],
        currency="usd",
    )
    row = usd.iloc[100]
    panel = tables["panel"].set_index(["iso3", "commodity", "month"])
    price = panel.loc[(row["iso3"], row["commodity"], row["month"]), "price_usd"]
    assert row["logp_l0"] == pytest.approx(np.log(price))
    with pytest.raises(ValueError):
        build_features(
            tables["panel"],
            tables["global_drivers"],
            tables["country_drivers"],
            tables["country_annual"],
            currency="eur",
        )


def test_empty_panel_gives_empty_frame(tables: Tables) -> None:
    out = build_features(
        tables["panel"].iloc[0:0],
        tables["global_drivers"],
        tables["country_drivers"],
        tables["country_annual"],
    )
    assert out.empty
    assert list(out.columns) == KEY_COLUMNS + feature_names()


def test_features_doc_is_up_to_date() -> None:
    """docs/FEATURES.md is generated; regenerate with python -m foodguard_ml.features.docs."""
    from foodguard_ml.features.docs import DOC_PATH, render

    assert DOC_PATH.read_text() == render()
