"""Unit conversion and panel harmonisation."""

import pandas as pd
import pytest

from foodguard_ml.config import CoverageRule
from foodguard_ml.harmonise import panel as hp
from foodguard_ml.harmonise.units import parse_unit, price_per_standard_unit
from foodguard_ml.reference import canonical_commodity


# ------------------------------------------------------------------ units
@pytest.mark.parametrize(
    ("unit", "commodity", "price", "expected"),
    [
        ("KG", "rice", 40.0, 40.0),
        ("50 KG", "maize", 1000.0, 20.0),
        ("500 G", "wheat", 15.0, 30.0),
        ("MT", "wheat", 300_000.0, 300.0),
        ("Pound", "rice", 1.0, 1 / 0.45359237),
        ("L", "vegetable_oil", 150.0, 150.0),
        ("750 ML", "vegetable_oil", 90.0, 120.0),
        ("KG", "vegetable_oil", 92.0, 84.64),  # 1 L of oil weighs 0.92 kg
        ("3.5 KG", "rice", 70.0, 20.0),
        ("1,5 KG", "rice", 30.0, 20.0),
    ],
)
def test_unit_conversion(unit: str, commodity: str, price: float, expected: float) -> None:
    assert price_per_standard_unit(price, unit, commodity) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("unit", "commodity"),
    [("Bunch", "rice"), ("Loaf", "wheat"), ("Unit", "maize"), ("L", "rice"), ("", "rice")],
)
def test_unconvertible_units_return_none(unit: str, commodity: str) -> None:
    assert price_per_standard_unit(10.0, unit, commodity) is None


def test_parse_unit_rejects_zero_quantity() -> None:
    assert parse_unit("0 KG") is None


def test_commodity_mapping() -> None:
    assert canonical_commodity("Rice (imported)") == "rice"
    assert canonical_commodity("maize meal") == "maize"
    assert canonical_commodity("Oil (palm)") == "vegetable_oil"
    assert canonical_commodity("Onions") is None


# ------------------------------------------------------------------ panel
def _obs(rows: list[tuple[str, str, str, str, str, float]]) -> pd.DataFrame:
    """rows: (date, market, commodity, unit, pricetype, price)."""
    df = pd.DataFrame(rows, columns=["date", "market", "commodity", "unit", "pricetype", "price"])
    df["date"] = pd.to_datetime(df["date"])
    df["iso3"] = "KEN"
    df["currency"] = "KES"
    df["usdprice"] = df["price"] / 100
    return df


def test_national_median_and_market_count() -> None:
    obs = _obs(
        [
            ("2020-01-15", "A", "Maize", "KG", "Retail", 30),
            ("2020-01-15", "B", "Maize", "KG", "Retail", 40),
            ("2020-01-15", "C", "Maize", "90 KG", "Retail", 90 * 50),
            ("2020-01-15", "A", "Onions", "KG", "Retail", 99),
        ]
    )
    out = hp.harmonise_observations(obs)
    row = out.panel.iloc[0]
    assert row["price_local"] == pytest.approx(40.0)
    assert row["price_usd"] == pytest.approx(0.4)
    assert row["n_markets"] == 3
    assert row["unit"] == "KG"
    assert out.dropped["other_commodities"] == 1


def test_longest_series_is_chosen_and_products_not_mixed() -> None:
    obs = _obs(
        [
            ("2020-01-15", "A", "Wheat flour", "KG", "Retail", 60),
            ("2020-02-15", "A", "Wheat flour", "KG", "Retail", 61),
            ("2020-03-15", "A", "Wheat flour", "KG", "Retail", 62),
            ("2020-01-15", "A", "Wheat", "KG", "Retail", 30),
            ("2020-01-15", "A", "Wheat flour", "KG", "Wholesale", 50),
        ]
    )
    out = hp.harmonise_observations(obs)
    assert set(out.panel["source_commodity"]) == {"Wheat flour"}
    assert set(out.panel["pricetype"]) == {"Retail"}
    assert out.choices["chosen"].sum() == 1
    assert len(out.choices) == 3


def test_retail_wins_a_tie() -> None:
    obs = _obs(
        [
            ("2020-01-15", "A", "Rice", "KG", "Wholesale", 30),
            ("2020-01-15", "A", "Rice", "KG", "Retail", 35),
        ]
    )
    assert hp.harmonise_observations(obs).panel["pricetype"].iloc[0] == "Retail"


