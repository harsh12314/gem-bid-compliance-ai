from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.errors import AppError
from app.main import create_app


def _make_client() -> TestClient:
    return TestClient(create_app())


def test_health_ok() -> None:
    with (
        patch("app.api.health.check_db", return_value=True),
        patch("app.api.health.check_redis", return_value=True),
    ):
        resp = _make_client().get("/api/v1/health")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "redis": "ok"}


def test_health_db_down_returns_503() -> None:
    with (
        patch("app.api.health.check_db", return_value=False),
        patch("app.api.health.check_redis", return_value=True),
    ):
        resp = _make_client().get("/api/v1/health")

    assert resp.status_code == 503
    assert resp.json() == {"status": "degraded", "db": "error", "redis": "ok"}


def test_health_redis_down_returns_503() -> None:
    with (
        patch("app.api.health.check_db", return_value=True),
        patch("app.api.health.check_redis", return_value=False),
    ):
        resp = _make_client().get("/api/v1/health")

    assert resp.status_code == 503
    assert resp.json() == {"status": "degraded", "db": "ok", "redis": "error"}


def test_not_found_uses_standard_error_shape() -> None:
    resp = _make_client().get("/api/v1/does-not-exist")

    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "not_found"
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["details"] == {}


def test_app_error_uses_standard_error_shape() -> None:
    app = create_app()

    @app.get("/api/v1/_test_error")
    def _boom() -> None:
        raise AppError("conflict", "Duplicate item", status_code=409, details={"field": "sha256"})

    resp = TestClient(app).get("/api/v1/_test_error")

    assert resp.status_code == 409
    assert resp.json() == {
        "error": {
            "code": "conflict",
            "message": "Duplicate item",
            "details": {"field": "sha256"},
        }
    }
