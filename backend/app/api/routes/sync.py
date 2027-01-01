from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_app_settings, get_current_user, get_db
from app.core.config import Settings
from app.core.errors import AppError
from app.models.identity import User
from app.models.ingestion import SyncRun
from app.schemas.ingestion import SyncRunOut, SyncRunRequest
from app.services.ingestion import IngestionService

router = APIRouter(
    prefix="/sync-runs", tags=["ingestion"], dependencies=[Depends(enforce_csrf)]
)


def _get_owned_sync_run(db: Session, user: User, run_id: uuid.UUID) -> SyncRun:
    run = db.scalar(
        select(SyncRun).where(SyncRun.id == run_id, SyncRun.user_id == user.id)
    )
    if run is None:
        raise AppError(404, "not_found", "Sync run not found")
    return run


@router.get("", response_model=list[SyncRunOut])
def list_sync_runs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    provider_code: str | None = Query(default=None, max_length=64),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SyncRunOut]:
    stmt = select(SyncRun).where(SyncRun.user_id == user.id)
    if provider_code:
        stmt = stmt.where(SyncRun.provider_code == provider_code)
    stmt = stmt.order_by(SyncRun.started_at.desc(), SyncRun.id).limit(limit).offset(offset)
    return [SyncRunOut.model_validate(run) for run in db.scalars(stmt).all()]


@router.post("", response_model=SyncRunOut, status_code=status.HTTP_201_CREATED)
def trigger_sync_run(
    data: SyncRunRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SyncRunOut:
    """Run a manual sync for the authenticated user (fixture adapters in Phase 1)."""
    run = IngestionService(db, settings).run_sync(
        provider_code=data.provider_code,
        scope=data.scope,
        trigger="manual",
        user_id=user.id,
        account_id=data.account_id,
    )
    return SyncRunOut.model_validate(run)


@router.get("/{run_id}", response_model=SyncRunOut)
def get_sync_run(
    run_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyncRunOut:
    return SyncRunOut.model_validate(_get_owned_sync_run(db, user, run_id))
