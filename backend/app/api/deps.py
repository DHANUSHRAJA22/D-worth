"""Shared API dependencies: settings, DB session, authentication and CSRF."""

from __future__ import annotations

import time
from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import LoginThrottle, SlidingWindowThrottle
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


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    raw_token = request.cookies.get(settings.session_cookie_name)
    resolved = resolve_session(db, settings, raw_token)
    if resolved is None:
        raise AppError(401, "unauthenticated", "Authentication required")
    user, session = resolved
    return AuthContext(user=user, session=session)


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
        csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
        csrf_header = request.headers.get(settings.csrf_header_name)
        if not verify_csrf(csrf_cookie, csrf_header):
            raise AppError(403, "csrf_failed", "CSRF validation failed")
    return ctx
