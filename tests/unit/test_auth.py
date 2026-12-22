import uuid
from datetime import UTC, datetime
from unittest.mock import MagicMock

import jwt
from fastapi import Depends
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.deps import require_roles
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.main import create_app
from app.models.entities import User


def _make_user(email: str = "officer@example.com", role: str = "officer") -> User:
    return User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password("secret123"),
        role=role,
        created_at=datetime.now(UTC),
    )


def _mock_db(user: User | None) -> MagicMock:
    db = MagicMock()
    db.scalar.return_value = user
    db.get.return_value = user
    return db


def test_password_hash_and_verify() -> None:
    hashed = hash_password("my-password")
    assert hashed != "my-password"
    assert verify_password("my-password", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_round_trip_and_expiry() -> None:
    uid = uuid.uuid4()
    token = create_access_token(user_id=uid, role="reviewer", expires_minutes=5)
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["role"] == "reviewer"

    expired = create_access_token(user_id=uid, role="reviewer", expires_minutes=-1)
    try:
        decode_access_token(expired)
        raise AssertionError("Expected ExpiredSignatureError")
    except jwt.ExpiredSignatureError:
        pass


def test_login_success() -> None:
    user = _make_user(email="officer@example.com", role="officer")
    app = create_app()
    app.dependency_overrides[get_db] = lambda: _mock_db(user)

    resp = TestClient(app).post(
        "/api/v1/auth/login",
        json={"email": "officer@example.com", "password": "secret123"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "officer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20


def test_login_wrong_password_returns_401() -> None:
    user = _make_user(email="officer@example.com", role="officer")
    app = create_app()
    app.dependency_overrides[get_db] = lambda: _mock_db(user)

    resp = TestClient(app).post(
        "/api/v1/auth/login",
        json={"email": "officer@example.com", "password": "wrong"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_auth_me_requires_valid_token() -> None:
    user = _make_user(email="reviewer@example.com", role="reviewer")
    app = create_app()
    app.dependency_overrides[get_db] = lambda: _mock_db(user)
    client = TestClient(app)

    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not-a-real-jwt"},
        ).status_code
        == 401
    )

    token = create_access_token(user_id=user.id, role=user.role)
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == "reviewer@example.com"
    assert resp.json()["role"] == "reviewer"


def test_require_roles_enforces_rbac_and_admin_as_officer() -> None:
    app = create_app()

    @app.get("/api/v1/_test_officer")
    def _officer_only(user: User = Depends(require_roles("officer"))) -> dict[str, str]:  # noqa: B008
        return {"role": user.role}

    officer = _make_user(role="officer")
    reviewer = _make_user(role="reviewer")
    admin = _make_user(role="admin")

    for u, expected in [(officer, 200), (admin, 200), (reviewer, 403)]:
        app.dependency_overrides[get_db] = lambda current=u: _mock_db(current)
        token = create_access_token(user_id=u.id, role=u.role)
        resp = TestClient(app).get(
            "/api/v1/_test_officer",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == expected
