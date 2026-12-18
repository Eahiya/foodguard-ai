"""Track record: every published forecast, scored against the price that came in.

Publishing copies each forecast into ``forecast_archive``, which is never updated. Here a
forecast *matures* once its target month has an observed (not filled-in) price. The live
numbers sit next to the same measures from the back-test hold-out, so a reader can see
whether the model does as well in use as it did on past data. Which mode is shown follows
the active model, like the other pages.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Country, FeaturesMonthly, ForecastArchive, PanelMonthly
from app.schemas.data import TrackHorizon, TrackRecordItem, TrackRecordOut, TrackSpike
from app.services.common import STALE_MONTHS, active_version
from app.services.models import INTERVAL_MODEL
from app.services.replays import _mode
from foodguard_ml import config as ml_config
from foodguard_ml.labels.alps import alps_band

ALERT = 2  # band index of Alert (Normal 0, Stress 1, Alert 2, Crisis 3)
ITEM_LIMIT = 300


@dataclass(frozen=True)
class Observed:
    price_local: float
    price_usd: float | None
    imputed: bool

    def price(self, basis: str) -> float | None:
        return self.price_usd if basis == "usd" else self.price_local


def add_months(d: date, n: int) -> date:
    return (pd.Timestamp(d) + pd.DateOffset(months=n)).date()


def realised_spike(
    bands: Mapping[tuple[str, str, date], int | None], iso3: str, commodity: str, origin: date
) -> int | None:
    """1 if any of the next 3 months is Alert or Crisis, 0 if all three are known and
    calmer, None while any is unknown (the same rule as the training label)."""
    seen = [bands.get((iso3, commodity, add_months(origin, k))) for k in (1, 2, 3)]
    if any(b is not None and b >= ALERT for b in seen):
        return 1
    if all(b is not None for b in seen):
        return 0
    return None


def score(
    archive: Iterable[tuple[ForecastArchive, str]],
    prices: Mapping[tuple[str, str, date], Observed],
    latest: Mapping[tuple[str, str], date],
    bands: Mapping[tuple[str, str, date], int | None],
    threshold: float,
    current_from: date | None = None,
) -> dict[str, Any]:
    """Score archived forecasts. Pure: the database reads happen in ``track_record``.
    A series whose last price is older than ``current_from`` has stopped reporting, so its
    unscored forecasts will never be scored and do not count as waiting."""
    rows = list(archive)
    items: list[dict[str, Any]] = []
    pending: list[date] = []
    unscored = 0
    spike_pairs: list[tuple[float, int]] = []
    for f, country in rows:
        key = (f.iso3, f.commodity)
        if f.horizon == 1:  # one spike probability per series and origin
            y = realised_spike(bands, f.iso3, f.commodity, f.origin_month)
            if y is not None:
                spike_pairs.append((f.spike_prob, y))
        obs = prices.get((f.iso3, f.commodity, f.target_month))
        actual = obs.price(f.price_basis) if obs is not None and not obs.imputed else None
        if actual is None:
            last = latest.get(key)
            stopped = last is not None and current_from is not None and last < current_from
            if not stopped and (last is None or f.target_month > last):
                pending.append(f.target_month)
            else:
                unscored += 1
            continue
        start = prices.get((f.iso3, f.commodity, f.origin_month))
        items.append(
            {
                "iso3": f.iso3,
                "country": country,
                "commodity": f.commodity,
                "model_version": f.model_version,
                "origin_month": f.origin_month,
                "horizon": f.horizon,
                "target_month": f.target_month,
                "p10": f.p10,
                "p50": f.p50,
                "p90": f.p90,
                "price_basis": f.price_basis,
                "realised": actual,
                "inside": f.p10 <= actual <= f.p90,
                "abs_pct_error": abs(f.p50 - actual) / actual,
                "origin_price": start.price(f.price_basis) if start is not None else None,
                "published_at": f.published_at,
            }
        )

    horizons = []
    for h in ml_config.HORIZONS_MONTHS:
        mine = [i for i in items if i["horizon"] == h]
        naive = [i for i in mine if i["origin_price"] is not None]
        horizons.append(
            {
                "horizon": h,
                "matured": len(mine),
                "coverage_80": _mean([i["inside"] for i in mine]),
                "mape": _mean([i["abs_pct_error"] for i in mine]),
                "beat_no_change": _mean(
                    [
                        abs(i["p50"] - i["realised"]) < abs(i["origin_price"] - i["realised"])
                        for i in naive
                    ]
                ),
            }
        )
    warned = [(p, y) for p, y in spike_pairs if p >= threshold]
    spikes = [(p, y) for p, y in spike_pairs if y == 1]
    spike = {
        "scored": len(spike_pairs),
        "brier": _mean([(p - y) ** 2 for p, y in spike_pairs]),
        "warnings": len(warned),
        "warnings_followed_by_spike": sum(y for _, y in warned),
        "spikes": len(spikes),
        "spikes_warned": sum(1 for p, _ in spikes if p >= threshold),
    }
    items.sort(key=lambda i: (i["target_month"], i["country"], i["commodity"]), reverse=True)
    return {
        "forecasts": len(rows),
        "matured": len(items),
        "pending": len(pending),
        "unscored": unscored,
        "next_maturity": min(pending) if pending else None,
        "first_published": min((f.published_at for f, _ in rows), default=None),
        "horizons": horizons,
        "spike": spike,
        "items": items,
    }


def _mean(values: list[Any]) -> float | None:
    return float(np.mean([float(v) for v in values])) if values else None


def _backtest(metrics: dict[str, Any], point: str | None) -> dict[str, Any]:
    holdout = metrics.get("pooled", {}).get("holdout", {})
    out: dict[str, Any] = {}
    for h in ml_config.HORIZONS_MONTHS:
        models = holdout.get(f"h{h}", {})
        mape = models.get(point, {}).get("mape") if point else None
        out[h] = {
            "backtest_coverage_80": models.get(INTERVAL_MODEL, {}).get("coverage_80"),
            "backtest_mape": mape / 100 if mape is not None else None,  # stored in percent
        }
    out["brier"] = metrics.get("classification", {}).get("holdout", {}).get("brier")
    return out


async def track_record(
    session: AsyncSession, iso3: str | None = None, commodity: str | None = None
) -> TrackRecordOut:
    demo = await _mode(session)
    stmt = (
        select(ForecastArchive, Country.name)
        .join(Country, Country.iso3 == ForecastArchive.iso3)
        .where(ForecastArchive.is_demo == demo)
    )
    if iso3:
        stmt = stmt.where(ForecastArchive.iso3 == iso3.upper())
    if commodity:
        stmt = stmt.where(ForecastArchive.commodity == commodity)
    archive = [(f, name) for f, name in await session.execute(stmt)]

    prices: dict[tuple[str, str, date], Observed] = {}
    latest: dict[tuple[str, str], date] = {}
    bands: dict[tuple[str, str, date], int | None] = {}
    series = {(f.iso3, f.commodity) for f, _ in archive}
    if series:
        start = min(f.origin_month for f, _ in archive)
        in_series = tuple_(PanelMonthly.iso3, PanelMonthly.commodity).in_(series)
        for r in await session.execute(
            select(
                PanelMonthly.iso3,
                PanelMonthly.commodity,
                PanelMonthly.month,
                PanelMonthly.price_local,
                PanelMonthly.price_usd,
                PanelMonthly.imputed,
            ).where(in_series, PanelMonthly.month >= start, PanelMonthly.is_demo == demo)
        ):
            prices[(r.iso3, r.commodity, r.month)] = Observed(r.price_local, r.price_usd, r.imputed)
            k = (r.iso3, r.commodity)
            latest[k] = max(latest.get(k, r.month), r.month)
        feats = [
            (r.iso3, r.commodity, r.month, r.alps)
            for r in await session.execute(
                select(
                    FeaturesMonthly.iso3,
                    FeaturesMonthly.commodity,
                    FeaturesMonthly.month,
                    FeaturesMonthly.features["alps_now"].astext.label("alps"),
                ).where(
                    tuple_(FeaturesMonthly.iso3, FeaturesMonthly.commodity).in_(series),
                    FeaturesMonthly.month > start,
                )
            )
        ]
        values = np.array([float(a) if a not in (None, "null") else np.nan for *_, a in feats])
        idx = alps_band(values) if len(values) else np.array([])
        for (i3, com, month, _), b in zip(feats, idx, strict=True):
            bands[(i3, com, month)] = None if pd.isna(b) else int(b)

    threshold = ml_config.SPIKE_THRESHOLD
    newest = await session.scalar(
        select(func.max(PanelMonthly.month)).where(PanelMonthly.is_demo == demo)
    )
    current = add_months(newest, -STALE_MONTHS) if newest else None
    scored = score(archive, prices, latest, bands, threshold, current)
    mv = await active_version(session)
    bt = _backtest(mv.metrics or {}, (mv.config or {}).get("point_model")) if mv else {}
    horizons = [TrackHorizon(**h, **bt.get(h["horizon"], {})) for h in scored.pop("horizons")]
    spike = TrackSpike(**scored.pop("spike"), backtest_brier=bt.get("brier"))
    items = [TrackRecordItem(**i) for i in scored.pop("items")[:ITEM_LIMIT]]
    return TrackRecordOut(
        is_demo=demo,
        threshold=threshold,
        horizons=horizons,
        spike=spike,
        items=items,
        **scored,
    )
