"""Pipeline jobs: triggering (admin only, audited), progress, the Beat schedule and the
step sequences (heavy ML steps replaced by recorders)."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest


def test_beat_schedule() -> None:
    import app.workers.tasks  # noqa: F401  (the worker loads it via `include`)
    from app.workers.celery_app import BEAT_SCHEDULE, celery_app

    ingest = BEAT_SCHEDULE["monthly-ingest"]
    retrain = BEAT_SCHEDULE["quarterly-retrain"]
    assert ingest["task"] == "foodguard.ingest" and retrain["task"] == "foodguard.retrain"
    assert ingest["schedule"].day_of_month == {5}
    assert retrain["schedule"].month_of_year == {1, 4, 7, 10}
    assert celery_app.conf.beat_schedule is BEAT_SCHEDULE
    assert {"foodguard.ingest", "foodguard.retrain", "foodguard.evaluate"} <= set(celery_app.tasks)


def _record_pipeline(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from foodguard_ml import pipeline

    calls: list[str] = []
    for name in ("cmd_ingest", "cmd_build", "cmd_train", "cmd_evaluate", "cmd_publish"):
        monkeypatch.setattr(pipeline, name, lambda *a, _n=name, **k: calls.append(f"{_n}:{a}:{k}"))
    return calls


def test_job_steps_run_in_order_with_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workers import tasks

    calls = _record_pipeline(monkeypatch)
    monkeypatch.setattr(tasks, "_after_publish", lambda: calls.append("after_publish"))
    progress: list[dict[str, Any]] = []
    out = tasks.run_steps(tasks.ingest_steps(True), progress.append)
    assert out["steps"] == ["ingest", "build", "publish", "alerts"]
    assert [c.split(":")[0] for c in calls] == [
        "cmd_ingest", "cmd_build", "cmd_publish", "after_publish"
    ]  # fmt: skip
    assert "load_db': True" in calls[1] and "activate': False" in calls[2]
    assert [p["step"] for p in progress] == [1, 2, 3, 4] and progress[-1]["steps"] == 4

    calls.clear()
    from app.core import cache

    monkeypatch.setattr(cache, "invalidate_sync", lambda: calls.append("invalidate"))
    out = tasks.run_steps(tasks.retrain_steps(True, 0), lambda _: None)
    assert out["steps"] == ["evaluate", "train", "publish", "refresh"]
    assert [c.split(":")[0] for c in calls] == [
        "cmd_evaluate", "cmd_train", "cmd_publish", "invalidate"
    ]  # fmt: skip


def test_failed_step_stops_the_job(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workers import tasks

    ran: list[str] = []

    def boom() -> None:
        raise RuntimeError("source down")

    steps = [("a", lambda: ran.append("a")), ("b", boom), ("c", lambda: ran.append("c"))]
    with pytest.raises(RuntimeError):
        tasks.run_steps(steps, lambda _: None)
    assert ran == ["a"]


def test_tasks_use_the_configured_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workers import tasks

    seen: dict[str, Any] = {}
    monkeypatch.setattr(tasks, "run_steps", lambda steps, report: {"steps": [s for s, _ in steps]})
    monkeypatch.setattr(tasks, "ingest_steps", lambda demo: seen.setdefault("i", demo) and [])
    monkeypatch.setattr(
        tasks, "retrain_steps", lambda demo, trials: seen.setdefault("r", (demo, trials)) and []
    )
    assert tasks.ingest.run()["demo"] is True  # DEMO_MODE defaults to true
    assert tasks.retrain.run(demo=False, trials=3)["demo"] is False
    assert seen == {"i": True, "r": (False, 3)}


async def test_after_publish_clears_cache_and_checks_rules(
    analyst: httpx.AsyncClient,
) -> None:
    from app.core import cache
    from app.workers import tasks

    rule = await analyst.post(
        "/api/v1/alert-rules", json={"threshold": 0.0, "horizon": 1, "is_active": False}
    )
    assert rule.json()["new_alerts"] == 0
    await analyst.get("/api/v1/commodities")
    assert cache._memory
    await analyst.patch(f"/api/v1/alert-rules/{rule.json()['id']}", json={"is_active": True})
    unread_before = (await analyst.get("/api/v1/alerts")).json()["total"]
    await asyncio.to_thread(tasks._after_publish)  # runs its own event loop, like the worker
    assert not cache._memory
    after = (await analyst.get("/api/v1/alerts")).json()["total"]
    assert after == unread_before  # already raised when the rule was activated
    await analyst.delete(f"/api/v1/alert-rules/{rule.json()['id']}")


async def test_trigger_jobs_admin_only_and_audited(
    admin: httpx.AsyncClient, analyst: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import jobs

    queued: list[tuple[str, dict[str, Any]]] = []

    def fake_delay(kind: str) -> Any:
        def delay(**kwargs: Any) -> Any:
            queued.append((kind, kwargs))
            return SimpleNamespace(id=f"{kind}-job-0001")

        return SimpleNamespace(delay=delay)

    monkeypatch.setattr(jobs, "KINDS", {k: fake_delay(k) for k in ("ingest", "retrain")})
    states = {
        "ingest-job-0001": {"state": "PROGRESS", "progress": {"step": 2, "steps": 4}},
        "retrain-job-0001": {"state": "SUCCESS", "result": {"steps": ["evaluate"]}},
    }
    monkeypatch.setattr(
        jobs, "_status", lambda job_id: {"id": job_id, **states.get(job_id, {"state": "PENDING"})}
    )

    assert (await analyst.post("/api/v1/jobs/ingest")).status_code == 403
    r = await admin.post("/api/v1/jobs/ingest")
    assert r.status_code == 202 and r.json()["id"] == "ingest-job-0001"
    r = await admin.post("/api/v1/jobs/retrain", json={"trials": 0})
    assert r.status_code == 202
    assert queued == [("ingest", {}), ("retrain", {"trials": 0})]
    assert (await admin.post("/api/v1/jobs/retrain", json={"trials": -1})).status_code == 422

    one = (await admin.get("/api/v1/jobs/ingest-job-0001")).json()
    assert one["state"] == "PROGRESS" and one["progress"]["step"] == 2
    recent = (await admin.get("/api/v1/jobs")).json()
    assert [j["kind"] for j in recent[:2]] == ["retrain", "ingest"]
    assert recent[0]["state"] == "SUCCESS" and recent[0]["requested_at"]
    assert (await admin.get("/api/v1/jobs/bad id!")).status_code in (404, 422)
    log = (await admin.get("/api/v1/audit-log", params={"action": "job."})).json()
    assert log["total"] >= 2


def test_job_status_reads_celery_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import jobs

    class Fake:
        def __init__(self, state: str, info: Any) -> None:
            self.state, self.info, self.name = state, info, "foodguard.ingest"

    for state, info, key in [
        ("PROGRESS", {"step": 1}, "progress"),
        ("SUCCESS", {"steps": []}, "result"),
        ("FAILURE", RuntimeError("x"), "error"),
    ]:
        fake = Fake(state, info)
        monkeypatch.setattr(jobs, "AsyncResult", lambda *a, _f=fake, **k: _f)
        out = jobs._status("abc")
        assert out["state"] == state and key in out and out["kind"] == "ingest"


def test_evaluate_steps_skip_the_report(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import cache
    from app.workers import tasks

    calls = _record_pipeline(monkeypatch)
    monkeypatch.setattr(cache, "invalidate_sync", lambda: calls.append("invalidate"))
    out = tasks.run_steps(tasks.evaluate_steps(True, None), lambda _: None)
    assert out["steps"] == ["evaluate", "refresh"]
    assert calls[0].startswith("cmd_evaluate") and "'write_docs': False" in calls[0]
    assert calls[1] == "invalidate"


def test_first_evaluation_is_queued_once(
    monkeypatch: pytest.MonkeyPatch, api_database: dict[str, Any]
) -> None:
    import redis
    from sqlalchemy import create_engine, text

    from app.workers import tasks
    from tests.conftest import _sync

    keys: set[str] = set()
    queued: list[int] = []

    class FakeRedis:
        def set(self, key: str, value: str, nx: bool, ex: int) -> bool:
            if key in keys:
                return False
            keys.add(key)
            return True

    monkeypatch.setattr(redis.Redis, "from_url", staticmethod(lambda url: FakeRedis()))
    monkeypatch.setattr(tasks.evaluate, "delay", lambda: queued.append(1))
    engine = create_engine(_sync(api_database["url"]))
    with engine.begin() as conn:
        saved = conn.execute(text("select metrics from model_versions where is_active")).scalar()
        conn.execute(text("update model_versions set metrics = '{}' where is_active"))
    try:
        assert tasks.queue_first_evaluation() is True
        assert tasks.queue_first_evaluation() is False  # lock held
        assert queued == [1]
        with engine.begin() as conn:
            conn.execute(
                text("update model_versions set metrics = '{\"pooled\": {}}' where is_active")
            )
        keys.clear()
        assert tasks.queue_first_evaluation() is False  # metrics present
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("update model_versions set metrics = cast(:m as jsonb) where is_active"),
                {"m": json.dumps(saved)},
            )
        engine.dispose()
