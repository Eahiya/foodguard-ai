"""What changed this month: forecast changes since the last model update, the biggest
national price moves in the latest month, and the global market drivers month on month.

Everything here is read from stored data. A forecast is compared with the newest archived
forecast of the same series from an earlier model version of the same mode; when there is
none (the first update of a mode) the page says so instead of guessing. Price moves use
observed (not filled-in) prices for two consecutive months only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Country, DriversMonthly, Forecast, ForecastArchive, PanelMonthly
from app.schemas.data import ChangesOut, DriverMove, ForecastChange, PriceMove
from app.services.common import active_version, add_months, current_from
from app.services.replays import _mode

BANDS = ("normal", "stress", "alert", "crisis")
SPIKE_STEP = 0.10  # a spike probability move this large counts as a change
GLOBAL_DRIVERS = (
    "ffpi",
    "intl_rice",
    "intl_wheat",
    "intl_maize",
    "intl_palm_oil",
    "intl_soybean_oil",
    "brent",
    "urea",
)


def pct(new: float, old: float | None) -> float | None:
    if old is None or old == 0:
        return None
    return (new / old - 1) * 100


def direction(before_band: str, after_band: str, before_spike: float, after_spike: float) -> str:
    """'up' or 'down' when the band moved or the spike probability moved by SPIKE_STEP."""
    step = BANDS.index(after_band) - BANDS.index(before_band)
    if step:
        return "up" if step > 0 else "down"
    delta = after_spike - before_spike
    if abs(delta) >= SPIKE_STEP:
        return "up" if delta > 0 else "down"
    return "same"


def compare(
    current: Iterable[Mapping[str, Any]], previous: Mapping[tuple[str, str], Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], int, int]:
    """Pair each current 1-month forecast with the previous one of its series.
    Returns (changed items, unchanged count, new series count). Pure."""
    changed: list[dict[str, Any]] = []
    same = new = 0
    for f in current:
        prev = previous.get((f["iso3"], f["commodity"]))
        if prev is None:
            new += 1
            continue
        d = direction(prev["alps_band"], f["alps_band"], prev["spike_prob"], f["spike_prob"])
        if d == "same":
            same += 1
            continue
        changed.append(
            {
                "iso3": f["iso3"],
                "country": f["country"],
                "commodity": f["commodity"],
                "direction": d,
                "before_model": prev["model_version"],
                "before_origin": prev["origin_month"],
                "after_origin": f["origin_month"],
                "before_band": prev["alps_band"],
                "after_band": f["alps_band"],
                "before_spike": prev["spike_prob"],
                "after_spike": f["spike_prob"],
            }
        )
    changed.sort(key=lambda c: (c["direction"] != "up", -abs(c["after_spike"] - c["before_spike"])))
    return changed, same, new


def price_moves(
    rows: Iterable[Mapping[str, Any]], series: Mapping[tuple[str, str], Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Latest month against the month before, for each series, observed prices only."""
    by_series: dict[tuple[str, str], dict[date, Mapping[str, Any]]] = {}
    for r in rows:
        by_series.setdefault((r["iso3"], r["commodity"]), {})[r["month"]] = r
    out = []
    for key, months in by_series.items():
        info = series.get(key)
        if info is None:
            continue
        last = max(months)
        now, before = months[last], months.get(add_months(last, -1))
        if before is None or now["imputed"] or before["imputed"]:
            continue
        change = pct(now["price_local"], before["price_local"])
        if change is None:
            continue
        out.append(
            {
                "iso3": key[0],
                "country": info["country"],
                "commodity": key[1],
                "month": last,
                "price": now["price_local"],
                "previous_price": before["price_local"],
                "change_pct": round(change, 2),
                "currency": now["currency"],
                "unit": now["unit"],
                "band": info["alps_band"],
            }
        )
    out.sort(key=lambda m: -abs(m["change_pct"]))
    return out


