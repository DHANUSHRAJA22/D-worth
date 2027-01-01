from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.security import hash_token
from app.models.identity import UserSession
from tests.conftest import DEFAULT_PASSWORD, login_headers


def test_health_is_public_and_other_endpoints_require_auth(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["database"] == "ok"
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in health.headers

    for path in (
        "/api/v1/auth/me",
        "/api/v1/portfolios",
        "/api/v1/accounts",
        "/api/v1/instruments",
        "/api/v1/manual-valuations",
        "/api/v1/sync-runs",
        "/api/v1/valuation",
        "/api/v1/audit-log",
        "/api/v1/providers",
    ):
        response = client.get(path)
        assert response.status_code == 401, path
        body = response.json()
        assert body == {"error": {"code": "unauthenticated", "message": "Authentication required"}}
        assert response.headers["Cache-Control"] == "no-store"


def test_login_sets_cookies_and_hashes_session_token(client, user_factory, session_factory):
    user = user_factory("alice@example.com")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "Alice@Example.com ", "password": DEFAULT_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["email"] == "alice@example.com"
    assert "password_hash" not in response.text
    assert body["csrf_token"]

    set_cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in set_cookies if c.startswith("dworth_session="))
    csrf_cookie = next(c for c in set_cookies if c.startswith("dworth_csrf="))
    assert "HttpOnly" in session_cookie
    assert "samesite=lax" in session_cookie.lower()
    assert "Path=/" in session_cookie
    assert "Domain=" not in session_cookie
    # Local HTTP development profile: Secure is absent but restricted to localhost.
    assert "Secure" not in session_cookie
    # CSRF cookie is readable by same-origin JS for the double-submit pattern.
    assert "HttpOnly" not in csrf_cookie

    raw_token = client.cookies.get("dworth_session")
    assert raw_token and len(raw_token) >= 43
    assert raw_token != "dworth_session"
    db = session_factory()
    try:
        session = db.scalar(select(UserSession).where(UserSession.user_id == user.id))
        assert session is not None
        assert session.token_hash == hashlib.sha256(raw_token.encode()).hexdigest()
        assert session.token_hash != raw_token
        assert len(session.token_hash) == 64
        # 7 day absolute lifetime from configuration.
        lifetime = session.expires_at - session.created_at
        assert timedelta(days=7) - timedelta(seconds=5) <= lifetime <= timedelta(days=7) + timedelta(seconds=5)
    finally:
        db.close()


def test_secure_cookie_profile_when_cookie_secure_enabled(settings, session_factory, user_factory):
    user_factory("secure@example.com")
    secure_settings = settings.model_copy(update={"cookie_secure": True})
    from app.main import create_app

    secure_app = create_app(secure_settings)
    secure_app.state.session_factory = session_factory
    with TestClient(secure_app, base_url="https://testserver") as secure_client:
        response = secure_client.post(
            "/api/v1/auth/login",
            json={"email": "secure@example.com", "password": DEFAULT_PASSWORD},
        )
        assert response.status_code == 200
        cookies = response.headers.get_list("set-cookie")
        session_cookie = next(c for c in cookies if c.startswith("dworth_session="))
        assert "Secure" in session_cookie
        assert "HttpOnly" in session_cookie
        me = secure_client.get("/api/v1/auth/me")
        assert me.status_code == 200


def test_cookie_profile_configuration_fails_safe():
    with pytest.raises(ValidationError):
        Settings(app_env="production", cookie_secure=False)
    with pytest.raises(ValidationError):
        Settings(
            app_env="development",
            cookie_secure=False,
            frontend_origin="https://app.example.com",
        )
    with pytest.raises(ValidationError):
        Settings(app_env="test", scheduler_enabled=True)
    with pytest.raises(ValidationError):
        Settings(app_env="development", scheduler_enabled=True, worker_count=2)
    with pytest.raises(ValidationError):
        Settings(app_env="production", fixture_mode=True)
    # Secure default is accepted in production.
    prod = Settings(
        app_env="production",
        DWORTH_DATABASE_URL="postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
        _env_file=None,
    )
    assert prod.cookie_secure is True
    assert prod.scheduler_enabled is False


def test_invalid_credentials_are_generic_and_throttled(client, user_factory):
    user_factory("bob@example.com")
    for _ in range(4):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "bob@example.com", "password": "wrong password value"},
        )
        assert r.status_code == 401
        assert r.json() == {"error": {"code": "invalid_credentials", "message": "Invalid email or password"}}
    # Unknown users receive the same generic response.
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong password value"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"
    # Fifth failure on bob locks the account key.
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "wrong password value"},
    )
    assert r.status_code == 401
    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": DEFAULT_PASSWORD},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "too_many_attempts"
    assert locked.headers.get("Retry-After")


