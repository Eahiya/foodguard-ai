"""Anticipatory-action trigger evaluation (pure)."""

from datetime import date

from app.services.triggers import Point, evaluate


def _points(*probs: float) -> list[Point]:
    return [
        Point(
            date(2026, m, 15), date(2026, m + 3, 15) if m < 10 else date(2027, m - 9, 15), p, "v1"
        )
        for m, p in enumerate(probs, start=1)
    ]


def test_no_forecasts_means_no_data() -> None:
    assert evaluate([], 0.5, None, 2)["status"] == "no_data"


def test_met_after_enough_consecutive_forecasts() -> None:
    s = evaluate(_points(0.2, 0.6, 0.7), 0.5, None, 2)
    assert s["status"] == "met" and s["streak"] == 2
    assert s["met_since"] == date(2026, 3, 15)
    assert [h["met"] for h in s["history"]] == [False, False, True]


def test_met_since_is_the_start_of_the_current_run() -> None:
    s = evaluate(_points(0.6, 0.6, 0.1, 0.6, 0.6, 0.6), 0.5, None, 2)
    assert s["status"] == "met" and s["streak"] == 3
    assert s["met_since"] == date(2026, 5, 15)


def test_watch_when_the_run_is_too_short_or_the_watch_level_is_crossed() -> None:
    assert evaluate(_points(0.2, 0.6), 0.5, None, 2)["status"] == "watch"
    assert evaluate(_points(0.2, 0.4), 0.5, 0.35, 1)["status"] == "watch"
    s = evaluate(_points(0.6, 0.6, 0.2), 0.5, 0.35, 2)
    assert s["status"] == "not_met" and s["streak"] == 0 and s["met_since"] is None


def test_history_keeps_the_last_24() -> None:
    pts = [
        Point(date(2020 + i // 12, i % 12 + 1, 15), date(2030, 1, 15), 0.1, "v") for i in range(30)
    ]
    assert len(evaluate(pts, 0.5, None, 1)["history"]) == 24
