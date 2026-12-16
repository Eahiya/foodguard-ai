"""Re-score a series' latest forecast with adjusted drivers.

The latest feature row (the one the published forecast used) is copied and the driver
features are shifted:

* fuel +p%: ``brent_log_l1`` and ``brent_chg_3m`` + log(1 + p) (a shock in the last month);
* FX +p% (local currency per US$): ``fx_chg_1m`` and ``fx_chg_3m`` + log(1 + p);
* rainfall k σ: ``rain_anom_l1..l3`` + k × σ, where σ is the standard deviation of this
  country's rainfall anomaly over its history (a season-long shift);
* world price +p%: ``intl_logp_l1`` and ``intl_chg_3m`` + log(1 + p);
* conflict +p%: the four conflict features are log(1 + count), so the count becomes
  count × (1 + p): new value = log(1 + (exp(v) − 1) × (1 + p)).

Both rows go through the same bundle code as publishing (``ModelBundle.predict_rows``),
so with no adjustment the baseline equals the published forecast.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.errors import AppError
from app.db.models import FeaturesMonthly, ModelVersion
from app.schemas.whatif import (
    Adjustments,
    FeatureChange,
    HorizonDelta,
    ScenarioForecast,
    WhatIfRequest,
    WhatIfResponse,
)
from app.services.common import active_version, add_months, check_commodity, get_country
from foodguard_ml import config as ml_config
from foodguard_ml.models import registry
from foodguard_ml.models.bundle import ModelBundle

RAIN_FEATURES = ("rain_anom_l1", "rain_anom_l2", "rain_anom_l3")
CONFLICT_FEATURES = (
    "conflict_events_l1",
    "conflict_fatalities_l1",
    "conflict_events_3m",
    "conflict_fatalities_3m",
)


def bundle_dir(version: str, path: str) -> Path:
    """Where the version's files are. The stored path is absolute for the machine that
    published it (``/srv/ml/artefacts`` in Docker); when it is not there, look for the
    same version under this process's artefacts directory."""
    stored = Path(path)
    if (stored / "model.joblib").exists():
        return stored
    local = Path(ml_config.ARTEFACTS_DIR) / stored.parent.name / version
    if (local / "model.joblib").exists():
        return local
    raise AppError(
        "model_unavailable",
        f"The files of model {version} are not available to the API; "
        "check that ml/artefacts is mounted or re-publish the model.",
        503,
    )


@lru_cache(maxsize=2)
def load_bundle(version: str, path: str) -> ModelBundle:
    """Bundles are loaded once per version (a few MB each)."""
    return registry.load(bundle_dir(version, path))


def _shift(row: dict[str, Any], names: tuple[str, ...], delta: float) -> None:
    for name in names:
        value = row.get(name)
        if value is not None and math.isfinite(float(value)):
            row[name] = float(value) + delta


def apply_adjustments(
    features: dict[str, Any], adj: Adjustments, rain_sigma: float
) -> dict[str, Any]:
    """A copy of ``features`` with the driver shocks applied."""
    out = dict(features)
    if adj.fuel_pct:
        _shift(out, ("brent_log_l1", "brent_chg_3m"), math.log1p(adj.fuel_pct / 100))
    if adj.fx_pct:
        _shift(out, ("fx_chg_1m", "fx_chg_3m"), math.log1p(adj.fx_pct / 100))
    if adj.rainfall_sigma:
        _shift(out, RAIN_FEATURES, adj.rainfall_sigma * rain_sigma)
    if adj.conflict_pct:
        factor = 1 + adj.conflict_pct / 100
        for name in CONFLICT_FEATURES:
            value = out.get(name)
            if value is not None and math.isfinite(float(value)):
                out[name] = math.log1p(math.expm1(float(value)) * factor)
    if adj.intl_price_pct:
        _shift(out, ("intl_logp_l1", "intl_chg_3m"), math.log1p(adj.intl_price_pct / 100))
    return out


def _score(
    bundle: ModelBundle, rows: list[dict[str, Any]], country: str
) -> list[list[dict[str, Any]]]:
    """Per row, per horizon: change quantiles, spike probability and explanations."""
    frame = pd.DataFrame(rows)
    pred = bundle.predict_rows(frame)
    out = []
    for i in range(len(frame)):
        per_h = []
        for h, hp in sorted(pred.horizons.items()):
            per_h.append(
                {
                    "horizon": h,
                    "lo": float(hp.lo[i]),
                    "p50": float(hp.p50[i]),
                    "hi": float(hp.hi[i]),
                    "spike_prob": float(np.clip(pred.spike_prob[i], 0, 1)),
                    **ModelBundle.describe_row(pred, frame, i, h, country),
                }
            )
        out.append(per_h)
    return out


async def run(session: AsyncSession, req: WhatIfRequest) -> WhatIfResponse:
    country = await get_country(session, req.iso3)
    await check_commodity(session, req.commodity)
    mv: ModelVersion | None = await active_version(session)
    if mv is None:
        raise AppError("no_model", "No active model; publish one first", 409)
    rows = list(
        await session.scalars(
            select(FeaturesMonthly)
            .where(
                FeaturesMonthly.iso3 == country.iso3,
                FeaturesMonthly.commodity == req.commodity,
                FeaturesMonthly.feature_set == ml_config.FEATURE_SET,
            )
            .order_by(FeaturesMonthly.month)
        )
    )
    priced = [r for r in rows if r.features.get("logp_l0") is not None]
    if not priced:
        raise AppError("not_found", f"No {req.commodity} data for {country.iso3}", 404)
    latest = priced[-1]
    rain = [
        float(r.features["rain_anom_l1"])
        for r in rows
        if r.features.get("rain_anom_l1") is not None
    ]
    rain_sigma = float(np.std(rain)) if len(rain) > 1 else 0.0

    base = {**latest.features, "iso3": country.iso3, "commodity": req.commodity}
    shocked = apply_adjustments(base, req.adjustments, rain_sigma)
    bundle = await run_in_threadpool(load_bundle, mv.version, mv.artefact_path)
    scored = await run_in_threadpool(_score, bundle, [base, shocked], country.name)

    logp0 = float(base["logp_l0"])

    def forecasts(per_h: list[dict[str, Any]]) -> list[ScenarioForecast]:
        return [
            ScenarioForecast(
                horizon=p["horizon"],
                target_month=add_months(latest.month, p["horizon"]),
                p10=math.exp(logp0 + p["lo"]),
                p50=math.exp(logp0 + p["p50"]),
                p90=math.exp(logp0 + p["hi"]),
                spike_prob=p["spike_prob"],
                shap=p["shap"],
                grouped=p["grouped"],
                narrative=p["narrative"],
            )
            for p in per_h
        ]

    baseline, scenario = forecasts(scored[0]), forecasts(scored[1])
    changes = [
        FeatureChange(feature=k, before=base.get(k), after=shocked[k])
        for k in shocked
        if k not in ("iso3", "commodity") and shocked[k] != base.get(k)
    ]
    return WhatIfResponse(
        iso3=country.iso3,
        commodity=req.commodity,
        origin_month=latest.month,
        last_price=math.exp(logp0),
        model_version=mv.version,
        is_demo=mv.is_demo,
        adjustments=req.adjustments,
        feature_changes=changes,
        baseline=baseline,
        scenario=scenario,
        delta=[
            HorizonDelta(
                horizon=b.horizon,
                p50_pct=100 * (s.p50 / b.p50 - 1),
                spike_prob=s.spike_prob - b.spike_prob,
            )
            for b, s in zip(baseline, scenario, strict=True)
        ],
    )
