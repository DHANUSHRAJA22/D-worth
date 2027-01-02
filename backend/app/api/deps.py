"""Shared API dependencies: settings, DB session, authentication and CSRF."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
import time
from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import LoginThrottle, SlidingWindowThrottle, hash_password
from app.models.identity import User, UserSession
from app.services.auth import resolve_session, verify_csrf

MUTATING_METHODS = ("POST", "PUT", "PATCH", "DELETE")


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.session_factory
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def get_login_throttle(request: Request) -> LoginThrottle:
    return request.app.state.login_throttle


def get_market_throttle(request: Request) -> SlidingWindowThrottle:
    throttle = getattr(request.app.state, "market_throttle", None)
    if throttle is None:
        throttle = SlidingWindowThrottle(max_requests=120, window_seconds=60)
        request.app.state.market_throttle = throttle
    return throttle


@dataclass
class AuthContext:
    user: User
    session: UserSession


def _get_or_create_dev_user(db: Session, settings: Settings) -> User:
    user = db.execute(select(User).order_by(User.created_at.asc())).scalars().first()
    if user is not None:
        return user
    user = User(
        email="dev@localhost",
        password_hash=hash_password(secrets.token_urlsafe(32), settings),
        base_currency=settings.reporting_currency,
        timezone="Asia/Kolkata",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    raw_token = request.cookies.get(settings.session_cookie_name)
    resolved = resolve_session(db, settings, raw_token)
    if resolved is not None:
        user, session = resolved
        return AuthContext(user=user, session=session)
    if settings.skip_auth and settings.app_env == "development":
        user = _get_or_create_dev_user(db, settings)
        now = datetime.now(timezone.utc)
        dev_session = UserSession(
            user_id=user.id,
            token_hash="dev-skip-auth",
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=settings.session_absolute_days),
        )
        return AuthContext(user=user, session=dev_session)
    raise AppError(401, "unauthenticated", "Authentication required")


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    return ctx.user


def enforce_market_rate_limit(
    user: User = Depends(get_current_user),
    throttle: SlidingWindowThrottle = Depends(get_market_throttle),
) -> None:
    retry_after = throttle.check(str(user.id), time.time())
    if retry_after is not None:
        raise AppError(
            429,
            "rate_limited",
            "Too many market-data requests; please slow down",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_csrf(
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    """Require a double-submit CSRF token on every state-changing request.

    Authentication is resolved first so unauthenticated requests consistently
    receive 401 before CSRF is evaluated.
    """
    if request.method.upper() in MUTATING_METHODS:
        if settings.skip_auth and settings.app_env == "development":
            return ctx
        csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
        csrf_header = request.headers.get(settings.csrf_header_name)
        if not verify_csrf(csrf_cookie, csrf_header):
            raise AppError(403, "csrf_failed", "CSRF validation failed")
    return ctx
