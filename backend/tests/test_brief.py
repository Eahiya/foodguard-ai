"""Plain-text brief: templates, intervals always shown, SMS size."""

from __future__ import annotations

from datetime import date

import pytest

from app.services.brief import LANGS, Lang, Line, T, render, risk_level, sms_parts

LINE = Line(
    commodity="rice",
    unit="BDT/KG",
    price=50.0,
    forecasts=[(1, 48.0, 51.0, 54.0), (3, 45.0, 55.0, 62.0)],
    spike_prob=0.42,
    spike_horizon=3,
    band="stress",
)


def _render(lang: Lang = "en", lines: list[Line] | None = None, demo: bool = False) -> str:
    return render(
        lang,
        "Bangladesh",
        date(2026, 11, 15),
        [LINE] if lines is None else lines,
        "v2026.12",
        date(2026, 11, 15),
        demo,
    )


def test_english_brief_shows_ranges_version_and_date() -> None:
    text = _render()
    assert text.splitlines()[0] == "FoodGuard AI: Bangladesh, prices to 2026-11"
    assert (
        "Rice: now 50.0 BDT/KG. 1 mo 51.0 (48.0-54.0), +2%. 3 mo 55.0 (45.0-62.0), +10%. "
        "Spike risk (3 mo) 42% moderate. ALPS: Stress." in text
    )
    assert "Model v2026.12, data to 2026-11" in text
    assert "DEMO" not in text
    assert "DEMO: synthetic data." in _render(demo=True)


@pytest.mark.parametrize("lang", LANGS)
def test_every_language_has_every_template(lang: Lang) -> None:
    assert set(T[lang]) == set(T["en"])
    for key in ("commodity", "level", "band"):
        assert set(T[lang][key]) == set(T["en"][key])
    text = _render(lang)
    assert "v2026.12" in text and "(45.0-62.0)" in text and "42%" in text


def test_no_forecasts() -> None:
    assert "No forecasts published" in _render(lines=[])


def test_risk_levels_and_sms_parts() -> None:
    assert [risk_level(p) for p in (0.1, 0.3, 0.6)] == ["low", "moderate", "high"]
    assert sms_parts("a" * 160) == 1 and sms_parts("a" * 161) == 2
    assert sms_parts("চ" * 70) == 1 and sms_parts("চ" * 71) == 2
