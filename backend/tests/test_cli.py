from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.cli import main as cli_main
from app.models.identity import User, UserSession
from app.services.auth import issue_session, verify_password
from tests.conftest import DEFAULT_PASSWORD


def _prompt(values):
    iterator = iter(values)

    def prompt(_text: str) -> str:
        return next(iterator)

    return prompt


def test_create_user_via_cli_hidden_prompt(settings, session_factory, capsys):
    code = cli_main(
        ["create-user", "--email", "cli@example.com"],
        password_prompt=_prompt([DEFAULT_PASSWORD, DEFAULT_PASSWORD]),
        settings=settings,
        session_factory=session_factory,
    )
    assert code == 0
    out = capsys.readouterr()
    assert "cli@example.com" in out.out
    assert DEFAULT_PASSWORD not in out.out
    assert DEFAULT_PASSWORD not in out.err

    db = session_factory()
    try:
        user = db.scalar(select(User).where(User.email == "cli@example.com"))
        assert user is not None
        assert "$argon2id$" in user.password_hash
        assert verify_password(DEFAULT_PASSWORD, user.password_hash, settings).valid
    finally:
        db.close()


def test_create_user_duplicate_and_validation_errors(settings, session_factory, capsys):
    args = ["create-user", "--email", "dup@example.com"]
    assert (
        cli_main(
            args,
            password_prompt=_prompt([DEFAULT_PASSWORD, DEFAULT_PASSWORD]),
            settings=settings,
            session_factory=session_factory,
        )
        == 0
    )
    # Duplicate is rejected.
    assert (
        cli_main(
            args,
            password_prompt=_prompt([DEFAULT_PASSWORD, DEFAULT_PASSWORD]),
            settings=settings,
            session_factory=session_factory,
        )
        == 2
    )
    assert "already exists" in capsys.readouterr().err
    # Mismatched confirmation is rejected without creating a user.
    assert (
        cli_main(
            ["create-user", "--email", "mismatch@example.com"],
            password_prompt=_prompt([DEFAULT_PASSWORD, "different password value"]),
            settings=settings,
            session_factory=session_factory,
        )
        == 2
    )
    assert "do not match" in capsys.readouterr().err
    # Policy length enforced (minimum 12 characters).
    assert (
        cli_main(
            ["create-user", "--email", "short@example.com"],
            password_prompt=_prompt(["short", "short"]),
            settings=settings,
            session_factory=session_factory,
        )
        == 2
    )
    assert "at least 12" in capsys.readouterr().err
    # Invalid email rejected by argparse/validation.
    assert (
        cli_main(
            ["create-user", "--email", "not-an-email"],
            password_prompt=_prompt([DEFAULT_PASSWORD, DEFAULT_PASSWORD]),
            settings=settings,
            session_factory=session_factory,
        )
        == 2
    )


def test_passwords_never_accepted_from_argv_or_env(
    settings, session_factory, monkeypatch, capsys
):
    secret = "SecretValueThatMustNeverAppear123"
    code = cli_main(
        ["create-user", "--email", "argv@example.com", "--password", secret],
        password_prompt=lambda _: (_ for _ in ()).throw(AssertionError("prompt should not be called")),
        settings=settings,
        session_factory=session_factory,
    )
    assert code == 2
    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
    assert "command-line" in captured.err

    code = cli_main(
        ["create-user", "--email", "eq@example.com", f"--password={secret}"],
        settings=settings,
        session_factory=session_factory,
    )
    assert code == 2
    assert secret not in capsys.readouterr().err

    monkeypatch.setenv("DWORTH_PASSWORD", secret)
    code = cli_main(
        ["create-user", "--email", "env@example.com"],
        password_prompt=_prompt([secret, secret]),
        settings=settings,
        session_factory=session_factory,
    )
    assert code == 2
    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
    assert "environment variables" in captured.err

    db = session_factory()
    try:
        assert db.scalar(select(User).where(User.email.in_(["argv@example.com", "eq@example.com", "env@example.com"]))) is None
    finally:
        db.close()


def test_reset_password_audits_and_revokes_sessions(settings, session_factory):
    from app.services.auth import create_user_by_operator

    db = session_factory()
    try:
        user = create_user_by_operator(
            db, settings, email="reset@example.com", password=DEFAULT_PASSWORD
        )
        _session, raw_token, _csrf = issue_session(db, user, settings)
        db.commit()
        first_session_id = _session.id
    finally:
        db.close()

    new_password = "a brand new passphrase value"
    code = cli_main(
        ["reset-password", "--email", "reset@example.com"],
        password_prompt=_prompt([new_password, new_password]),
        settings=settings,
        session_factory=session_factory,
    )
    assert code == 0

    db = session_factory()
    try:
        user = db.scalar(select(User).where(User.email == "reset@example.com"))
        assert verify_password(new_password, user.password_hash, settings).valid
        assert not verify_password(DEFAULT_PASSWORD, user.password_hash, settings).valid
        session = db.get(UserSession, first_session_id)
        assert session.revoked_at is not None
        from app.models.audit import AuditLog

        actions = [
            row.action
            for row in db.scalars(
                select(AuditLog).where(AuditLog.entity_id == user.id).order_by(AuditLog.occurred_at)
            ).all()
        ]
        assert "user.created" in actions
        assert "user.password_reset" in actions
    finally:
        db.close()

    # Same password as current is rejected.
    assert (
        cli_main(
            ["reset-password", "--email", "reset@example.com"],
            password_prompt=_prompt([new_password, new_password]),
            settings=settings,
            session_factory=session_factory,
        )
        == 2
    )
    # Unknown user.
    assert (
        cli_main(
            ["reset-password", "--email", "missing@example.com"],
            password_prompt=_prompt([new_password, new_password]),
            settings=settings,
            session_factory=session_factory,
        )
        == 2
    )
