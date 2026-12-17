"""Market-level detail: each market's price against the national median.

The model forecasts the national median only. A market's "projected" price applies the
national forecast's median change to that market's latest price, and only for markets
that reported in the latest month; it is labelled as such everywhere it is shown.
"""

from __future__ import annotations

from datetime import date
from typing import Any, cast

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Forecast, Market, PanelMonthly, PriceObservation
from app.schemas.data import MarketsOut
from app.services.common import active_version, check_commodity, get_country
from app.services.replays import _mode
from foodguard_ml import config as ml_config


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def _num(v: Any) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def summarise(
    prices: pd.DataFrame, national: pd.DataFrame, change: dict[str, float]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Path (spread per month) and one row per market (pure).

    ``prices``: id, name, admin1, lat, lon, month, price. ``national``: month, price.
    """
    nat = dict(zip(national["month"], national["price"], strict=True))
    latest_nat = max(nat) if nat else None
    path = []
    if not prices.empty:
        g = prices.groupby("month")["price"]
        stats = pd.DataFrame(
            {
                "p25": g.quantile(0.25),
                "median": g.median(),
                "p75": g.quantile(0.75),
                "low": g.min(),
                "high": g.max(),
                "markets": g.count(),
            }
        )
        for month in sorted(set(stats.index) | set(nat)):
            s = stats.loc[month] if month in stats.index else None
            path.append(
                {
                    "month": month,
                    "national": _num(nat.get(month)),
                    **{
                        k: (_num(s[k]) if s is not None else None)
                        for k in ("p25", "median", "p75", "low", "high")
                    },
                    "markets": int(s["markets"]) if s is not None else 0,
                }
            )
    rows: list[dict[str, Any]] = []
    for key, grp in prices.groupby(["id", "name", "admin1"], sort=False):
        mid, name, admin1 = cast(tuple[int, str, str], key)
        grp = grp.sort_values("month")
        last = grp.iloc[-1]
        when: date = last["month"]
        by_month = dict(zip(grp["month"], grp["price"], strict=True))
        back = (pd.Timestamp(when) - pd.DateOffset(months=3)).date()
        prev = by_month.get(back)
        n = nat.get(when)
        behind = _months_between(when, latest_nat) if latest_nat else 0
        rows.append(
            {
                "id": int(mid),
                "name": name,
                "admin1": admin1,
                "lat": _num(last["lat"]),
                "lon": _num(last["lon"]),
                "latest_month": when,
                "price": float(last["price"]),
                "vs_national": float(last["price"]) / n - 1 if n else None,
                "change_3m": float(last["price"]) / prev - 1 if prev else None,
                "months_reported": len(grp),
                "months_behind": behind,
                "projected": (
                    {h: float(last["price"]) * (1 + c) for h, c in change.items()}
                    if behind == 0
                    else {}
                ),
            }
        )
    rows.sort(
        key=lambda r: (r["months_behind"] > 0, r["vs_national"] is None, r["vs_national"] or 0)
    )
    return path, rows


async def markets(session: AsyncSession, iso3: str, commodity: str) -> MarketsOut:
    country = await get_country(session, iso3)
    await check_commodity(session, commodity)
    basis = "usd" if ml_config.PRICE_CURRENCY == "usd" else "local"
    demo = await _mode(session)
    mv = await active_version(session)

    panel = list(
        await session.scalars(
            select(PanelMonthly)
            .where(PanelMonthly.iso3 == country.iso3, PanelMonthly.commodity == commodity)
            .order_by(PanelMonthly.month.desc())
            .limit(ml_config.MARKET_MONTHS)
        )
    )
    national = pd.DataFrame(
        [
            {"month": p.month, "price": p.price_usd if basis == "usd" else p.price_local}
            for p in panel
            if not p.imputed
        ],
        columns=["month", "price"],
    ).dropna()
    first = min((p.month for p in panel), default=None)

    query = (
        select(
            Market.id,
            Market.name,
            Market.admin1,
            Market.lat,
            Market.lon,
            PriceObservation.date,
            PriceObservation.usdprice if basis == "usd" else PriceObservation.price,
        )
        .join(Market, Market.id == PriceObservation.market_id)
        .where(Market.iso3 == country.iso3, PriceObservation.commodity == commodity)
    )
    if first is not None:
        query = query.where(PriceObservation.date >= first)
    prices = pd.DataFrame(
        (await session.execute(query)).all(),
        columns=["id", "name", "admin1", "lat", "lon", "month", "price"],
    ).dropna(subset=["price"])

    change: dict[str, float] = {}
    data_as_of = None
    if mv is not None and panel:
        fs = list(
            await session.scalars(
                select(Forecast)
                .where(
                    Forecast.model_version_id == mv.id,
                    Forecast.iso3 == country.iso3,
                    Forecast.commodity == commodity,
                )
                .order_by(Forecast.origin_month.desc(), Forecast.horizon)
            )
        )
        nat = dict(zip(national["month"], national["price"], strict=True))
        latest = [f for f in fs if fs and f.origin_month == fs[0].origin_month]
        for f in latest:
            base = nat.get(f.origin_month)
            if base:
                change[str(f.horizon)] = f.p50 / base - 1
            data_as_of = f.data_as_of
    # Only markets that report in the national latest month get a projection.
    if national.empty or (change and max(national["month"]) != latest[0].origin_month):
        change = {}

    path, rows = summarise(prices, national, change)
    last_panel = panel[0] if panel else None
    return MarketsOut(
        iso3=country.iso3,
        country=country.name,
        commodity=commodity,
        unit=last_panel.unit if last_panel else None,
        currency="USD" if basis == "usd" else (last_panel.currency if last_panel else None),
        price_basis=basis,
        is_demo=demo,
        model_version=mv.version if mv else None,
        data_as_of=data_as_of,
        latest_month=max(national["month"]) if not national.empty else None,
        national_price=(
            float(national.sort_values("month")["price"].iloc[-1]) if not national.empty else None
        ),
        forecast_change=change,
        path=path,
        markets=rows,
    )