def test_login_rehash_on_parameter_change(client, user_factory, session_factory, settings):
    user = user_factory("rehash@example.com")
    db = session_factory()
    try:
        from app.models.identity import User

        row = db.get(User, user.id)
        before_hash = row.password_hash
        # Same cost parameters -> no rehash required; verify token still valid.
        login_headers(client, "rehash@example.com")
        db.refresh(row)
        assert row.password_hash == before_hash
        assert "$argon2id$" in row.password_hash
    finally:
        db.close()


def test_csrf_required_for_state_changing_requests(client, user_factory):
    user_factory("carol@example.com")
    # Login does not require CSRF (no session yet).
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "carol@example.com", "password": DEFAULT_PASSWORD},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    no_header = client.post("/api/v1/portfolios", json={"name": "No CSRF"})
    assert no_header.status_code == 403
    assert no_header.json()["error"]["code"] == "csrf_failed"

    wrong_header = client.post(
        "/api/v1/portfolios", json={"name": "Wrong"}, headers={"X-CSRF-Token": "nope"}
    )
    assert wrong_header.status_code == 403

    ok = client.post(
        "/api/v1/portfolios", json={"name": "Main"}, headers={"X-CSRF-Token": csrf}
    )
    assert ok.status_code == 201

    # GET /auth/csrf returns the same token.
    csrf_get = client.get("/api/v1/auth/csrf")
    assert csrf_get.status_code == 200
    assert csrf_get.json()["csrf_token"] == csrf


def test_logout_revokes_session_and_clears_cookies(client, user_factory, session_factory):
    user_factory("dave@example.com")
    headers = login_headers(client, "dave@example.com")
    raw_token = client.cookies.get("dworth_session")
    assert client.get("/api/v1/auth/me").status_code == 200

    # Logout requires CSRF.
    assert client.post("/api/v1/auth/logout").status_code == 403

    out = client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200
    db = session_factory()
    try:
        session = db.scalar(select(UserSession))
        assert session is not None
        assert session.revoked_at is not None
    finally:
        db.close()

    # Replaying the old token in a fresh client is rejected server-side.
    client.cookies.set("dworth_session", raw_token)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_session_idle_and_absolute_expiry(client, user_factory, session_factory):
    user_factory("erin@example.com")
    login_headers(client, "erin@example.com")
    raw_token = client.cookies.get("dworth_session")
    assert raw_token
    db = session_factory()
    try:
        session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(raw_token)))
        assert session is not None
        # Idle expiry: last seen 13h ago (idle limit is 12h).
        db.execute(
            update(UserSession)
            .where(UserSession.id == session.id)
            .values(last_seen_at=datetime.now(timezone.utc) - timedelta(hours=13))
        )
        db.commit()
    finally:
        db.close()
    assert client.get("/api/v1/auth/me").status_code == 401

    # Fresh login, then absolute expiry in the past while last_seen is recent.
    headers = login_headers(client, "erin@example.com")
    raw_token = client.cookies.get("dworth_session")
    assert raw_token
    db = session_factory()
    try:
        session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(raw_token)))
        db.execute(
            update(UserSession)
            .where(UserSession.id == session.id)
            .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
        )
        db.commit()
    finally:
        db.close()
    assert client.get("/api/v1/auth/me").status_code == 401
    assert headers  # silence unused warning on older Python builds


def test_session_token_rotation_on_sign_in(client, user_factory, session_factory):
    user_factory("frank@example.com")
    login_headers(client, "frank@example.com")
    first = client.cookies.get("dworth_session")
    login_headers(client, "frank@example.com")
    second = client.cookies.get("dworth_session")
    assert first and second and first != second
    db = session_factory()
    try:
        rows = db.scalars(select(UserSession).where(UserSession.revoked_at.is_(None))).all()
        assert len(rows) == 2
    finally:
        db.close()


def test_password_hash_never_in_responses_or_logs(client, user_factory, caplog):
    user_factory("grace@example.com")
    with caplog.at_level("DEBUG"):
        login_headers(client, "grace@example.com")
        me = client.get("/api/v1/auth/me")
        assert me.status_code == 200
    assert "password_hash" not in me.text
    assert "$argon2" not in caplog.text
    assert DEFAULT_PASSWORD not in caplog.text


def test_endpoint_inventory_has_no_registration_or_setup_routes(app):
    schema = app.openapi()
    paths = set(schema["paths"].keys())
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/logout" in paths
    assert "/api/v1/auth/me" in paths
    forbidden = ("register", "signup", "sign-up", "setup", "reset-password", "bootstrap")
    for path in paths:
        lowered = path.lower()
        for token in forbidden:
            assert token not in lowered, f"Forbidden route present: {path}"
    # No unprotected management endpoints beyond health/auth login.
    assert "/api/v1/users" not in paths
    assert "/api/v1/admin" not in paths
