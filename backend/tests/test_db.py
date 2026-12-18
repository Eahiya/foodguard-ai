"""Migrations, seed and the ML → Postgres load, against a real (throwaway) database."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine, inspect, text

from app.core.security import hash_password, needs_rehash, verify_password
from app.db import seed
from app.db.base import Base
from tests.conftest import alembic_config

EXPECTED_TABLES = {
    "users", "countries", "commodities", "markets", "price_observations", "panel_monthly",
    "drivers_monthly", "features_monthly", "model_versions", "forecasts", "explanations",
    "alert_rules", "alerts", "ingestion_runs", "audit_log", "iks_notes",
}  # fmt: skip


def test_password_hashing() -> None:
    h = hash_password("s3cret!")
    assert h.startswith("$argon2id$")
    assert verify_password("s3cret!", h)
    assert not verify_password("wrong", h)
    assert not verify_password("s3cret!", "not-a-hash")
    assert not needs_rehash(h)


def test_models_define_every_spec_table() -> None:
    import app.db.models  # noqa: F401

    assert set(Base.metadata.tables) >= EXPECTED_TABLES


def test_migration_creates_all_tables_and_round_trips(
    database_url: str, sync_engine: Engine
) -> None:
    assert set(inspect(sync_engine).get_table_names()) >= EXPECTED_TABLES
    cfg = alembic_config(database_url)
    command.downgrade(cfg, "base")
    assert set(inspect(sync_engine).get_table_names()) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert set(inspect(sync_engine).get_table_names()) >= EXPECTED_TABLES


def test_migration_matches_models(database_url: str) -> None:
    """Autogenerate finds nothing to add: models and migrations are in sync."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    import app.db.models  # noqa: F401

    engine = create_engine(database_url.replace("+asyncpg", "+psycopg"))
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == []


def _seed(monkeypatch: pytest.MonkeyPatch, **env: str) -> None:
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    from app.core.config import get_settings

    get_settings.cache_clear()
    asyncio.run(seed.run())


