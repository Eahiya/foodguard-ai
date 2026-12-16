"""What-if, alert rules and the alerts engine, PDF and CSV, model promotion."""

from __future__ import annotations

import csv
import io
import math
import smtplib
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine, text

from tests.conftest import _sync

# --- What-if -----------------------------------------------------------------------------


async def test_whatif_without_adjustment_reproduces_published_forecast(
    analyst: httpx.AsyncClient,
) -> None:
    published = (await analyst.get("/api/v1/forecasts/BGD/rice")).json()["forecasts"]
    r = await analyst.post("/api/v1/whatif", json={"iso3": "bgd", "commodity": "rice"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["feature_changes"] == []
    for pub, base, scen in zip(published, body["baseline"], body["scenario"], strict=True):
        assert base["horizon"] == pub["horizon"]
        assert base["p50"] == pytest.approx(pub["p50"], rel=1e-9)
        assert base["spike_prob"] == pytest.approx(pub["spike_prob"], rel=1e-9)
        assert scen["p50"] == pytest.approx(base["p50"])
    assert all(d["spike_prob"] == pytest.approx(0) for d in body["delta"])


async def test_whatif_shocks_change_drivers_and_explanations(analyst: httpx.AsyncClient) -> None:
    payload = {
        "iso3": "BGD",
        "commodity": "rice",
        "adjustments": {
            "fuel_pct": 50,
            "fx_pct": 20,
            "rainfall_sigma": -2,
            "intl_price_pct": 30,
        },
    }
    r = await analyst.post("/api/v1/whatif", json=payload)
    assert r.status_code == 200
    body = r.json()
    changed = {c["feature"] for c in body["feature_changes"]}
    assert {"brent_log_l1", "brent_chg_3m", "fx_chg_1m", "rain_anom_l1", "intl_logp_l1"} <= changed
    shift = next(c for c in body["feature_changes"] if c["feature"] == "brent_log_l1")
    assert shift["after"] - shift["before"] == pytest.approx(0.405465, abs=1e-5)  # log(1.5)
    scen = body["scenario"][0]
    assert scen["shap"]["spike"]["top"] and scen["narrative"]
    assert scen["p10"] <= scen["p50"] <= scen["p90"]
    assert any(abs(d["p50_pct"]) > 0 or abs(d["spike_prob"]) > 0 for d in body["delta"])
    assert body["is_demo"] is True


async def test_whatif_conflict_scales_event_counts(analyst: httpx.AsyncClient) -> None:
    payload = {"iso3": "BGD", "commodity": "rice", "adjustments": {"conflict_pct": 100}}
    r = await analyst.post("/api/v1/whatif", json=payload)
    assert r.status_code == 200, r.text
    changes = {c["feature"]: c for c in r.json()["feature_changes"]}
    assert set(changes) <= {
        "conflict_events_l1", "conflict_fatalities_l1",
        "conflict_events_3m", "conflict_fatalities_3m",
    }  # fmt: skip
    for c in changes.values():  # count doubles: log1p(2 * expm1(v))
        assert c["after"] == pytest.approx(math.log1p(2 * math.expm1(c["before"])))


def test_conflict_adjustment_maths() -> None:
    from app.schemas.whatif import Adjustments
    from app.services.whatif import apply_adjustments

    row = {"conflict_events_l1": math.log1p(10), "conflict_fatalities_3m": 0.0}
    out = apply_adjustments(row, Adjustments(conflict_pct=-50), 1.0)
    assert out["conflict_events_l1"] == pytest.approx(math.log1p(5))
    assert out["conflict_fatalities_3m"] == 0.0


def test_bundle_dir_falls_back_to_local_artefacts(
    api_database: dict[str, Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.errors import AppError
    from app.services.whatif import bundle_dir
    from foodguard_ml import config as ml_config

    monkeypatch.setattr(ml_config, "ARTEFACTS_DIR", api_database["artefacts"])
    version = api_database["version"]
    local = bundle_dir(version, str(ml_config.ARTEFACTS_DIR / "foodguard-global" / version))
    moved = bundle_dir(version, f"/srv/elsewhere/foodguard-global/{version}")
    assert moved == local
    with pytest.raises(AppError) as err:
        bundle_dir("no-such-version", str(tmp_path / "foodguard-global" / "no-such-version"))
    assert err.value.status_code == 503


@pytest.mark.parametrize(
    "payload",
    [
        {"iso3": "BGD", "commodity": "rice", "adjustments": {"fuel_pct": 1000}},
        {"iso3": "BGD", "commodity": "rice", "adjustments": {"rainfall_sigma": -9}},
        {"iso3": "BGDX", "commodity": "rice"},
        {"commodity": "rice"},
    ],
)
async def test_whatif_validation(analyst: httpx.AsyncClient, payload: dict[str, Any]) -> None:
    r = await analyst.post("/api/v1/whatif", json=payload)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


async def test_whatif_unknown_series_and_role(
    analyst: httpx.AsyncClient, viewer: httpx.AsyncClient
) -> None:
    r = await analyst.post("/api/v1/whatif", json={"iso3": "USA", "commodity": "rice"})
    assert r.status_code == 404
    r = await viewer.post("/api/v1/whatif", json={"iso3": "BGD", "commodity": "rice"})
    assert r.status_code == 403


async def test_whatif_is_rate_limited(
    analyst: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_whatif", "2/minute")
    payload = {"iso3": "USA", "commodity": "rice"}  # cheap: fails fast with 404
    codes = [(await analyst.post("/api/v1/whatif", json=payload)).status_code for _ in range(3)]
    assert codes == [404, 404, 429]


# --- Alerts ------------------------------------------------------------------------------


async def test_alert_rules_crud_and_engine(
    analyst: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    rule = {"name": "Any rice", "commodity": "rice", "threshold": 0.0, "horizon": 3}
    r = await analyst.post("/api/v1/alert-rules", json=rule)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["new_alerts"] == 6  # every country's rice forecast matches threshold 0
    rid = created["id"]

    alerts = (await analyst.get("/api/v1/alerts", params={"unread_only": True})).json()
    mine = [a for a in alerts["items"] if a["rule_id"] == rid]
    assert len(mine) == 6 and alerts["unread"] >= 6
    assert "chance of a price spike within 3 months" in mine[0]["message"]
    assert mine[0]["details"]["commodity"] == "rice"

    # Re-evaluating, or re-publishing the same forecasts, never repeats an alert.
    from app.services import alerts as engine
    from foodguard_ml.db import get_engine
    from foodguard_ml.publish import publish

    ml_engine = get_engine()
    assert ml_engine is not None
    publish(
        ml_engine,
        api_database["bundle"],
        api_database["build"],
        api_database["bundle_path"],
        activate=True,
    )
    ml_engine.dispose()
    from app.db.session import get_sessionmaker

    async with get_sessionmaker()() as session:
        assert await engine.evaluate(session) == 0
    after = (await analyst.get("/api/v1/alerts")).json()
    assert sum(a["rule_id"] == rid for a in after["items"]) == 6

    r = await analyst.post(f"/api/v1/alerts/{mine[0]['id']}/read")
    assert r.status_code == 200
    r = await analyst.post("/api/v1/alerts/read-all")
    assert r.status_code == 200
    assert (await analyst.get("/api/v1/alerts")).json()["unread"] == 0

    r = await analyst.patch(f"/api/v1/alert-rules/{rid}", json={"threshold": 0.99, "iso3": "bgd"})
    assert r.status_code == 200 and r.json()["iso3"] == "BGD" and r.json()["threshold"] == 0.99
    assert [x["id"] for x in (await analyst.get("/api/v1/alert-rules")).json()].count(rid) == 1
    assert (await analyst.delete(f"/api/v1/alert-rules/{rid}")).status_code == 204
    assert (await analyst.delete(f"/api/v1/alert-rules/{rid}")).status_code == 404


@pytest.mark.parametrize(
    "rule",
    [
        {"threshold": 1.5},
        {"threshold": 0.5, "horizon": 2},
        {"threshold": 0.5, "iso3": "ZZZ"},
        {"threshold": 0.5, "commodity": "gold"},
    ],
)
async def test_alert_rule_validation(analyst: httpx.AsyncClient, rule: dict[str, Any]) -> None:
    r = await analyst.post("/api/v1/alert-rules", json=rule)
    assert r.status_code in (404, 422)


async def test_alerts_are_private(analyst: httpx.AsyncClient, admin: httpx.AsyncClient) -> None:
    r = await analyst.post("/api/v1/alert-rules", json={"threshold": 0.0, "horizon": 1})
    rid = r.json()["id"]
    assert (await admin.patch(f"/api/v1/alert-rules/{rid}", json={"name": "x"})).status_code == 404
    first = (await analyst.get("/api/v1/alerts")).json()["items"][0]["id"]
    assert (await admin.post(f"/api/v1/alerts/{first}/read")).status_code == 404
    await analyst.delete(f"/api/v1/alert-rules/{rid}")


def test_alert_email_is_best_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings
    from app.services import alerts

    sent: list[Any] = []

    class FakeSMTP:
        def __init__(self, *a: Any, **k: Any) -> None: ...
        def __enter__(self) -> FakeSMTP:
            return self

        def __exit__(self, *a: Any) -> None: ...
        def starttls(self) -> None: ...
        def login(self, *a: Any) -> None: ...
        def send_message(self, msg: Any) -> None:
            sent.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(get_settings(), "smtp_user", "u")
    assert alerts.send_emails([("a@example.org", "body")]) == 1
    assert sent[0]["To"] == "a@example.org"

    def broken(*a: Any, **k: Any) -> None:
        raise OSError("no server")

    monkeypatch.setattr(smtplib, "SMTP", broken)
    assert alerts.send_emails([("a@example.org", "body")]) == 0


# --- Reports and export ------------------------------------------------------------------


async def test_country_brief_pdf_renders(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/reports/BGD.pdf", params={"commodity": "rice"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 3000
    assert "BGD-rice" in r.headers["content-disposition"]
    assert (await viewer.get("/api/v1/reports/BGD.pdf")).status_code == 422
    missing = await viewer.get("/api/v1/reports/USA.pdf", params={"commodity": "rice"})
    assert missing.status_code == 404


async def test_country_brief_pdf_text(api_database: dict[str, Any]) -> None:
    pypdf = pytest.importorskip("pypdf")
    from app.db.session import get_sessionmaker
    from app.services.reports import country_brief

    async with get_sessionmaker()() as session:
        pdf = await country_brief(session, "BGD", "rice")
    text_ = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
    assert "DEMO MODE" in text_ and "Sources and licences" in text_
    assert api_database["version"] in text_
    assert "Coverage:" in text_ and "months observed since" in text_


async def test_forecast_csv_export(analyst: httpx.AsyncClient) -> None:
    r = await analyst.get("/api/v1/export/forecasts.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 48 and rows[0]["is_demo"] == "True"
    r = await analyst.get(
        "/api/v1/export/forecasts.csv", params={"iso3": "bgd", "horizon": 3, "min_spike": 0}
    )
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 4 and {x["iso3"] for x in rows} == {"BGD"}
    r = await analyst.get("/api/v1/export/forecasts.csv", params={"min_spike": 2})
    assert r.status_code == 422
    r = await analyst.get("/api/v1/export/forecasts.csv", params={"horizon": 2})
    assert r.status_code == 422


# --- Promotion ---------------------------------------------------------------------------


async def test_promote_switches_active_model_and_is_audited(
    admin: httpx.AsyncClient, analyst: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    engine = create_engine(_sync(str(api_database["url"])))
    with engine.begin() as conn:
        conn.execute(
            text(
                "insert into model_versions (name, version, is_active, is_demo, artefact_path, "
                "data_hash, config, metrics, feature_list, global_importance) "
                "select name, 'candidate-v2', false, is_demo, artefact_path, data_hash, config, "
                "'{}'::jsonb, feature_list, global_importance from model_versions where is_active"
            )
        )
    original = api_database["version"]
    try:
        before = (await analyst.get("/api/v1/overview")).json()
        assert before["model_version"] == original and before["items"]
        assert (await analyst.post("/api/v1/models/candidate-v2/promote")).status_code == 403
        r = await admin.post("/api/v1/models/candidate-v2/promote")
        assert r.status_code == 200 and r.json()["is_active"] is True
        after = (await analyst.get("/api/v1/overview")).json()  # cache was invalidated
        assert after["model_version"] == "candidate-v2" and after["items"] == []
        models = (await analyst.get("/api/v1/models")).json()
        assert [m["version"] for m in models if m["is_active"]] == ["candidate-v2"]
        log = (await admin.get("/api/v1/audit-log", params={"action": "model."})).json()
        assert log["items"][0]["details"]["previous"] == original
        assert (await admin.post("/api/v1/models/nope/promote")).status_code == 404
    finally:
        r = await admin.post(f"/api/v1/models/{original}/promote")
        assert r.status_code == 200
        with engine.begin() as conn:
            conn.execute(text("delete from model_versions where version = 'candidate-v2'"))
        engine.dispose()