def driver_moves(rows: Iterable[tuple[date, Mapping[str, Any]]]) -> list[dict[str, Any]]:
    """Newest month with a value against the month before it, for each global driver."""
    values: dict[str, dict[date, float]] = {}
    for month, dv in rows:
        for k in GLOBAL_DRIVERS:
            v = dv.get(k)
            if isinstance(v, int | float):
                values.setdefault(k, {})[month] = float(v)
    out = []
    for k in GLOBAL_DRIVERS:
        series = values.get(k)
        if not series:
            continue
        last = max(series)
        prev = series.get(add_months(last, -1))
        change = pct(series[last], prev)
        out.append(
            {
                "key": k,
                "month": last,
                "value": series[last],
                "previous_value": prev,
                "change_pct": None if change is None else round(change, 2),
            }
        )
    return out


async def changes(session: AsyncSession) -> ChangesOut:
    demo = await _mode(session)
    mv = await active_version(session)
    if mv is None:
        return ChangesOut(is_demo=demo, model_version=None, previous_model=None)
    current = await current_from(session, mv)
    stmt = (
        select(Forecast, Country.name)
        .join(Country, Country.iso3 == Forecast.iso3)
        .where(Forecast.model_version_id == mv.id, Forecast.horizon == 1)
    )
    if current is not None:
        stmt = stmt.where(Forecast.origin_month >= current)
    now: list[dict[str, Any]] = [
        {
            "iso3": f.iso3,
            "commodity": f.commodity,
            "country": name,
            "origin_month": f.origin_month,
            "alps_band": f.alps_band,
            "spike_prob": f.spike_prob,
            "data_as_of": f.data_as_of,
        }
        for f, name in await session.execute(stmt)
    ]
    series: dict[tuple[str, str], dict[str, Any]] = {(f["iso3"], f["commodity"]): f for f in now}

    previous: dict[tuple[str, str], dict[str, Any]] = {}
    if series:
        archived = await session.execute(
            select(ForecastArchive)
            .where(
                ForecastArchive.is_demo == demo,
                ForecastArchive.horizon == 1,
                ForecastArchive.model_version != mv.version,
                tuple_(ForecastArchive.iso3, ForecastArchive.commodity).in_(series),
            )
            .order_by(ForecastArchive.published_at, ForecastArchive.origin_month)
        )
        for a in archived.scalars():  # newest last, so it wins
            previous[(a.iso3, a.commodity)] = {
                "model_version": a.model_version,
                "origin_month": a.origin_month,
                "alps_band": a.alps_band,
                "spike_prob": a.spike_prob,
            }
    changed, same, new = compare(now, previous)
    prev_models = sorted({p["model_version"] for p in previous.values()})

    moves: list[dict[str, Any]] = []
    if series:
        start = add_months(min(f["data_as_of"] for f in now), -1)
        rows = await session.execute(
            select(
                PanelMonthly.iso3,
                PanelMonthly.commodity,
                PanelMonthly.month,
                PanelMonthly.price_local,
                PanelMonthly.currency,
                PanelMonthly.unit,
                PanelMonthly.imputed,
            ).where(
                PanelMonthly.is_demo == demo,
                PanelMonthly.month >= start,
                tuple_(PanelMonthly.iso3, PanelMonthly.commodity).in_(series),
            )
        )
        moves = price_moves((r._asdict() for r in rows), series)

    newest = await session.scalar(
        select(func.max(DriversMonthly.month)).where(DriversMonthly.is_demo == demo)
    )
    drivers: list[dict[str, Any]] = []
    if newest is not None:
        seen: set[date] = set()
        picked: list[tuple[date, Mapping[str, Any]]] = []
        for month, dv in await session.execute(
            select(DriversMonthly.month, DriversMonthly.driver_values).where(
                DriversMonthly.is_demo == demo, DriversMonthly.month >= add_months(newest, -3)
            )
        ):
            if month not in seen:  # global drivers repeat for every country
                seen.add(month)
                picked.append((month, dv))
        drivers = driver_moves(picked)

    return ChangesOut(
        is_demo=demo,
        model_version=mv.version,
        previous_model=prev_models[-1] if prev_models else None,
        data_as_of=max((f["data_as_of"] for f in now), default=None),
        series=len(now),
        unchanged=same,
        new_series=new,
        forecast_changes=[ForecastChange(**c) for c in changed],
        price_moves=[PriceMove(**m) for m in moves],
        drivers=[DriverMove(**d) for d in drivers],
    )
