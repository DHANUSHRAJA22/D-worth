from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_app_settings, get_current_user, get_db
from app.core.config import Settings
from app.models.identity import User
from app.schemas.valuation import ValuationHistoryOut, ValuationOut
from app.services.valuation import compute_valuation, compute_valuation_history

router = APIRouter(
    prefix="/valuation", tags=["valuation"], dependencies=[Depends(enforce_csrf)]
)


@router.get("", response_model=ValuationOut)
def get_valuation(
    valuation_date: date | None = Query(default=None),
    portfolio_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ValuationOut:
    """Provenance-tagged valuation computed on read (O-08 Phase 1 provisional)."""
    return compute_valuation(
        db,
        settings,
        user,
        valuation_date=valuation_date,
        portfolio_id=portfolio_id,
    )


@router.get("/history", response_model=ValuationHistoryOut)
def get_valuation_history(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    portfolio_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ValuationHistoryOut:
    """Point-in-time INR net-worth series using stored prices, FX and manual values."""
    end = to_date or datetime.now(timezone.utc).date()
    start = from_date or (end - timedelta(days=30))
    return compute_valuation_history(
        db,
        settings,
        user,
        from_date=start,
        to_date=end,
        portfolio_id=portfolio_id,
    )
