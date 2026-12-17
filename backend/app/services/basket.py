"""Household food-basket cost: today's cost of a monthly basket and its forecast.

The household enters the quantities (nothing is assumed): the service prices each line
with the latest observed price and the active model's forecasts. Totals add the lines'
10th, 50th and 90th percentiles, which assumes the prices move together: the range is
therefore wider than a joint interval would be, never narrower.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Forecast, PanelMonthly
from app.schemas.data import BasketLine, BasketOut
from app.services.common import active_version, check_commodity, get_country
from foodguard_ml import config as ml_config

MAX_LINES = 8


def parse_items(raw: str) -> dict[str, float]:
    """``"rice:30,vegetable_oil:2"`` → {"rice": 30.0, "vegetable_oil": 2.0}."""
    items: dict[str, float] = {}
    for part in raw.split(","):
        code, _, qty = part.partition(":")
        try:
            value = float(qty)
        except ValueError as exc:
            raise AppError("validation_error", f"Bad quantity in {part!r}", 422) from exc
        if not 0 < value <= 10_000:
            raise AppError("validation_error", "Quantities must be above 0 and at most 10000", 422)
        if code in items:
            raise AppError("validation_error", f"{code} appears twice", 422)
        items[code] = value
    if len(items) > MAX_LINES:
        raise AppError("validation_error", f"At most {MAX_LINES} items", 422)
    return items


async def basket(session: AsyncSession, iso3: str, raw_items: str) -> BasketOut:
    country = await get_country(session, iso3)
    items = parse_items(raw_items)
    basis = ml_config.PRICE_CURRENCY if ml_config.PRICE_CURRENCY in ("local", "usd") else "local"
    mv = await active_version(session)
    lines: list[BasketLine] = []
    currency: str | None = "USD" if basis == "usd" else None
    data_as_of = None
    for code, qty in items.items():
        await check_commodity(session, code)
        last = await session.scalar(
            select(PanelMonthly)
            .where(PanelMonthly.iso3 == country.iso3, PanelMonthly.commodity == code)
            .order_by(PanelMonthly.month.desc())
            .limit(1)
        )
        if last is None:
            lines.append(_missing(code, qty, f"No {code} prices for {country.name}"))
            continue
        if basis == "local":
            currency = currency or last.currency
            if last.currency != currency:  # cannot add different currencies
                lines.append(_missing(code, qty, f"Priced in {last.currency}, not {currency}"))
                continue
        price = last.price_usd if basis == "usd" else last.price_local
        rows = []
        if mv is not None:
            rows = list(
                await session.scalars(
                    select(Forecast)
                    .where(
                        Forecast.model_version_id == mv.id,
                        Forecast.iso3 == country.iso3,
                        Forecast.commodity == code,
                    )
                    .order_by(Forecast.origin_month.desc(), Forecast.horizon)
                )
            )
        latest = [f for f in rows if f.origin_month == rows[0].origin_month] if rows else []
        forecast = {
            str(f.horizon): {"p10": f.p10 * qty, "p50": f.p50 * qty, "p90": f.p90 * qty}
            for f in latest
        }
        if latest:
            data_as_of = max(data_as_of or latest[0].data_as_of, latest[0].data_as_of)
        lines.append(
            BasketLine(
                commodity=code,
                quantity=qty,
                unit=last.unit,
                price_month=last.month,
                price=price,
                cost_now=price * qty if price is not None else None,
                forecast=forecast,
                spike_prob=latest[0].spike_prob if latest else None,
                missing=None if latest else "No forecast from the active model",
            )
        )

    priced = [ln for ln in lines if ln.missing is None and ln.cost_now is not None]
    complete = bool(lines) and len(priced) == len(lines)
    totals: dict[str, dict[str, float]] = {}
    cost_now = sum(ln.cost_now or 0.0 for ln in priced) if priced else None
    for h in (str(h) for h in ml_config.HORIZONS_MONTHS):
        if priced and all(h in ln.forecast for ln in priced):
            t = {q: sum(ln.forecast[h][q] for ln in priced) for q in ("p10", "p50", "p90")}
            if cost_now:
                t["change"] = t["p50"] / cost_now - 1
            totals[h] = t
    return BasketOut(
        iso3=country.iso3,
        country=country.name,
        currency=currency,
        price_basis=basis,
        model_version=mv.version if mv else None,
        is_demo=mv.is_demo if mv else False,
        data_as_of=data_as_of,
        lines=lines,
        cost_now=cost_now,
        forecast=totals,
        complete=complete,
    )


def _missing(code: str, qty: float, why: str) -> BasketLine:
    return BasketLine(
        commodity=code,
        quantity=qty,
        unit=None,
        price_month=None,
        price=None,
        cost_now=None,
        forecast={},
        spike_prob=None,
        missing=why,
    )
