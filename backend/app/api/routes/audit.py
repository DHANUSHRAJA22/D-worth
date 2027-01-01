from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.models.audit import AuditLog
from app.models.identity import User
from app.schemas.ingestion import AuditLogOut

router = APIRouter(
    prefix="/audit-log", tags=["audit"], dependencies=[Depends(enforce_csrf)]
)


@router.get("", response_model=list[AuditLogOut])
def list_audit_log(
    entity_type: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    """User-scoped, read-only audit history. There are no mutation routes."""
    stmt = select(AuditLog).where(AuditLog.user_id == user.id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    stmt = (
        stmt.order_by(AuditLog.occurred_at.desc(), AuditLog.id)
        .limit(limit)
        .offset(offset)
    )
    return [AuditLogOut.model_validate(row) for row in db.scalars(stmt).all()]
