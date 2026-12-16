"""Demo Mode generator: shape, determinism, plausibility and labelling."""

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import schemas
from foodguard_ml.config import COMMODITIES, DEMO_COUNTRIES
from foodguard_ml.demo import generate_demo


@pytest.fixture(scope="module")
def demo() -> dict[str, pd.DataFrame]:
    return generate_demo(end_month="2025-12")


def test_tables_follow_the_contracts(demo: dict[str, pd.DataFrame]) -> None:
    assert list(demo["panel"].columns) == schemas.PANEL_COLUMNS
    assert list(demo["global_drivers"].columns) == schemas.GLOBAL_DRIVER_COLUMNS
    assert list(demo["country_drivers"].columns) == schemas.COUNTRY_DRIVER_COLUMNS
    assert list(demo["country_annual"].columns) == schemas.COUNTRY_ANNUAL_COLUMNS


def test_six_countries_four_commodities_from_2010(demo: dict[str, pd.DataFrame]) -> None:
    panel = demo["panel"]
    assert set(panel["iso3"]) == {c.iso3 for c in DEMO_COUNTRIES}
    assert set(panel["commodity"]) == set(COMMODITIES)
    assert panel["month"].min() == pd.Timestamp("2010-01-15")
    assert panel["month"].max() == pd.Timestamp("2025-12-15")
    assert (panel["month"].dt.day == 15).all()


def test_everything_is_labelled_synthetic(demo: dict[str, pd.DataFrame]) -> None:
    assert (demo["panel"]["source"] == "demo").all()
    assert (demo["global_drivers"]["source"] == "demo").all()
    assert (demo["country_drivers"]["weather_source"] == "demo").all()


def test_deterministic_for_a_seed() -> None:
    a = generate_demo(end_month="2015-12", seed=7)["panel"]
    b = generate_demo(end_month="2015-12", seed=7)["panel"]
    c = generate_demo(end_month="2015-12", seed=8)["panel"]
    pd.testing.assert_frame_equal(a, b)
    assert not a["price_local"].equals(c["price_local"])


def test_prices_are_positive_and_plausible(demo: dict[str, pd.DataFrame]) -> None:
    panel = demo["panel"]
    assert (panel["price_local"] > 0).all()
    assert (panel["price_usd"] > 0).all()
    # Monthly log changes stay within a plausible band (no explosions).
    returns = (
        panel.sort_values("month")
        .groupby(["iso3", "commodity"])["price_local"]
        .transform(lambda s: np.log(s).diff())
        .dropna()
    )
    assert returns.abs().max() < 0.6
    assert returns.std() > 0.01  # and not flat


def test_has_reporting_gaps_but_long_coverage(demo: dict[str, pd.DataFrame]) -> None:
    counts = demo["panel"].groupby(["iso3", "commodity"]).size()
    n_months = 16 * 12
    assert (counts < n_months).any()  # some months missing
    assert (counts > 0.9 * n_months).all()  # but well above the coverage rule


def test_fx_depreciates_and_import_dependency_in_range(demo: dict[str, pd.DataFrame]) -> None:
    fx = demo["country_drivers"].sort_values("month").groupby("iso3")["fx_implied"]
    assert (fx.last() > fx.first()).all()
    dep = demo["country_annual"]["import_dependency"]
    assert dep.between(0, 1).all()
