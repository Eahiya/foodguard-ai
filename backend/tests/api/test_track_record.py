"""Track record: publishing archives forecasts once; the endpoint scores matured ones."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select

from foodguard_ml.db import get_engine, reflect
from foodguard_ml.publish import archive_forecasts

OLD = "test-older-version"


def _row(
    origin: date, horizon: int, target: date, p10: float, p50: float, p90: float
) -> dict[str, Any]:
    return {
        "model_version": OLD,
        "is_demo": True,
        "iso3": "BGD",
        "commodity": "rice",
        "origin_month": origin,
        "horizon": horizon,
        "target_month": target,
        "p10": p10,
        "p50": p50,
        "p90": p90,
        "spike_prob": 0.7,
        "alps_band": "stress",
        "price_basis": "local",
        "data_as_of": origin,
    }


@pytest.fixture(scope="module")
def archived(api_database: dict[str, Any]) -> dict[str, Any]:
    """Two forecasts from an older version whose target months have observed prices."""
    engine = get_engine()
    assert engine is not None
    arch, panel, fc = (
        reflect(engine, n) for n in ("forecast_archive", "panel_monthly", "forecasts")
    )
    assert arch is not None and panel is not None and fc is not None
    try:
        with engine.begin() as conn:
            published = conn.execute(select(func.count()).select_from(fc)).scalar_one()
            first = conn.execute(select(func.count()).select_from(arch)).scalar_one()
            observed = dict(
                conn.execute(
                    select(panel.c.month, panel.c.price_local).where(
                        panel.c.iso3 == "BGD",
                        panel.c.commodity == "rice",
                        panel.c.month.between(date(2018, 6, 1), date(2018, 9, 30)),
                        panel.c.imputed.is_(False),
                    )
                ).all()
            )
            jul, sep = observed[date(2018, 7, 15)], observed[date(2018, 9, 15)]
            rows = [
                _row(date(2018, 6, 15), 1, date(2018, 7, 15), jul * 0.9, jul * 1.05, jul * 1.2),
                _row(date(2018, 6, 15), 3, date(2018, 9, 15), sep * 1.1, sep * 1.2, sep * 1.3),
            ]
            assert archive_forecasts(conn, arch, rows) == 2
            # Archiving again changes nothing, even with different numbers.
            changed = [r | {"p50": r["p50"] * 2, "p90": r["p90"] * 2} for r in rows]
            assert archive_forecasts(conn, arch, changed) == 0
            kept = conn.execute(
                select(arch.c.p50).where(arch.c.model_version == OLD).order_by(arch.c.horizon)
            ).scalars()
            assert list(kept) == [rows[0]["p50"], rows[1]["p50"]]
    finally:
        engine.dispose()
    return {"published": published, "first": first, "jul": jul, "sep": sep}


async def test_publish_archives_every_forecast(archived: dict[str, Any]) -> None:
    assert archived["published"] > 0
    assert archived["first"] == archived["published"]


async def test_track_record_scores_matured_forecasts(
    viewer: httpx.AsyncClient, archived: dict[str, Any]
) -> None:
    r = await viewer.get("/api/v1/track-record")
    assert r.status_code == 200
    body = r.json()
    assert body["is_demo"] is True and body["threshold"] == 0.5
    assert body["forecasts"] == archived["published"] + 2
    assert body["matured"] == 2 and body["unscored"] == 0
    # the published forecasts start from the last month (2018-12): still in the future
    assert body["pending"] == archived["published"]
    assert body["next_maturity"] == "2019-01-15"
    h1, h3 = body["horizons"]
    assert h1["matured"] == 1 and h1["coverage_80"] == 1.0
    assert h1["mape"] == pytest.approx(0.05)
    assert h3["coverage_80"] == 0.0 and h3["mape"] == pytest.approx(0.2)
    assert h1["backtest_coverage_80"] is None or 0 <= h1["backtest_coverage_80"] <= 1
    assert [i["target_month"] for i in body["items"]] == ["2018-09-15", "2018-07-15"]
    top = body["items"][0]
    assert top["country"] == "Bangladesh" and top["model_version"] == OLD
    assert top["realised"] == pytest.approx(archived["sep"]) and top["inside"] is False
    assert body["spike"]["scored"] >= 1


async def test_track_record_filters(viewer: httpx.AsyncClient, archived: dict[str, Any]) -> None:
    ken = (await viewer.get("/api/v1/track-record", params={"iso3": "ken"})).json()
    assert ken["matured"] == 0 and all(i["iso3"] == "KEN" for i in ken["items"])
    rice = (await viewer.get("/api/v1/track-record", params={"commodity": "rice"})).json()
    assert rice["matured"] == 2


@pytest.mark.parametrize(
    "url", ["/api/v1/track-record?iso3=KENYA", "/api/v1/track-record?commodity=Rice!"]
)
async def test_track_record_validates(viewer: httpx.AsyncClient, url: str) -> None:
    r = await viewer.get(url)
    assert r.status_code == 422 and "error" in r.json()


async def test_track_record_needs_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/track-record")).status_code == 401
