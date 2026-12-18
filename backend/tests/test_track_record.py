"""Track-record scoring (pure function, no database)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.track_record import Observed, add_months, realised_spike, score

PUBLISHED = datetime(2026, 1, 5, tzinfo=UTC)


def fc(origin: date, horizon: int, p50: float, **kw: Any) -> tuple[Any, str]:
    row = {
        "iso3": "BGD",
        "commodity": "rice",
        "model_version": "v1",
        "origin_month": origin,
        "horizon": horizon,
        "target_month": add_months(origin, horizon),
        "p10": p50 * 0.9,
        "p50": p50,
        "p90": p50 * 1.1,
        "spike_prob": 0.6,
        "price_basis": "local",
        "published_at": PUBLISHED,
    } | kw
    return SimpleNamespace(**row), "Bangladesh"


def months(*pairs: tuple[str, float, bool]) -> dict[tuple[str, str, date], Observed]:
    return {
        ("BGD", "rice", date.fromisoformat(m)): Observed(p, p / 100, imputed)
        for m, p, imputed in pairs
    }


def test_add_months_keeps_mid_month_dates() -> None:
    assert add_months(date(2025, 11, 15), 3) == date(2026, 2, 15)


def test_realised_spike_follows_the_training_label() -> None:
    o = date(2025, 1, 15)
    k = ("BGD", "rice")
    calm = {(*k, add_months(o, i)): 1 for i in (1, 2, 3)}
    assert realised_spike(calm, *k, o) == 0
    assert realised_spike(calm | {(*k, add_months(o, 2)): 2}, *k, o) == 1
    # an Alert decides even with a missing month; calm months alone do not
    partial = {(*k, add_months(o, 1)): 3}
    assert realised_spike(partial, *k, o) == 1
    assert realised_spike({(*k, add_months(o, 1)): 0}, *k, o) is None


def test_score_separates_matured_pending_and_gaps() -> None:
    jan, feb, may = date(2025, 1, 15), date(2025, 2, 15), date(2025, 5, 15)
    archive = [
        fc(jan, 1, 105.0),  # target Feb, realised 100: inside, 5% off, beats no-change (90)
        fc(jan, 3, 130.0),  # target Apr, realised 110: outside 117-143, no closer than 90
        fc(feb, 1, 100.0),  # target Mar: only a filled-in price, so not scorable
        fc(may, 3, 100.0),  # target Aug: after the latest month, still pending
    ]
    prices = months(
        ("2025-01-15", 90.0, False),
        ("2025-02-15", 100.0, False),
        ("2025-03-15", 99.0, True),
        ("2025-04-15", 110.0, False),
        ("2025-05-15", 104.0, False),
    )
    latest = {("BGD", "rice"): may}
    bands = {("BGD", "rice", date(2025, m, 15)): b for m, b in ((2, 0), (3, 1), (4, 2))}
    out = score(archive, prices, latest, bands, threshold=0.5)

    assert (out["forecasts"], out["matured"], out["pending"], out["unscored"]) == (4, 2, 1, 1)
    assert out["next_maturity"] == date(2025, 8, 15)
    assert out["first_published"] == PUBLISHED
    h1, h3 = out["horizons"]
    assert h1["matured"] == 1 and h1["coverage_80"] == 1.0 and h1["beat_no_change"] == 1.0
    assert h1["mape"] == pytest.approx(0.05)
    assert h3["coverage_80"] == 0.0 and h3["mape"] == pytest.approx(20 / 110)
    assert h3["beat_no_change"] == 0.0
    # Both h=1 forecasts (probability 0.6) were followed by the April Alert.
    assert out["spike"] == {
        "scored": 2,
        "brier": pytest.approx(0.16),
        "warnings": 2,
        "warnings_followed_by_spike": 2,
        "spikes": 2,
        "spikes_warned": 2,
    }
    assert [i["target_month"] for i in out["items"]] == [date(2025, 4, 15), date(2025, 2, 15)]


def test_score_uses_the_price_basis_and_handles_nothing() -> None:
    o = date(2025, 1, 15)
    prices = months(("2025-01-15", 100.0, False), ("2025-02-15", 100.0, False))
    out = score([fc(o, 1, 1.0, price_basis="usd")], prices, {}, {}, 0.5)
    assert out["matured"] == 1 and out["items"][0]["realised"] == 1.0
    empty = score([], {}, {}, {}, 0.5)
    assert empty["matured"] == 0 and empty["next_maturity"] is None
    assert all(h["coverage_80"] is None for h in empty["horizons"])
    assert empty["spike"]["brier"] is None


def test_a_series_that_stopped_reporting_is_not_waiting() -> None:
    last = date(2021, 10, 15)
    archive = [fc(last, 1, 100.0), fc(last, 3, 100.0)]
    prices = months(("2021-10-15", 100.0, False))
    latest = {("BGD", "rice"): last}
    still_current = score(archive, prices, latest, {}, threshold=0.5)
    assert still_current["pending"] == 2 and still_current["next_maturity"] == date(2021, 11, 15)
    stopped = score(archive, prices, latest, {}, threshold=0.5, current_from=date(2026, 6, 15))
    assert (stopped["pending"], stopped["unscored"], stopped["next_maturity"]) == (0, 2, None)
