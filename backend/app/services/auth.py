"""Authentication, session lifecycle and CSRF support (D-014 / O-19)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    LoginThrottle,
    constant_time_equals,
    generate_token,
    hash_password,
    hash_token,
    normalize_email,
    validate_password_policy,
    verify_password,
)
from app.models.identity import User, UserSession
from app.services.audit import NIL_UUID, write_audit

# A fixed dummy hash used to equalise timing for unknown email addresses.
_DUMMY_HASH_CACHE: dict[tuple[int, int, int, int, int], str] = {}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def idle_deadline(session: UserSession, settings: Settings) -> datetime:
    return _as_utc(session.last_seen_at) + timedelta(hours=settings.session_idle_hours)


def is_session_valid(session: UserSession, settings: Settings, now: datetime) -> bool:
    if session.revoked_at is not None:
        return False
    if now >= _as_utc(session.expires_at):
        return False
    if now >= idle_deadline(session, settings):
        return False
    return True


def issue_session(
    db: Session, user: User, settings: Settings, now: datetime | None = None
) -> tuple[UserSession, str, str]:
    """Create a fresh opaque session. Returns (row, raw_token, csrf_token)."""
    now = now or utcnow()
    raw_token = generate_token(32)  # 256 bits of entropy
    csrf_token = generate_token(32)
    expires_at = now + timedelta(days=settings.session_absolute_days)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        created_at=now,
        last_seen_at=now,
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()
    return session, raw_token, csrf_token


def authenticate(
    db: Session,
    settings: Settings,
    throttle: LoginThrottle,
    *,
    email: str,
    password: str,
    now: datetime | None = None,
) -> tuple[User, UserSession, str, str]:
    """Verify credentials and issue a fresh session.

    The ``email`` parameter accepts either an email address or a username.
    Raises AppError with generic messages (401/429) on failure. Failed attempts
    and successful sign-ins are audited without secrets.
    """
    now = now or utcnow()

    # Determine whether the identifier looks like an email or a bare username.
    raw_identifier = (email or "").strip()
    try:
        normalized_email: str | None = normalize_email(raw_identifier)
        is_email = True
    except ValueError:
        normalized_email = None
        is_email = False

    # The throttle key and the username lookup use the same normalized value.
    username_candidate = raw_identifier.lower()[:80]
    identifier = (
        normalized_email
        if normalized_email is not None
        else (username_candidate or "unknown")
    )

    if throttle.is_locked(identifier, now.timestamp()):
        retry_after = throttle.retry_after(identifier, now.timestamp())
        raise AppError(
            429,
            "too_many_attempts",
            "Too many sign-in attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    # Look up by email first (if it parses as one), then fall back to username.
    user = None
    if is_email and normalized_email is not None:
        user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None and username_candidate:
        user = db.scalar(select(User).where(User.username == username_candidate))
    password_ok = False
    needs_rehash = False
    if user is not None and user.is_active:
        check = verify_password(password, user.password_hash, settings)
        password_ok = check.valid
        needs_rehash = check.needs_rehash
    else:
        # Equalise timing for unknown users / disabled accounts.
        key = (
            settings.argon2_time_cost,
            settings.argon2_memory_cost,
            settings.argon2_parallelism,
            settings.argon2_hash_len,
            settings.argon2_salt_len,
        )
        dummy = _DUMMY_HASH_CACHE.get(key)
        if dummy is None:
            dummy = hash_password(generate_token(16), settings)
            _DUMMY_HASH_CACHE[key] = dummy
        verify_password(password, dummy, settings)

    if not password_ok or user is None:
        throttle.register_failure(
            identifier,
            now.timestamp(),
            settings.login_max_attempts,
            settings.login_window_seconds,
            settings.login_lockout_seconds,
        )
        write_audit(
            db,
            user_id=user.id if user is not None else None,
            actor="anonymous",
            entity_type="user_session",
            entity_id=user.id if user is not None else NIL_UUID,
            action="auth.login_failed",
            after_state={"reason": "invalid_credentials"},
        )
        db.commit()
        raise AppError(401, "invalid_credentials", "Invalid email or password")

    if needs_rehash:
        user.password_hash = hash_password(password, settings)
    throttle.reset(identifier)
    session, raw_token, csrf_token = issue_session(db, user, settings, now)
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="user_session",
        entity_id=session.id,
        action="auth.login_succeeded",
        after_state={"user_id": user.id},
    )
    db.commit()
    return user, session, raw_token, csrf_token


def resolve_session(
    db: Session, settings: Settings, raw_token: str | None, now: datetime | None = None
) -> tuple[User, UserSession] | None:
    if not raw_token:
        return None
    now = now or utcnow()
    token_hash = hash_token(raw_token)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    if session is None or not is_session_valid(session, settings, now):
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    # Refresh idle timestamp with a small write-amplification reduction.
    if now - _as_utc(session.last_seen_at) > timedelta(seconds=30):
        session.last_seen_at = now
        db.commit()
    return user, session


def revoke_session(
    db: Session, session: UserSession, now: datetime | None = None
) -> None:
    now = now or utcnow()
    session.revoked_at = now
    write_audit(
        db,
        user_id=session.user_id,
        actor="user",
        entity_type="user_session",
        entity_id=session.id,
        action="auth.logout",
        after_state={"revoked": True},
    )
    db.commit()


def cleanup_expired_sessions(
    db: Session, settings: Settings, now: datetime | None = None
) -> int:
    """Delete session rows that can no longer be valid (housekeeping)."""
    now = now or utcnow()
    cutoff = now - timedelta(days=settings.session_absolute_days)
    rows = db.scalars(
        select(UserSession).where(
            (UserSession.expires_at < now - timedelta(days=1))
            | (UserSession.created_at < cutoff)
        )
    ).all()
    for row in rows:
        db.delete(row)
    if rows:
        db.commit()
    return len(rows)


def verify_csrf(csrf_cookie: str | None, csrf_header: str | None) -> bool:
    if not csrf_cookie or not csrf_header:
        return False
    return constant_time_equals(csrf_cookie, csrf_header)


def new_csrf_token() -> str:
    return generate_token(32)


# --- Operator provisioning (CLI only; no HTTP route) -------------------------


def create_user_by_operator(
    db: Session,
    settings: Settings,
    *,
    email: str,
    password: str,
    username: str | None = None,
    base_currency: str = "INR",
    timezone_name: str = "Asia/Kolkata",
) -> User:
    """Create a user from the operator CLI. Never callable from HTTP."""
    try:
        normalized = normalize_email(email)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    validate_password_policy(password, settings)
    if db.scalar(select(User).where(User.email == normalized)) is not None:
        raise ValueError("A user with this email already exists")
    if username is not None:
        username = username.strip().lower()[:80] or None
        if (
            username
            and db.scalar(select(User).where(User.username == username)) is not None
        ):
            raise ValueError("A user with this username already exists")
    user = User(
        email=normalized,
        username=username,
        password_hash=hash_password(password, settings),
        base_currency=base_currency.upper(),
        timezone=timezone_name,
        is_active=True,
    )
    db.add(user)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="operator-cli",
        entity_type="user",
        entity_id=user.id,
        action="user.created",
        after_state={"email": user.email, "base_currency": user.base_currency},
    )
    db.commit()
    return user


def reset_password_by_operator(
    db: Session, settings: Settings, *, email: str, new_password: str
) -> User:
    try:
        normalized = normalize_email(email)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    validate_password_policy(new_password, settings)
    user = db.scalar(select(User).where(User.email == normalized))
    if user is None:
        raise ValueError("No user found with this email")
    if not user.is_active:
        raise ValueError("User account is disabled")
    if verify_password(new_password, user.password_hash, settings).valid:
        raise ValueError("New password must differ from the current password")
    user.password_hash = hash_password(new_password, settings)
    # Revoke all existing sessions after an operator password reset.
    now = utcnow()
    sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
        )
    ).all()
    for session in sessions:
        session.revoked_at = now
    write_audit(
        db,
        user_id=user.id,
        actor="operator-cli",
        entity_type="user",
        entity_id=user.id,
        action="user.password_reset",
        after_state={"sessions_revoked": len(sessions)},
    )
    db.commit()
    return user
