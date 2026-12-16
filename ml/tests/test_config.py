"""Sanity checks on the pipeline configuration."""

from foodguard_ml import config


def test_four_canonical_commodities() -> None:
    assert config.COMMODITIES == ("rice", "wheat", "maize", "vegetable_oil")
    assert set(config.COMMODITY_LABELS) == set(config.COMMODITIES)


def test_alps_bands_are_ordered() -> None:
    assert 0 < config.ALPS.stress < config.ALPS.alert < config.ALPS.crisis


def test_demo_countries_include_india_and_six_total() -> None:
    iso3s = [c.iso3 for c in config.DEMO_COUNTRIES]
    assert "IND" in iso3s
    assert len(iso3s) == len(set(iso3s)) == 6


def test_lagged_feature_groups_have_nonnegative_lags() -> None:
    assert all(v >= 0 for v in config.PUBLICATION_LAG_MONTHS.values())
    assert config.PUBLICATION_LAG_MONTHS["weather"] == 1
