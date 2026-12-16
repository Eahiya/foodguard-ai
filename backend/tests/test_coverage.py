"""The coverage indicator shown with every forecast."""

from datetime import date

from app.schemas.data import SeriesPoint
from app.services.common import add_months
from app.services.forecasts import coverage_summary


def _series(
    months: int, imputed: frozenset[int] = frozenset(), gaps: frozenset[int] = frozenset()
) -> list[SeriesPoint]:
    start = date(2010, 1, 15)
    return [
        SeriesPoint(
            month=add_months(start, i), price_local=1.0, price_usd=None,
            imputed=i in imputed, alps=None, alps_band=None,
        )
        for i in range(months)
        if i not in gaps
    ]  # fmt: skip


def test_long_complete_series_is_good() -> None:
    c = coverage_summary(_series(150))
    assert (c.level, c.observed, c.span, c.missing_share) == ("good", 150, 150, 0.0)
    assert c.sentence().startswith("Coverage: good. 150 of 150 months observed since Jan 2010")


def test_gaps_and_filled_months_count_as_missing() -> None:
    c = coverage_summary(_series(100, imputed=frozenset({10, 11}), gaps=frozenset(range(20, 28))))
    assert c.span == 100 and c.observed == 90
    assert c.level == "fair" and round(c.missing_share, 2) == 0.10


def test_short_or_patchy_series_is_thin() -> None:
    assert coverage_summary(_series(40)).level == "thin"
    assert coverage_summary(_series(100, gaps=frozenset(range(10, 40)))).level == "thin"
    empty = coverage_summary([])
    assert empty.level == "thin" and empty.sentence() == "Coverage: no price history."