def test_seed_is_idempotent_and_hashes_passwords(
    db_env: str, sync_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    pw = {"ADMIN_PASSWORD": "admin-pw", "ANALYST_PASSWORD": "an-pw", "VIEWER_PASSWORD": ""}
    _seed(monkeypatch, **pw)
    _seed(monkeypatch, **pw)
    with sync_engine.connect() as conn:
        assert conn.scalar(text("select count(*) from countries")) == 69
        assert conn.scalar(text("select count(*) from commodities")) == 4
        users: dict[str, str] = dict(
            conn.execute(text("select email, password_hash from users")).all()
        )
        roles: dict[str, str] = dict(conn.execute(text("select email, role from users")).all())
        iks = conn.execute(
            text("select season, sow_start, harvest_end, credit from iks_notes")
        ).all()
    assert set(users) == {"admin@foodguard.local", "analyst@foodguard.local"}  # viewer skipped
    assert roles["admin@foodguard.local"] == "admin"
    assert verify_password("admin-pw", users["admin@foodguard.local"])
    assert {r.season for r in iks} == {"Kharif", "Rabi"}
    assert all(r.credit.startswith("General agricultural calendar") for r in iks)


def test_seed_resets_passwords_only_when_asked(
    db_env: str, sync_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def admin_hash() -> str:
        with sync_engine.connect() as conn:
            return str(
                conn.scalar(
                    text("select password_hash from users where email = 'admin@foodguard.local'")
                )
            )

    _seed(monkeypatch, ADMIN_PASSWORD="first-pw", SEED_RESET_PASSWORDS="true")
    assert verify_password("first-pw", admin_hash())
    _seed(monkeypatch, ADMIN_PASSWORD="second-pw", SEED_RESET_PASSWORDS="false")
    assert verify_password("first-pw", admin_hash())  # kept by default
    _seed(monkeypatch, ADMIN_PASSWORD="second-pw", SEED_RESET_PASSWORDS="true")
    assert verify_password("second-pw", admin_hash())


def test_seed_refuses_placeholder_passwords_in_production(
    db_env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(RuntimeError, match="placeholder"):
        _seed(
            monkeypatch,
            ENVIRONMENT="production",
            ADMIN_EMAIL="ops@example.org",
            ADMIN_PASSWORD="change-me-admin",
        )


def test_role_check_constraint(sync_engine: Engine) -> None:
    with pytest.raises(Exception, match="role_valid"), sync_engine.begin() as conn:
        conn.execute(
            text(
                "insert into users (email, password_hash, full_name, role, is_active) "
                "values ('x@y.z', 'h', '', 'superuser', true)"
            )  # fmt: skip
        )


def test_demo_build_loads_into_postgres(
    db_env: str, sync_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ML package writes through reflected tables: panel, drivers, features, run log."""
    from foodguard_ml.db import get_engine
    from foodguard_ml.harmonise.build import build_demo
    from foodguard_ml.ingest.base import ingestion_run
    from foodguard_ml.loader import load_build

    _seed(monkeypatch, ADMIN_PASSWORD="x")
    engine = get_engine()
    assert engine is not None
    with ingestion_run("demo") as run:
        result = build_demo(end_month="2016-12")
        counts = load_build(engine, result)
        run.rows = counts["panel_monthly"]
    load_build(engine, result)  # loading twice replaces, never duplicates

    with sync_engine.connect() as conn:
        n_panel = conn.scalar(text("select count(*) from panel_monthly"))
        demo_flags = conn.scalar(text("select bool_and(is_demo) from panel_monthly"))
        qualifying = conn.scalar(
            text("select count(distinct (iso3, commodity)) from panel_monthly where qualifies")
        )
        run_row = conn.execute(text("select source, status, rows from ingestion_runs")).one()
        driver_keys = conn.scalar(text("select driver_values from drivers_monthly limit 1"))
        n_features = conn.scalar(text("select count(*) from features_monthly"))
        feature_keys = conn.scalar(text("select features from features_monthly limit 1"))
        feature_sets = conn.scalars(text("select distinct feature_set from features_monthly")).all()
        n_market_prices = conn.scalar(text("select count(*) from price_observations"))
        n_markets = conn.scalar(text("select count(*) from markets"))
    assert n_market_prices == counts["price_observations"] == len(result.markets) > 0
    assert n_markets == 6 * 5  # five demo markets per country
    assert n_panel == counts["panel_monthly"] == len(result.panel)
    assert demo_flags is True
    assert qualifying == 24  # 84 months >= 60 for every demo series
    assert tuple(run_row) == ("demo", "success", n_panel)
    assert {"brent", "fx_implied", "precip_mm", "conflict_events"} <= set(driver_keys)
    assert n_features == counts["features_monthly"] == len(result.features) == n_panel
    assert {"logp_l0", "alps_now", "brent_log_l1", "rain_anom_l1"} <= set(feature_keys)
    assert feature_sets == ["v1"]


def test_demo_model_publishes_forecasts_and_explanations(
    db_env: str, sync_engine: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Phase 3: a trained bundle writes model_versions, forecasts and explanations."""
    import dataclasses

    from foodguard_ml import config
    from foodguard_ml.db import get_engine
    from foodguard_ml.harmonise.build import build_demo
    from foodguard_ml.loader import load_build
    from foodguard_ml.models import registry
    from foodguard_ml.models.bundle import train_bundle
    from foodguard_ml.publish import publish

    _seed(monkeypatch, ADMIN_PASSWORD="x")
    monkeypatch.setattr(config, "ARTEFACTS_DIR", tmp_path)
    engine = get_engine()
    assert engine is not None
    result = build_demo(end_month="2018-12")
    load_build(engine, result)
    cfg = dataclasses.replace(config.BACKTEST, tune_trials=0)
    bundle = train_bundle(result, cfg, params={"n_estimators": 80})
    path = registry.save(bundle)
    first = publish(engine, bundle, result, path)
    again = publish(engine, bundle, result, path)  # idempotent for the same version

    with sync_engine.connect() as conn:
        versions = conn.execute(
            text("select version, is_active, is_demo from model_versions")
        ).all()
        n_forecasts = conn.scalar(text("select count(*) from forecasts"))
        n_expl = conn.scalar(text("select count(*) from explanations"))
        bad = conn.scalar(
            text("select count(*) from forecasts where not (p10 <= p50 and p50 <= p90)")
        )
        horizons = conn.scalars(text("select distinct horizon from forecasts order by 1")).all()
        expl = conn.execute(text("select shap, grouped, narrative from explanations limit 1")).one()
    assert first["active"] and again["active"]
    assert versions == [(bundle.metadata["version"], True, True)]
    assert n_forecasts == n_expl == 24 * 2 == first["forecasts"]
    assert bad == 0 and horizons == [1, 3]
    assert len(expl.shap["price"]["top"]) == 10 and "spike" in expl.grouped
    assert "risk of a price spike" in expl.narrative


def test_bootstrap_imports_the_download_log_once(
    db_env: str, sync_engine: Engine, tmp_path: Path
) -> None:
    from app.db.bootstrap import import_run_log

    log = tmp_path / "ingestion_runs.jsonl"
    runs = [
        {
            "source": "wfp_hdx",
            "started_at": "2026-12-01T00:00:00+00:00",
            "finished_at": "2026-12-01T00:05:00+00:00",
            "status": "success",
            "rows": 1200,
            "error": None,
            "details": {"countries": 20},
        },
        {
            "source": "acled",
            "started_at": "2026-12-01T00:06:00+00:00",
            "finished_at": "2026-12-01T00:06:30+00:00",
            "status": "unavailable",
            "rows": 0,
            "error": "no key",
            "details": {},
        },
    ]
    log.write_text("\n".join(json.dumps(r) for r in runs) + "\n")
    with sync_engine.begin() as conn:
        conn.execute(text("DELETE FROM ingestion_runs"))
    assert import_run_log(sync_engine, log) == 2
    assert import_run_log(sync_engine, log) == 0  # a restart does not duplicate them
    with sync_engine.connect() as conn:
        rows = conn.execute(
            text("SELECT source, status, rows, details FROM ingestion_runs ORDER BY started_at")
        ).all()
    assert [(r.source, r.status, r.rows) for r in rows] == [
        ("wfp_hdx", "success", 1200),
        ("acled", "unavailable", 0),
    ]
    assert rows[0].details == {"countries": 20}
