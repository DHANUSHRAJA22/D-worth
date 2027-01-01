from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.manual import (
    ManualValuationCreate,
    ManualValuationOut,
    ManualValuationSupersede,
)
from app.services import manual_valuation as service

router = APIRouter(
    prefix="/manual-valuations",
    tags=["manual-valuations"],
    dependencies=[Depends(enforce_csrf)],
)


@router.get("", response_model=list[ManualValuationOut])
def list_manual_valuations(
    account_id: uuid.UUID | None = Query(default=None),
    status_filter: Literal["active", "superseded", "all"] = Query(default="active", alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ManualValuationOut]:
    rows = service.list_manual_valuations(
        db,
        user,
        account_id=account_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return [ManualValuationOut.model_validate(r) for r in rows]


@router.post("", response_model=ManualValuationOut, status_code=status.HTTP_201_CREATED)
def create_manual_valuation(
    data: ManualValuationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ManualValuationOut:
    return ManualValuationOut.model_validate(service.create_manual_valuation(db, user, data))


@router.get("/{valuation_id}", response_model=ManualValuationOut)
def get_manual_valuation(
    valuation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ManualValuationOut:
    return ManualValuationOut.model_validate(
        service.get_manual_valuation(db, user, valuation_id)
    )


@router.post(
    "/{valuation_id}/supersede",
    response_model=ManualValuationOut,
    status_code=status.HTTP_201_CREATED,
)
def supersede_manual_valuation(
    valuation_id: uuid.UUID,
    data: ManualValuationSupersede,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ManualValuationOut:
    return ManualValuationOut.model_validate(
        service.supersede_manual_valuation(db, user, valuation_id, data)
    )
