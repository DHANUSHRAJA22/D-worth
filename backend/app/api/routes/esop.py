"""Qualcomm ESOP tracker API routes (Phase 6).

Endpoints:
- GET    /api/v1/esop                  list ESOP grants
- POST   /api/v1/esop                  create an ESOP grant
- PATCH  /api/v1/esop/{id}             update an ESOP grant
- DELETE /api/v1/esop/{id}             delete an ESOP grant
- GET    /api/v1/esop/pinned-widget    quote + INR FX + grant totals (no outbound calls)
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.decimals import Decimal as _Dec
from app.core.errors import AppError
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr
from app.models.esop import EsopGrant
from app.models.identity import User
from app.models.market import MarketInstrument, Price
from app.services.audit import write_audit

ZERO = _Dec("0")
router = APIRouter(prefix="/esop", tags=["esop"], dependencies=[Depends(enforce_csrf)])

# ---------------------------------------------------------------------------
# Local request/response schemas
# ---------------------------------------------------------------------------


class EsopGrantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(..., min_length=1, max_length=200)
    symbol: str = Field(..., min_length=1, max_length=20)
    grant_type: str = Field(..., description="rsu | option")
    total_shares: DecimalInput = Field(..., gt=0)
    vested_shares: DecimalInput = Field(default=Decimal("0"), ge=0)
    exercise_price_usd: DecimalInput | None = Field(default=None, ge=0)
    grant_date: date
    vest_schedule_note: str | None = None


class EsopGrantUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_shares: DecimalInput | None = Field(default=None, gt=0)
    vested_shares: DecimalInput | None = Field(default=None, ge=0)
    exercise_price_usd: DecimalInput | None = Field(default=None, ge=0)
    grant_date: date | None = None
    vest_schedule_note: str | None = None


class EsopGrantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    company_name: str
    symbol: str
    grant_type: str
    total_shares: DecimalStr
    vested_shares: DecimalStr
    exercise_price_usd: OptionalDecimalStr
    grant_date: date
    vest_schedule_note: str | None
    created_at: datetime
    updated_at: datetime


class EsopPinnedWidget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    company_name: str
    price_usd: str | None
    price_inr: str | None
    usd_inr_fx: str | None
    price_freshness: str | None
    price_as_of: str | None
    fx_as_of: str | None
    total_shares: str
    vested_shares: str
    unvested_shares: str
    exercise_price_usd: OptionalDecimalStr
    total_grant_value_inr: str | None
    vested_value_inr: str | None
    unvested_value_inr: str | None
    estimated_gain_inr: str | None
    warnings: list[str] = Field(default_factory=list)
    last_updated: str | None


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _validate_grant_payload(
    grant_type: str,
    total_shares: Decimal,
    vested_shares: Decimal,
    exercise_price_usd: Decimal | None,
    symbol: str,
) -> list[str]:
    """Validate ESOP grant payload. Returns list of warnings."""
    warnings = []

    if grant_type not in ("rsu", "option"):
        raise AppError(422, "validation_error", "grant_type must be 'rsu' or 'option'")

    if total_shares <= ZERO:
        raise AppError(422, "validation_error", "total_shares must be positive")

    if vested_shares < ZERO:
        raise AppError(422, "validation_error", "vested_shares must be non-negative")
    if vested_shares > total_shares:
        raise AppError(
            422, "validation_error", "vested_shares cannot exceed total_shares"
        )

    symbol_upper = symbol.strip().upper()
    if not symbol_upper or len(symbol_upper) > 20:
        raise AppError(422, "validation_error", "symbol must be 1-20 characters")

    if grant_type == "option":
        if exercise_price_usd is None:
            raise AppError(
                422,
                "validation_error",
                "exercise_price_usd is required for option grants",
            )
        if exercise_price_usd < ZERO:
            raise AppError(
                422, "validation_error", "exercise_price_usd must be non-negative"
            )
    else:
        if exercise_price_usd is not None:
            warnings.append("exercise_price_usd ignored for RSU grants")

    return warnings


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("", response_model=list[EsopGrantOut])
def list_esop_grants(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EsopGrantOut]:
    """List the authenticated user's ESOP grants."""
    grants = list(
        db.scalars(
            select(EsopGrant)
            .where(EsopGrant.user_id == user.id)
            .order_by(EsopGrant.created_at.desc())
        ).all()
    )
    return [EsopGrantOut.model_validate(g) for g in grants]


