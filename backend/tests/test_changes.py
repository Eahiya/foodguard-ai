"""What changed: pure comparison rules."""

from __future__ import annotations

from datetime import date

from app.services.changes import compare, direction, driver_moves, price_moves


def test_direction_follows_band_then_spike_step() -> None:
    assert direction("normal", "alert", 0.5, 0.4) == "up"
    assert direction("crisis", "stress", 0.2, 0.3) == "down"
    assert direction("normal", "normal", 0.20, 0.35) == "up"
    assert direction("normal", "normal", 0.20, 0.25) == "same"


def _f(iso3: str, band: str, spike: float) -> dict[str, object]:
    return {
        "iso3": iso3,
        "commodity": "rice",
        "country": iso3,
        "origin_month": date(2026, 11, 15),
        "alps_band": band,
        "spike_prob": spike,
    }


def test_compare_counts_new_unchanged_and_changed() -> None:
    prev = {
        ("AAA", "rice"): {
            "model_version": "v1",
            "origin_month": date(2026, 10, 15),
            "alps_band": "normal",
            "spike_prob": 0.1,
        },
        ("BBB", "rice"): {
            "model_version": "v1",
            "origin_month": date(2026, 10, 15),
            "alps_band": "stress",
            "spike_prob": 0.3,
        },
    }
    changed, same, new = compare(
        [_f("AAA", "alert", 0.6), _f("BBB", "stress", 0.32), _f("CCC", "normal", 0.1)], prev
    )
    assert (same, new) == (1, 1)
    assert [c["iso3"] for c in changed] == ["AAA"]
    assert changed[0]["direction"] == "up" and changed[0]["before_band"] == "normal"


def _p(iso3: str, month: date, price: float, imputed: bool = False) -> dict[str, object]:
    return {
        "iso3": iso3,
        "commodity": "rice",
        "month": month,
        "price_local": price,
        "currency": "XOF",
        "unit": "KG",
        "imputed": imputed,
    }


def test_price_moves_need_two_observed_consecutive_months() -> None:
    series = {
        (k, "rice"): {"country": k, "alps_band": "normal"} for k in ("AAA", "BBB", "CCC", "DDD")
    }
    rows = [
        _p("AAA", date(2026, 10, 15), 100),
        _p("AAA", date(2026, 11, 15), 90),
        _p("BBB", date(2026, 10, 15), 100),
        _p("BBB", date(2026, 11, 15), 130),
        _p("CCC", date(2026, 9, 15), 100),  # gap: no month before the latest
        _p("CCC", date(2026, 11, 15), 200),
        _p("DDD", date(2026, 10, 15), 100),
        _p("DDD", date(2026, 11, 15), 300, imputed=True),  # filled in: not a real move
    ]
    moves = price_moves(rows, series)
    assert [(m["iso3"], m["change_pct"]) for m in moves] == [("BBB", 30.0), ("AAA", -10.0)]


def test_driver_moves_compare_with_the_month_before() -> None:
    rows = [
        (date(2026, 10, 15), {"brent": 80.0, "ffpi": 120.0}),
        (date(2026, 11, 15), {"brent": 88.0}),
    ]
    out = {d["key"]: d for d in driver_moves(rows)}
    assert out["brent"]["change_pct"] == 10.0
    assert out["ffpi"]["month"] == date(2026, 10, 15) and out["ffpi"]["change_pct"] is None
