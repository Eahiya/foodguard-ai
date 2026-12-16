"""Smoke tests for the public health and version endpoints."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_reports_ok_even_without_dependencies() -> None:
    client = TestClient(create_app())
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] in {"ok", "unavailable"}
    assert body["redis"] in {"ok", "unavailable"}


def test_root_health_alias() -> None:
    client = TestClient(create_app())
    assert client.get("/health").status_code == 200


def test_version() -> None:
    client = TestClient(create_app())
    body = client.get("/api/v1/version").json()
    assert body["name"] == "FoodGuard AI"
    assert body["version"]


def test_request_id_is_echoed() -> None:
    client = TestClient(create_app())
    resp = client.get("/api/v1/version", headers={"X-Request-ID": "abc123"})
    assert resp.headers["X-Request-ID"] == "abc123"


def test_unknown_route_uses_standard_error_format() -> None:
    client = TestClient(create_app())
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_frontend_openapi_schema_is_current() -> None:
    """The frontend's typed client is generated from this file: regenerate it with
    `make openapi` after changing the API."""
    from pathlib import Path

    from app.openapi_dump import render

    path = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "api" / "openapi.json"
    if not path.exists():  # backend-only checkout (e.g. the API image)
        return
    assert path.read_text() == render(), "run `make openapi` to refresh the frontend schema"
