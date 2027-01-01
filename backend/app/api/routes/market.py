"""Market-data API routes (D-023 free stack).

All routes require authentication; POST routes additionally enforce CSRF via
the shared ``enforce_csrf`` dependency. Provider errors are sanitized by the
global error handlers; no API keys are ever included in responses.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    enforce_csrf,
    enforce_market_rate_limit,
    get_app_settings,
    get_current_user,
    get_db,
)
from app.core.config import Settings
from app.models.identity import User
from app.schemas.market import (
    MarketCandidateOut,
    MarketRefreshOut,
    MarketStatusOut,
    PricePreviewOut,
    PricePreviewRequest,
    QuickAddOut,
    QuickAddRequest,
)
from app.services import market as market_service

router = APIRouter(
    tags=["market"],
    dependencies=[Depends(enforce_csrf), Depends(enforce_market_rate_limit)],
)


@router.get("/market/search", response_model=list[MarketCandidateOut])
def search_market(
    q: str = Query(min_length=2, max_length=64),
    market: str = Query(pattern="^(IN|US|MF|CR)$"),
    limit: int = Query(default=10, ge=1, le=10),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[MarketCandidateOut]:
    """Search market instruments (Indian equities, US stocks/ETFs, MF schemes)."""
    return market_service.search_market(db, settings, q=q, market=market, limit=limit)


@router.post("/market/price-preview", response_model=PricePreviewOut)
def price_preview(
    payload: PricePreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PricePreviewOut:
    """Preview the provider unit price for a purchase date (no side effects)."""
    return market_service.price_preview(db, settings, payload)


@router.post(
    "/holdings/quick-add",
    response_model=QuickAddOut,
    status_code=status.HTTP_201_CREATED,
)
def quick_add_holding(
    payload: QuickAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> QuickAddOut:
    """Add a holding in one call: provider-priced (or user-priced) buy entry."""
    return market_service.quick_add(db, settings, user, payload)


@router.post("/market/refresh", response_model=MarketRefreshOut)
def refresh_market(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MarketRefreshOut:
    """Idempotently refresh prices for the user's held instruments."""
    return market_service.refresh_market(db, settings, user)


@router.get("/market/status", response_model=MarketStatusOut)
def market_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MarketStatusOut:
    """Provider configuration/freshness status (never includes keys)."""
    return market_service.market_status(db, settings, user)
