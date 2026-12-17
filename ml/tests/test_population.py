"""The shipped World Bank population table."""

from foodguard_ml.reference import countries, population


def test_population_covers_every_country_without_invented_values() -> None:
    pop = population()
    assert set(pop["iso3"]) == set(countries()["iso3"])
    assert pop["iso3"].is_unique
    assert (pop["population"].dropna() > 0).all()
    shares = pop["poverty_share"].dropna()
    assert shares.between(0, 1).all()
    # A missing poverty rate has no year or line either: nothing is filled in.
    missing = pop["poverty_share"].isna()
    assert pop.loc[missing, "poverty_year"].isna().all()
    assert pop.loc[~missing, "poverty_line"].str.contains("poverty", case=False).all()
