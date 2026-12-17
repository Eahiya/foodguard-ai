"""A plain-text brief of a country's latest forecasts, small enough for SMS or WhatsApp.

For low-bandwidth users: no charts, no JavaScript, a few hundred characters. Every line
still carries the interval, and the footer the model version and data date. The text is
built from fixed templates in a few languages: no free text is generated.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Forecast, PanelMonthly
from app.services.common import get_country, version_by_name

Lang = Literal["en", "fr", "es", "bn"]
LANGS: tuple[Lang, ...] = ("en", "fr", "es", "bn")
LANG_NAMES: dict[Lang, str] = {"en": "English", "fr": "Français", "es": "Español", "bn": "বাংলা"}

T: dict[Lang, dict[str, Any]] = {
    "en": {
        "head": "FoodGuard AI: {country}, prices to {month}",
        "commodity": {
            "rice": "Rice",
            "wheat": "Wheat",
            "maize": "Maize",
            "vegetable_oil": "Vegetable oil",
        },
        "now": "now",
        "months": "{h} mo",
        "risk": "Spike risk ({h} mo)",
        "level": {"low": "low", "moderate": "moderate", "high": "high"},
        "band": {"normal": "Normal", "stress": "Stress", "alert": "Alert", "crisis": "Crisis"},
        "none": "no forecast",
        "foot": "Model {version}, data to {data}. 80% ranges in brackets. "
        "Decision support, not a certainty.",
        "demo": "DEMO: synthetic data.",
        "empty": "No forecasts published for this country.",
    },
    "fr": {
        "head": "FoodGuard AI : {country}, prix jusqu'à {month}",
        "commodity": {
            "rice": "Riz",
            "wheat": "Blé",
            "maize": "Maïs",
            "vegetable_oil": "Huile végétale",
        },
        "now": "actuel",
        "months": "{h} mois",
        "risk": "Risque de flambée ({h} mois)",
        "level": {"low": "faible", "moderate": "modéré", "high": "élevé"},
        "band": {"normal": "Normale", "stress": "Tension", "alert": "Alerte", "crisis": "Crise"},
        "none": "pas de prévision",
        "foot": "Modèle {version}, données jusqu'à {data}. Fourchettes à 80 % entre "
        "parenthèses. Aide à la décision, pas une certitude.",
        "demo": "DÉMO : données synthétiques.",
        "empty": "Aucune prévision publiée pour ce pays.",
    },
    "es": {
        "head": "FoodGuard AI: {country}, precios hasta {month}",
        "commodity": {
            "rice": "Arroz",
            "wheat": "Trigo",
            "maize": "Maíz",
            "vegetable_oil": "Aceite vegetal",
        },
        "now": "actual",
        "months": "{h} mes",
        "risk": "Riesgo de alza brusca ({h} mes)",
        "level": {"low": "bajo", "moderate": "moderado", "high": "alto"},
        "band": {"normal": "Normal", "stress": "Estrés", "alert": "Alerta", "crisis": "Crisis"},
        "none": "sin pronóstico",
        "foot": "Modelo {version}, datos hasta {data}. Rangos del 80 % entre paréntesis. "
        "Apoyo a la decisión, no una certeza.",
        "demo": "DEMO: datos sintéticos.",
        "empty": "No hay pronósticos publicados para este país.",
    },
    "bn": {
        "head": "FoodGuard AI: {country}, {month} পর্যন্ত দাম",
        "commodity": {
            "rice": "চাল",
            "wheat": "গম",
            "maize": "ভুট্টা",
            "vegetable_oil": "ভোজ্য তেল",
        },
        "now": "এখন",
        "months": "{h} মাস",
        "risk": "দাম হঠাৎ বাড়ার ঝুঁকি ({h} মাস)",
        "level": {"low": "কম", "moderate": "মাঝারি", "high": "বেশি"},
        "band": {"normal": "স্বাভাবিক", "stress": "চাপ", "alert": "সতর্কতা", "crisis": "সংকট"},
        "none": "পূর্বাভাস নেই",
        "foot": "মডেল {version}, তথ্য {data} পর্যন্ত। বন্ধনীতে ৮০% সম্ভাব্য সীমা। "
        "সিদ্ধান্তে সহায়তার জন্য, নিশ্চিত পূর্বাভাস নয়।",
        "demo": "ডেমো: কৃত্রিম তথ্য।",
        "empty": "এই দেশের জন্য কোনো পূর্বাভাস প্রকাশিত হয়নি।",
    },
}


def risk_level(p: float) -> str:
    """Same cut-offs as the web app (``frontend/lib/risk.ts``)."""
    return "high" if p >= 0.6 else "moderate" if p >= 0.3 else "low"


def num(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= 100 else f"{x:.1f}" if abs(x) >= 10 else f"{x:.2f}"


def month(d: date) -> str:
    return d.strftime("%Y-%m")


@dataclass(frozen=True)
class Line:
    commodity: str
    unit: str  # e.g. "BDT/kg"
    price: float | None
    forecasts: list[tuple[int, float, float, float]]  # horizon, p10, p50, p90
    spike_prob: float | None
    spike_horizon: int | None
    band: str | None


def render(
    lang: Lang,
    country: str,
    last_month: date | None,
    lines: list[Line],
    version: str | None,
    data_as_of: date | None,
    is_demo: bool,
) -> str:
    t = T[lang]
    if not lines or version is None:
        return "\n".join([t["head"].format(country=country, month="–"), t["empty"]])
    out = [t["head"].format(country=country, month=month(last_month) if last_month else "–")]
    for ln in lines:
        parts = [f"{t['commodity'].get(ln.commodity, ln.commodity)}:"]
        if ln.price is not None:
            parts.append(f"{t['now']} {num(ln.price)} {ln.unit}".rstrip() + ".")
        if not ln.forecasts:
            parts.append(t["none"] + ".")
        for h, p10, p50, p90 in ln.forecasts:
            change = f", {p50 / ln.price - 1:+.0%}" if ln.price else ""
            parts.append(f"{t['months'].format(h=h)} {num(p50)} ({num(p10)}-{num(p90)}){change}.")
        if ln.spike_prob is not None and ln.spike_horizon is not None:
            level = t["level"][risk_level(ln.spike_prob)]
            risk = t["risk"].format(h=ln.spike_horizon)
            parts.append(f"{risk} {ln.spike_prob:.0%} {level}.")
        if ln.band:
            parts.append(f"ALPS: {t['band'].get(ln.band, ln.band)}.")
        out.append(" ".join(parts))
    out.append(t["foot"].format(version=version, data=month(data_as_of) if data_as_of else "–"))
    if is_demo:
        out.append(t["demo"])
    return "\n".join(out)


def sms_parts(text: str) -> int:
    """SMS messages needed: 160/153 characters for plain ASCII, 70/67 for anything else
    (an estimate: GSM-7 also covers some accented letters)."""
    single, multi = (160, 153) if text.isascii() else (70, 67)
    n = len(text)
    return 1 if n <= single else math.ceil(n / multi)


async def brief(
    session: AsyncSession, iso3: str, lang: Lang, version: str | None = None
) -> dict[str, Any]:
    country = await get_country(session, iso3)
    mv = await version_by_name(session, version)
    lines: list[Line] = []
    latest_month: date | None = None
    data_as_of: date | None = None
    if mv is not None:
        rows = list(
            await session.scalars(
                select(Forecast)
                .where(Forecast.model_version_id == mv.id, Forecast.iso3 == country.iso3)
                .order_by(Forecast.commodity, Forecast.origin_month.desc(), Forecast.horizon)
            )
        )
        by_commodity: dict[str, list[Forecast]] = {}
        for f in rows:  # keep the latest origin month of each commodity
            first = by_commodity.setdefault(f.commodity, [f])
            if f is not first[0] and f.origin_month == first[0].origin_month:
                first.append(f)
        for commodity, fcs in by_commodity.items():
            last = await session.scalar(
                select(PanelMonthly)
                .where(PanelMonthly.iso3 == country.iso3, PanelMonthly.commodity == commodity)
                .order_by(PanelMonthly.month.desc())
                .limit(1)
            )
            unit = "/".join(x for x in (last.currency, last.unit) if x) if last else ""
            longest = max(fcs, key=lambda f: f.horizon)
            lines.append(
                Line(
                    commodity=commodity,
                    unit=unit,
                    price=last.price_local if last else None,
                    forecasts=[(f.horizon, f.p10, f.p50, f.p90) for f in fcs],
                    spike_prob=longest.spike_prob,
                    spike_horizon=longest.horizon,
                    band=longest.alps_band,
                )
            )
            if last and (latest_month is None or last.month > latest_month):
                latest_month = last.month
            for f in fcs:
                if data_as_of is None or f.data_as_of > data_as_of:
                    data_as_of = f.data_as_of
    text = render(
        lang,
        country.name,
        latest_month,
        lines,
        mv.version if mv else None,
        data_as_of,
        bool(mv and mv.is_demo),
    )
    return {
        "iso3": country.iso3,
        "lang": lang,
        "text": text,
        "chars": len(text),
        "sms_parts": sms_parts(text),
        "model_version": mv.version if mv else None,
        "data_as_of": data_as_of,
        "languages": [{"code": c, "name": LANG_NAMES[c]} for c in LANGS],
    }
