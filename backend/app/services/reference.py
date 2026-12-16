"""Countries, commodities and their data coverage."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Commodity, Country, PanelMonthly
from app.schemas.data import CommodityOut, CountryOut, CoverageCell, SeriesCoverage


async def coverage(session: AsyncSession) -> list[CoverageCell]:
    """Months of data per country × commodity, with the coverage-rule result."""
    rows = await session.execute(
        select(
            PanelMonthly.iso3,
            PanelMonthly.commodity,
            func.count(),
            func.min(PanelMonthly.month),
            func.max(PanelMonthly.month),
            func.bool_or(PanelMonthly.qualifies),
        )
        .group_by(PanelMonthly.iso3, PanelMonthly.commodity)
        .order_by(PanelMonthly.iso3, PanelMonthly.commodity)
    )
    return [
        CoverageCell(
            iso3=iso3, commodity=c, months=n, first_month=lo, last_month=hi, qualifies=bool(q)
        )
        for iso3, c, n, lo, hi, q in rows
    ]


async def list_countries(session: AsyncSession, with_data_only: bool) -> list[CountryOut]:
    by_country: dict[str, list[SeriesCoverage]] = defaultdict(list)
    for cell in await coverage(session):
        by_country[cell.iso3].append(SeriesCoverage(**cell.model_dump(exclude={"iso3"})))
    countries = await session.scalars(select(Country).order_by(Country.name))
    return [
        CountryOut(
            iso3=c.iso3,
            name=c.name,
            region=c.region,
            m49=c.m49,
            lat=c.lat,
            lon=c.lon,
            coverage=by_country.get(c.iso3, []),
        )
        for c in countries
        if not with_data_only or c.iso3 in by_country
    ]


async def list_commodities(session: AsyncSession) -> list[CommodityOut]:
    cells = await coverage(session)
    out = []
    for c in await session.scalars(select(Commodity).order_by(Commodity.code)):
        mine = [x for x in cells if x.commodity == c.code]
        firsts = [x.first_month for x in mine if x.first_month]
        lasts = [x.last_month for x in mine if x.last_month]
        out.append(
            CommodityOut(
                code=c.code,
                label=c.label,
                unit=c.unit,
                countries=len(mine),
                qualifying_countries=sum(x.qualifies for x in mine),
                first_month=min(firsts) if firsts else None,
                last_month=max(lasts) if lasts else None,
                observations=sum(x.months for x in mine),
            )
        )
    return out
