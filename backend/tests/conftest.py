from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_APP_URL = os.environ.get(
    "DWORTH_TEST_APP_URL",
    "postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
)
TEST_OWNER_URL = os.environ.get(
    "DWORTH_TEST_OWNER_URL",
    "postgresql+psycopg://dworth_owner@localhost:5433/dworth_test",
)
DEFAULT_PASSWORD = "correct horse battery staple"


def alembic_config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("prepend_sys_path", str(BACKEND_DIR))
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrate_test_db():
    """Bring the test database to the latest migration before tests run."""
    previous = os.environ.get("DWORTH_OWNER_DATABASE_URL")
    os.environ["DWORTH_OWNER_DATABASE_URL"] = TEST_OWNER_URL
    cfg = alembic_config()
    try:
        command.downgrade(cfg, "base")
    except Exception:  # noqa: BLE001 - fresh database has no alembic_version yet
        pass
    command.upgrade(cfg, "head")
    yield
    if previous is None:
        os.environ.pop("DWORTH_OWNER_DATABASE_URL", None)
    else:
        os.environ["DWORTH_OWNER_DATABASE_URL"] = previous


@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(
        TEST_APP_URL,
        future=True,
        connect_args={"options": "-c timezone=utc"},
    )
    yield engine
    engine.dispose()


@pytest.fixture
def db_connection(db_engine):
    """Outer transaction rolled back after each test (works with append-only audit)."""
    conn = db_engine.connect()
    trans = conn.begin()
    try:
        yield conn
    finally:
        trans.rollback()
        conn.close()


@pytest.fixture
def session_factory(db_connection):
    def make() -> Session:
        return Session(
            bind=db_connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

    return make


@pytest.fixture
def settings():
    from app.core.config import Settings

    return Settings(
        app_env="test",
        cookie_secure=False,
        fixture_mode=True,
        scheduler_enabled=False,
        database_url=TEST_APP_URL,
        frontend_origin="http://localhost:3000",
        argon2_time_cost=1,
        argon2_memory_cost=8192,
        argon2_parallelism=1,
        stale_after_days=7,
    )


@pytest.fixture
def app(settings, session_factory):
    from app.main import create_app

    application = create_app(settings)
    application.state.session_factory = session_factory
    return application


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def user_factory(session_factory, settings):
    from app.services.auth import create_user_by_operator

    def make(email: str, password: str = DEFAULT_PASSWORD):
        db = session_factory()
        try:
            return create_user_by_operator(db, settings, email=email, password=password)
        finally:
            db.close()

    return make


def login_headers(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def authed(client, user_factory):
    user = user_factory("owner@example.com")
    headers = login_headers(client, "owner@example.com")
    return {"user": user, "client": client, "headers": headers}
