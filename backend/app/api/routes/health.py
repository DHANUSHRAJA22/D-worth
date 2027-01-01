from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db
from app.core.config import Settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    """Public liveness/readiness probe: backend plus database connectivity."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - report degraded without internals
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "unavailable"},
        )
    return {
        "status": "ok",
        "database": "ok",
        "environment": settings.app_env,
        "scheduler": "enabled" if settings.scheduler_enabled else "disabled",
        "fixture_mode": settings.fixture_mode,
    }