def _monthly(months: list[str], price: float = 10.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "iso3": "KEN",
            "commodity": "maize",
            "month": pd.to_datetime(months) + pd.Timedelta(days=14),
            "price_local": price,
            "price_usd": price / 100,
            "currency": "KES",
            "unit": "KG",
            "pricetype": "Retail",
            "source_commodity": "Maize",
            "n_markets": 5,
            "imputed": False,
            "source": "test",
        }
    )


def test_forward_fill_at_most_two_months_and_flag() -> None:
    # Gap of 2 (Feb, Mar) is filled; gap of 3 (May-Jul) is left missing.
    panel = _monthly(["2020-01-01", "2020-04-01", "2020-08-01"])
    filled = hp.fill_gaps(panel, max_months=2)
    months = filled["month"].dt.strftime("%m").tolist()
    assert months == ["01", "02", "03", "04", "05", "06", "08"]
    imputed = dict(zip(months, filled["imputed"], strict=True))
    assert imputed["02"] and imputed["03"] and imputed["05"] and imputed["06"]
    assert not imputed["01"] and not imputed["04"] and not imputed["08"]
    assert (filled.loc[filled["imputed"], "n_markets"] == 0).all()


def test_coverage_rule() -> None:
    rule = CoverageRule(min_months=60, max_missing_share=0.2)
    full = pd.date_range("2015-01-01", periods=60, freq="MS")
    ok = _monthly([d.strftime("%Y-%m-%d") for d in full])
    short = _monthly([d.strftime("%Y-%m-%d") for d in full[:59]])
    gappy = _monthly([d.strftime("%Y-%m-%d") for d in full[::2]] + [full[-1].strftime("%Y-%m-%d")])
    assert hp.coverage_report(ok, rule)["qualifies"].item()
    assert not hp.coverage_report(short, rule)["qualifies"].item()
    rep = hp.coverage_report(gappy, rule)
    assert rep["span_months"].item() == 60
    assert not rep["qualifies"].item()


def test_coverage_ignores_imputed_rows() -> None:
    panel = _monthly(["2020-01-01", "2020-03-01"])
    filled = hp.fill_gaps(panel)
    rep = hp.coverage_report(filled)
    assert rep["observed_months"].item() == 2
    assert rep["span_months"].item() == 3


def test_market_prices_follow_the_chosen_series_and_window() -> None:
    obs = _obs(
        [
            ("2020-01-15", "A", "Maize", "KG", "Retail", 30),
            ("2020-01-20", "A", "Maize", "KG", "Retail", 34),
            ("2020-01-15", "B", "Maize", "90 KG", "Retail", 90 * 50),
            ("2020-02-15", "B", "Maize", "KG", "Retail", 52),
            ("2020-03-15", "A", "Maize", "KG", "Retail", 31),
            ("2020-01-15", "A", "Onions", "KG", "Retail", 99),
        ]
    )
    markets = hp.harmonise_observations(obs).markets
    assert set(markets["commodity"]) == {"maize"}
    jan = markets["month"] == pd.Timestamp("2020-01-15")
    a_jan = markets[jan & (markets["market"] == "A")]
    assert a_jan["price_local"].iloc[0] == pytest.approx(32.0)  # median of two reports
    b_jan = markets[jan & (markets["market"] == "B")]
    assert b_jan["price_local"].iloc[0] == pytest.approx(50.0)  # converted to per kg
    assert (markets["unit"] == "KG").all() and (markets["admin1"] == "").all()
    # Only the last N months of each series are kept.
    assert set(hp.market_monthly_window(markets, 2)["month"].dt.month) == {2, 3}


def test_demo_markets_have_the_national_median_and_no_real_places() -> None:
    from foodguard_ml.demo import demo_markets, generate_demo

    panel = generate_demo("2016-12")["panel"]
    markets = demo_markets(panel, months=24)
    assert markets.groupby(["iso3", "commodity"])["market"].nunique().eq(5).all()
    assert markets["market"].str.startswith("Demo market").all()
    assert markets["lat"].isna().all()
    med = markets.groupby(["iso3", "commodity", "month"])["price_local"].median()
    merged = med.rename("med").reset_index().merge(panel, on=["iso3", "commodity", "month"])
    assert len(merged) == len(med)
    assert (merged["med"] / merged["price_local"] - 1).abs().max() < 1e-12
    assert markets.groupby(["iso3", "commodity"])["month"].nunique().max() <= 24
