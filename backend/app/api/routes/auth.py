from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    enforce_csrf,
    get_app_settings,
    get_auth_context,
    get_current_user,
    get_db,
    get_login_throttle,
)
from app.core.config import Settings
from app.core.security import LoginThrottle
from app.models.identity import User
from app.schemas.auth import CsrfResponse, LoginRequest, LoginResponse, MessageResponse, UserOut
from app.services.auth import authenticate, new_csrf_token, revoke_session

router = APIRouter(prefix="/auth", tags=["auth"])


def _cookie_max_age(settings: Settings) -> int:
    return int(timedelta(days=settings.session_absolute_days).total_seconds())


def _set_auth_cookies(
    response: Response, settings: Settings, raw_token: str, csrf_token: str
) -> None:
    max_age = _cookie_max_age(settings)
    # Session cookie: opaque token, never readable by JavaScript, host-only.
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    # CSRF cookie for the double-submit pattern (readable by the same-origin app).
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    for key, httponly in (
        (settings.session_cookie_name, True),
        (settings.csrf_cookie_name, False),
    ):
        response.set_cookie(
            key=key,
            value="",
            max_age=0,
            httponly=httponly,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            path="/",
        )


@router.post("/login", response_model=LoginResponse)
def login(
    data: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    throttle: LoginThrottle = Depends(get_login_throttle),
) -> LoginResponse:
    user, _session, raw_token, csrf_token = authenticate(
        db,
        settings,
        throttle,
        email=data.email,
        password=data.password,
    )
    _set_auth_cookies(response, settings, raw_token, csrf_token)
    return LoginResponse(user=UserOut.model_validate(user), csrf_token=csrf_token)


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    revoke_session(db, ctx.session)
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Signed out")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/csrf", response_model=CsrfResponse)
def csrf(
    request: Request,
    response: Response,
    _ctx: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_app_settings),
) -> CsrfResponse:
    """Return the current CSRF token, issuing one if the cookie is absent."""
    token = request.cookies.get(settings.csrf_cookie_name) or new_csrf_token()
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=token,
        max_age=_cookie_max_age(settings),
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    return CsrfResponse(csrf_token=token)
