from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.portfolio import PortfolioCreate, PortfolioOut, PortfolioUpdate
from app.services import portfolio as service

router = APIRouter(
    prefix="/portfolios", tags=["portfolios"], dependencies=[Depends(enforce_csrf)]
)


@router.get("", response_model=list[PortfolioOut])
def list_portfolios(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[PortfolioOut]:
    return [PortfolioOut.model_validate(p) for p in service.list_portfolios(db, user)]


@router.post("", response_model=PortfolioOut, status_code=status.HTTP_201_CREATED)
def create_portfolio(
    data: PortfolioCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortfolioOut:
    return PortfolioOut.model_validate(service.create_portfolio(db, user, data))


@router.get("/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(
    portfolio_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortfolioOut:
    return PortfolioOut.model_validate(service.get_portfolio(db, user, portfolio_id))


@router.patch("/{portfolio_id}", response_model=PortfolioOut)
def update_portfolio(
    portfolio_id: uuid.UUID,
    data: PortfolioUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortfolioOut:
    return PortfolioOut.model_validate(service.update_portfolio(db, user, portfolio_id, data))