@router.post("", response_model=EsopGrantOut, status_code=status.HTTP_201_CREATED)
def create_esop_grant(
    payload: EsopGrantCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EsopGrantOut:
    """Create a new ESOP grant."""
    symbol = payload.symbol.strip().upper()
    exercise_price = payload.exercise_price_usd
    if payload.grant_type == "rsu":
        exercise_price = None

    warnings = _validate_grant_payload(
        payload.grant_type,
        payload.total_shares,
        payload.vested_shares,
        exercise_price,
        symbol,
    )

    grant = EsopGrant(
        user_id=user.id,
        company_name=payload.company_name,
        symbol=symbol,
        grant_type=payload.grant_type,
        total_shares=payload.total_shares,
        vested_shares=payload.vested_shares,
        exercise_price_usd=exercise_price,
        grant_date=payload.grant_date,
        vest_schedule_note=payload.vest_schedule_note,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)

    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="esop_grant",
        entity_id=grant.id,
        action="esop_grant.created",
        after_state={
            "company_name": grant.company_name,
            "symbol": grant.symbol,
            "grant_type": grant.grant_type,
            "total_shares": str(grant.total_shares),
            "vested_shares": str(grant.vested_shares),
            "exercise_price_usd": str(grant.exercise_price_usd)
            if grant.exercise_price_usd is not None
            else None,
            "grant_date": grant.grant_date.isoformat(),
        },
    )
    db.commit()

    return EsopGrantOut.model_validate(grant)


@router.patch("/{grant_id}", response_model=EsopGrantOut)
def update_esop_grant(
    grant_id: UUID = Path(...),
    payload: EsopGrantUpdate = ...,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EsopGrantOut:
    """Update an ESOP grant."""
    grant = db.scalar(
        select(EsopGrant).where(EsopGrant.id == grant_id, EsopGrant.user_id == user.id)
    )
    if grant is None:
        raise AppError(404, "not_found", "ESOP grant not found")

    before_state = {
        "company_name": grant.company_name,
        "symbol": grant.symbol,
        "grant_type": grant.grant_type,
        "total_shares": str(grant.total_shares),
        "vested_shares": str(grant.vested_shares),
        "exercise_price_usd": str(grant.exercise_price_usd)
        if grant.exercise_price_usd is not None
        else None,
        "grant_date": grant.grant_date.isoformat(),
        "vest_schedule_note": grant.vest_schedule_note,
    }

    update_data = payload.model_dump(exclude_unset=True)

    new_grant_type = update_data.get("grant_type", grant.grant_type)
    new_total_shares = update_data.get("total_shares", grant.total_shares)
    new_vested_shares = update_data.get("vested_shares", grant.vested_shares)
    new_exercise_price = update_data.get("exercise_price_usd", grant.exercise_price_usd)
    new_symbol = (
        update_data.get("symbol", grant.symbol).strip().upper()
        if "symbol" in update_data
        else grant.symbol
    )

    if new_grant_type == "rsu":
        new_exercise_price = None

    _validate_grant_payload(
        new_grant_type,
        new_total_shares,
        new_vested_shares,
        new_exercise_price,
        new_symbol,
    )

    for field, value in update_data.items():
        if field == "symbol":
            value = value.strip().upper()
        if field == "exercise_price_usd" and new_grant_type == "rsu":
            value = None
        setattr(grant, field, value)

    db.commit()
    db.refresh(grant)

    after_state = {
        "company_name": grant.company_name,
        "symbol": grant.symbol,
        "grant_type": grant.grant_type,
        "total_shares": str(grant.total_shares),
        "vested_shares": str(grant.vested_shares),
        "exercise_price_usd": str(grant.exercise_price_usd)
        if grant.exercise_price_usd is not None
        else None,
        "grant_date": grant.grant_date.isoformat(),
        "vest_schedule_note": grant.vest_schedule_note,
    }
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="esop_grant",
        entity_id=grant.id,
        action="esop_grant.updated",
        before_state=before_state,
        after_state=after_state,
    )
    db.commit()

    return EsopGrantOut.model_validate(grant)


