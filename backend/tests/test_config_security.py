from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


PASSWORDLESS_VALID_URL = "postgresql+psycopg://dworth_app@localhost:5432/dworth_test"
INVALID_URL = "postgresql+psycopg://dworth_app@"


def _clear_database_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DWORTH_DATABASE_URL", raising=False)


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch):
    _clear_database_env(monkeypatch)

    with pytest.raises(ValidationError) as exc:
        Settings(app_env="test", _env_file=None)

    message = str(exc.value)
    assert "DWORTH_DATABASE_URL" in message
    assert "Field required" in message


def test_invalid_database_url_is_rejected_without_echo(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DWORTH_DATABASE_URL", INVALID_URL)

    with pytest.raises(ValidationError) as exc:
        Settings(app_env="test", _env_file=None)

    output = str(exc.value)
    assert "DWORTH_DATABASE_URL" in output
    assert INVALID_URL not in output


def test_passwordless_localhost_database_url_is_valid(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DWORTH_DATABASE_URL", PASSWORDLESS_VALID_URL)

    settings = Settings(app_env="test")

    assert settings.database_url.get_secret_value() == PASSWORDLESS_VALID_URL
    dumped = settings.model_dump_json()
    assert "**********" in dumped
    assert "DWORTH_DATABASE_URL" not in dumped


def test_invalid_database_scheme_is_rejected(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DWORTH_DATABASE_URL", "mysql://dworth_app@localhost/dworth_test")

    with pytest.raises(ValidationError) as exc:
        Settings(app_env="test", _env_file=None)

    message = str(exc.value)
    assert "PostgreSQL" in message


def test_engine_boundary_unwraps_secret(monkeypatch: pytest.MonkeyPatch):
    from pydantic import SecretStr

    from app.core import db

    settings = Settings.model_construct(
        database_url=SecretStr(PASSWORDLESS_VALID_URL),
    )
    received: list[str] = []

    def fake_engine_for_url(database_url: str):
        received.append(database_url)
        return object()

    monkeypatch.setattr(db, "_engine_for_url", fake_engine_for_url)

    db.build_session_factory(settings)

    assert received == [PASSWORDLESS_VALID_URL]
    assert isinstance(received[0], str)


def test_rejected_database_url_does_not_leak_password(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DWORTH_DATABASE_URL", INVALID_URL)

    try:
        Settings(app_env="test")
    except ValidationError as exc:
        rendered = str(exc)
        rendered_repr = repr(exc)
        assert "test_password" not in rendered
        assert "test_password" not in rendered_repr
        assert INVALID_URL not in rendered
        assert INVALID_URL not in rendered_repr
    else:
        pytest.fail("invalid database URL was accepted")
