from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.portfolio import AccountCreate, AccountOut, AccountUpdate
from app.services import portfolio as service

router = APIRouter(
    prefix="/accounts", tags=["accounts"], dependencies=[Depends(enforce_csrf)]
)


@router.get("", response_model=list[AccountOut])
def list_accounts(
    portfolio_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AccountOut]:
    return [AccountOut.model_validate(a) for a in service.list_accounts(db, user, portfolio_id)]


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    data: AccountCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccountOut:
    return AccountOut.model_validate(service.create_account(db, user, data))


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccountOut:
    return AccountOut.model_validate(service.get_account(db, user, account_id))


@router.patch("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: uuid.UUID,
    data: AccountUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccountOut:
    return AccountOut.model_validate(service.update_account(db, user, account_id, data))
