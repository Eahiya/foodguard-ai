"""People exposed: who lives where a price spike is forecast.

A country is exposed when any of its modelled staples has a spike probability at or
above the threshold at the chosen horizon (active model, latest origin per series).
Population and the poverty rate are the latest World Bank WDI values shipped in
``foodguard_ml/reference/population.csv``; a missing value stays missing and is left out
of the totals rather than estimated.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Country, Forecast
from app.schemas.data import ExposureOut
from app.services.common import active_version, current_from
from foodguard_ml.reference import population

SOURCE = "World Bank, World Development Indicators (SP.POP.TOTL, SI.POV.DDAY), CC BY 4.0"


def _int(v: Any) -> int | None:
    return None if v is None or pd.isna(v) else int(v)


def _float(v: Any) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


async def exposure(session: AsyncSession, horizon: int, threshold: float) -> ExposureOut:
    mv = await active_version(session)
    pop = population().set_index("iso3")
    lines = pop["poverty_line"].dropna().unique()
    base: dict[str, Any] = {
        "horizon": horizon,
        "threshold": threshold,
        "poverty_line": str(lines[0]) if len(lines) == 1 else None,
        "population_source": SOURCE,
    }
    if mv is None:
        return ExposureOut(
            **base,
            model_version=None,
            is_demo=False,
            data_as_of=None,
            countries_covered=0,
            countries_exposed=0,
            population_covered=0,
            people_exposed=0,
            poor_people_exposed=0,
            items=[],
        )
    rows = await session.execute(
        select(Forecast, Country.name)
        .join(Country, Country.iso3 == Forecast.iso3)
        .where(Forecast.model_version_id == mv.id, Forecast.horizon == horizon)
        .order_by(Forecast.origin_month)
    )
    latest: dict[tuple[str, str], tuple[Forecast, str]] = {}
    for f, name in rows:  # latest origin per series
        latest[(f.iso3, f.commodity)] = (f, name)
    # Series whose data stopped long ago say nothing about who is exposed now.
    current = await current_from(session, mv)
    out_of_date = [k for k, (f, _) in latest.items() if current and f.origin_month < current]
    for k in out_of_date:
        del latest[k]

    by_country: dict[str, list[Forecast]] = {}
    names: dict[str, str] = {}
    for (iso3, _), (f, name) in latest.items():
        by_country.setdefault(iso3, []).append(f)
        names[iso3] = name

    items: list[dict[str, Any]] = []
    for iso3, fs in by_country.items():
        hot = sorted((f for f in fs if f.spike_prob >= threshold), key=lambda f: -f.spike_prob)
        p = pop.loc[iso3] if iso3 in pop.index else None
        people = _int(p["population"]) if p is not None else None
        share = _float(p["poverty_share"]) if p is not None else None
        items.append(
            {
                "iso3": iso3,
                "country": names[iso3],
                "exposed": bool(hot),
                "max_spike_prob": max(f.spike_prob for f in fs),
                "commodities": [
                    {
                        "commodity": f.commodity,
                        "spike_prob": f.spike_prob,
                        "alps_band": f.alps_band,
                        "origin_month": f.origin_month,
                    }
                    for f in hot
                ],
                "population": people,
                "population_year": _int(p["population_year"]) if p is not None else None,
                "poverty_share": share,
                "poverty_year": _int(p["poverty_year"]) if p is not None else None,
                "people_in_poverty": (
                    round(people * share) if people and share is not None else None
                ),
            }
        )
    items.sort(key=lambda i: (not i["exposed"], -i["max_spike_prob"]))
    exposed = [i for i in items if i["exposed"]]
    as_of = [f.data_as_of for f, _ in latest.values()]
    return ExposureOut(
        **base,
        model_version=mv.version,
        is_demo=mv.is_demo,
        data_as_of=max(as_of) if as_of else None,
        series_out_of_date=len(out_of_date),
        countries_covered=len(items),
        countries_exposed=len(exposed),
        population_covered=sum(i["population"] or 0 for i in items),
        people_exposed=sum(i["population"] or 0 for i in exposed),
        poor_people_exposed=sum(i["people_in_poverty"] or 0 for i in exposed),
        items=items,
    )