@router.delete("/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_esop_grant(
    grant_id: UUID = Path(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete an ESOP grant."""
    grant = db.scalar(
        select(EsopGrant).where(EsopGrant.id == grant_id, EsopGrant.user_id == user.id)
    )
    if grant is None:
        raise AppError(404, "not_found", "ESOP grant not found")

    before_state = {
        "company_name": grant.company_name,
        "symbol": grant.symbol,
        "grant_type": grant.grant_type,
        "total_shares": str(grant.total_shares),
        "vested_shares": str(grant.vested_shares),
        "exercise_price_usd": str(grant.exercise_price_usd)
        if grant.exercise_price_usd is not None
        else None,
        "grant_date": grant.grant_date.isoformat(),
        "vest_schedule_note": grant.vest_schedule_note,
    }

    db.delete(grant)
    db.commit()

    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="esop_grant",
        entity_id=grant_id,
        action="esop_grant.deleted",
        before_state=before_state,
    )
    db.commit()


@router.get("/pinned-widget", response_model=EsopPinnedWidget)
def get_esop_pinned_widget(
    symbol: str = Query(default="QCOM", description="Stock symbol (e.g., QCOM)"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EsopPinnedWidget:
    """Return pinned widget data: latest recorded quote, INR FX, and grant totals.

    NO outbound provider calls. Reads latest recorded Price <= now for matching
    US market instrument and stored FxRate USD/INR <= now.

    Vested shares contribute to Net Worth; unvested shares are shown
    separately so Net Worth is never overstated.
    """
    warnings: list[str] = []

    symbol_upper = symbol.strip().upper()

    price_usd: Decimal | None = None
    price_freshness: str | None = None
    price_as_of: str | None = None

    instrument = db.scalar(
        select(MarketInstrument).where(
            MarketInstrument.symbol == symbol_upper,
            MarketInstrument.market == "US",
        )
    )

    if instrument is not None:
        price_row = db.scalar(
            select(Price)
            .where(
                Price.instrument_id == instrument.id,
                Price.price_date <= datetime.now(timezone.utc).date(),
            )
            .order_by(Price.price_date.desc())
        )
        if price_row is not None:
            price_usd = price_row.close_price
            price_as_of = price_row.price_date.isoformat()
            price_freshness = price_row.source or "eod"

    usd_inr_fx: Decimal | None = None
    fx_as_of: str | None = None

    from app.models.market import FxRate

    fx_row = db.scalar(
        select(FxRate)
        .where(
            FxRate.base_currency == "USD",
            FxRate.quote_currency == "INR",
            FxRate.as_of <= datetime.now(timezone.utc).date(),
        )
        .order_by(FxRate.as_of.desc())
    )
    if fx_row is not None:
        usd_inr_fx = fx_row.rate
        fx_as_of = fx_row.as_of.isoformat()

    grants = list(
        db.scalars(
            select(EsopGrant).where(
                EsopGrant.user_id == user.id,
                EsopGrant.symbol == symbol_upper,
            )
        ).all()
    )

    total_shares = ZERO
    vested_shares = ZERO
    for g in grants:
        total_shares += _Dec(str(g.total_shares))
        vested_shares += _Dec(str(g.vested_shares))

    unvested_shares = total_shares - vested_shares

    company_name = "Qualcomm Inc." if symbol_upper == "QCOM" else symbol_upper

    # Build grant data for valuation service (per-grant strike prices)
    grant_data = []
    for g in grants:
        grant_data.append(
            {
                "grant_type": g.grant_type,
                "total_shares": _Dec(str(g.total_shares)),
                "vested_shares": _Dec(str(g.vested_shares)),
                "exercise_price_usd": _Dec(str(g.exercise_price_usd))
                if g.exercise_price_usd is not None
                else None,
            }
        )

    # Compute values using financial engineer's service if available, else inline
    price_inr: Decimal | None = None
    vested_value_inr: Decimal | None = None
    unvested_value_inr: Decimal | None = None
    estimated_gain_inr: Decimal | None = None

    try:
        from app.services.esop_valuation import EsopValuation, value_esop_grants

        valuation: EsopValuation = value_esop_grants(
            grants=grant_data,
            price_usd=price_usd,
            usd_inr_fx=usd_inr_fx,
        )

        price_inr = valuation.price_inr
        vested_value_inr = valuation.vested_value_inr
        unvested_value_inr = valuation.unvested_value_inr
        estimated_gain_inr = valuation.estimated_gain_inr

    except (ImportError, SyntaxError):
        warnings.append(
            "ESOP valuation service not available; using inline computation"
        )
        # Inline fallback computation - compute per-grant then aggregate
        if price_usd is not None and usd_inr_fx is not None:
            price_inr = price_usd * usd_inr_fx

            # Aggregate vested/unvested value and estimated gain per grant
            total_vested_value = ZERO
            total_unvested_value = ZERO
            total_gain = ZERO

            for g in grants:
                g_vested = _Dec(str(g.vested_shares))
                g_unvested = _Dec(str(g.total_shares)) - g_vested
                ep = (
                    _Dec(str(g.exercise_price_usd))
                    if g.exercise_price_usd is not None
                    else ZERO
                )

                total_vested_value += g_vested * price_usd * usd_inr_fx
                total_unvested_value += g_unvested * price_usd * usd_inr_fx

                # Gain = vested * (price - strike) * fx
                gain_per_share = price_usd - ep
                total_gain += g_vested * gain_per_share * usd_inr_fx

            vested_value_inr = total_vested_value
            unvested_value_inr = total_unvested_value
            estimated_gain_inr = total_gain

    # total_grant_value_inr is legacy alias for vested_value_inr only (per contract)
    total_grant_value_inr = vested_value_inr

    # For exercise_price_usd in response, return first non-None strike for display
    exercise_price_usd = None
    for g in grants:
        if g.exercise_price_usd is not None:
            exercise_price_usd = g.exercise_price_usd
            break

    return EsopPinnedWidget(
        symbol=symbol_upper,
        company_name=company_name,
        price_usd=str(price_usd) if price_usd is not None else None,
        price_inr=str(price_inr) if price_inr is not None else None,
        usd_inr_fx=str(usd_inr_fx) if usd_inr_fx is not None else None,
        price_freshness=price_freshness,
        price_as_of=price_as_of,
        fx_as_of=fx_as_of,
        total_shares=str(total_shares),
        vested_shares=str(vested_shares),
        unvested_shares=str(unvested_shares),
        exercise_price_usd=str(exercise_price_usd)
        if exercise_price_usd is not None
        else None,
        total_grant_value_inr=str(total_grant_value_inr)
        if total_grant_value_inr is not None
        else None,
        vested_value_inr=str(vested_value_inr)
        if vested_value_inr is not None
        else None,
        unvested_value_inr=str(unvested_value_inr)
        if unvested_value_inr is not None
        else None,
        estimated_gain_inr=str(estimated_gain_inr)
        if estimated_gain_inr is not None
        else None,
        warnings=warnings,
        last_updated=price_as_of,
    )
