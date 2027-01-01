"""Liabilities / Loans / EMIs API routes (Phase 6).

Endpoints:
- GET    /api/v1/liabilities                  list liabilities
- POST   /api/v1/liabilities                  create a liability
- PATCH  /api/v1/liabilities/{id}             update a liability
- GET    /api/v1/liabilities/summary          payoff progress + EMI outflow (with optional as_of)
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.decimals import Decimal as _Dec
from app.core.errors import AppError
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr
from app.models.identity import User
from app.models.liabilities import Liability
from app.models.market import FxRate
from app.models.portfolio import Portfolio
from app.services.audit import write_audit

ZERO = _Dec("0")
router = APIRouter(
    prefix="/liabilities", tags=["liabilities"], dependencies=[Depends(enforce_csrf)]
)

# ---------------------------------------------------------------------------
# Local request/response schemas
# ---------------------------------------------------------------------------


class LiabilityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    liability_type: str = Field(
        ...,
        description="home_loan | car_loan | personal_loan | education_loan | credit_card | other",
    )
    label: str = Field(..., min_length=1, max_length=200)
    principal_outstanding: DecimalInput = Field(..., gt=0)
    interest_rate_annual: DecimalInput = Field(default=Decimal("0"), ge=0)
    emi_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    emi_day_of_month: int | None = Field(default=None, ge=1, le=31)
    remaining_months: int | None = Field(default=None, ge=1)
    currency: str = Field(default="INR", max_length=3, pattern="^[A-Z]{3}$")
    status: str = Field(default="active", description="active | closed")
    original_principal: DecimalInput | None = Field(default=None, ge=0)


class LiabilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    principal_outstanding: DecimalInput | None = Field(default=None, gt=0)
    interest_rate_annual: DecimalInput | None = Field(default=None, ge=0)
    emi_amount: DecimalInput | None = Field(default=None, ge=0)
    emi_day_of_month: int | None = Field(default=None, ge=1, le=31)
    remaining_months: int | None = Field(default=None, ge=1)
    currency: str | None = Field(default=None, max_length=3, pattern="^[A-Z]{3}$")
    status: str | None = Field(default=None, description="active | closed")
    label: str | None = Field(default=None, min_length=1, max_length=200)
    original_principal: DecimalInput | None = Field(default=None, ge=0)


class AmortizationScheduleRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month_index: int
    opening_balance: DecimalStr
    emi: DecimalStr
    interest: DecimalStr
    principal: DecimalStr
    closing_balance: DecimalStr


class LiabilityAmortizationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monthly_emi: DecimalStr
    feasible: bool
    months_to_payoff: int | None
    total_interest: DecimalStr
    total_payment: DecimalStr
    user_remaining_months: int | None
    remaining_months_mismatch: bool
    warning: str | None
    schedule_preview: list[AmortizationScheduleRow]


class LiabilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    liability_type: str
    label: str
    principal_outstanding: DecimalStr
    interest_rate_annual: DecimalStr
    emi_amount: DecimalStr
    emi_day_of_month: int | None
    remaining_months: int | None
    currency: str
    status: str
    original_principal: OptionalDecimalStr
    created_at: datetime
    updated_at: datetime
    amortization: LiabilityAmortizationOut | None = None


class LiabilitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_liabilities_inr: DecimalStr
    monthly_emi_outflow_inr: DecimalStr
    active_liability_count: int
    debt_to_asset_ratio: OptionalDecimalStr
    as_of: date | None = None
    is_partial: bool = False
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


VALID_LIABILITY_TYPES = {
    "home_loan",
    "car_loan",
    "personal_loan",
    "education_loan",
    "credit_card",
    "other",
}
VALID_STATUSES = {"active", "closed"}


def _validate_liability_payload(
    liability_type: str,
    status: str,
    currency: str,
    emi_day_of_month: int | None,
    interest_rate_annual: Decimal,
    emi_amount: Decimal,
    principal_outstanding: Decimal,
    original_principal: Decimal | None,
) -> list[str]:
    """Validate liability payload. Returns list of warnings."""
    warnings = []

    if liability_type not in VALID_LIABILITY_TYPES:
        raise AppError(
            422, "validation_error", f"Invalid liability_type: {liability_type}"
        )

    if status not in VALID_STATUSES:
        raise AppError(422, "validation_error", f"Invalid status: {status}")

    currency_upper = currency.strip().upper()
    if len(currency_upper) != 3 or not currency_upper.isalpha():
        raise AppError(
            422, "validation_error", "currency must be a 3-letter uppercase code"
        )

    if emi_day_of_month is not None and not (1 <= emi_day_of_month <= 31):
        raise AppError(
            422, "validation_error", "emi_day_of_month must be between 1 and 31"
        )

    if interest_rate_annual < ZERO:
        raise AppError(
            422, "validation_error", "interest_rate_annual must be non-negative"
        )

    if emi_amount < ZERO:
        raise AppError(422, "validation_error", "emi_amount must be non-negative")

    if principal_outstanding <= ZERO:
        raise AppError(
            422, "validation_error", "principal_outstanding must be positive"
        )

    if original_principal is not None:
        if original_principal <= ZERO:
            raise AppError(
                422, "validation_error", "original_principal must be positive"
            )
        if original_principal < principal_outstanding:
            raise AppError(
                422,
                "validation_error",
                "original_principal must be >= principal_outstanding",
            )

    return warnings


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("", response_model=list[LiabilityOut])
def list_liabilities(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LiabilityOut]:
    """List the authenticated user's liabilities with amortization."""
    liabs = list(
        db.scalars(
            select(Liability)
            .where(Liability.user_id == user.id)
            .order_by(Liability.created_at.desc())
        ).all()
    )

    result = []
    for l in liabs:
        liability_out = LiabilityOut.model_validate(l)
        # Compute amortization if applicable
        if l.interest_rate_annual > ZERO and l.emi_amount > ZERO and l.remaining_months:
            try:
                from app.services.amortization import (
                    AmortizationSummary,
                    compute_amortization,
                )

                amort: AmortizationSummary = compute_amortization(
                    principal_outstanding=_Dec(str(l.principal_outstanding)),
                    interest_rate_annual=_Dec(str(l.interest_rate_annual)),
                    emi_amount=_Dec(str(l.emi_amount)),
                    remaining_months=l.remaining_months,
                )
                liability_out.amortization = LiabilityAmortizationOut(
                    monthly_emi=amort.monthly_emi,
                    feasible=amort.feasible,
                    months_to_payoff=amort.months_to_payoff,
                    total_interest=amort.total_interest,
                    total_payment=amort.total_payment,
                    user_remaining_months=amort.user_remaining_months,
                    remaining_months_mismatch=amort.remaining_months_mismatch,
                    warning=amort.warning,
                    schedule_preview=[
                        AmortizationScheduleRow(
                            month_index=row.month_index,
                            opening_balance=row.opening_balance,
                            emi=row.emi,
                            interest=row.interest,
                            principal=row.principal,
                            closing_balance=row.closing_balance,
                        )
                        for row in amort.schedule_preview
                    ],
                )
            except ImportError:
                pass  # Amortization service not yet available
            except Exception:
                pass  # Amortization optional; skip on error
        result.append(liability_out)

    return result


@router.post("", response_model=LiabilityOut, status_code=status.HTTP_201_CREATED)
def create_liability(
    payload: LiabilityCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LiabilityOut:
    """Create a new liability."""
    currency = payload.currency.strip().upper()
    original_principal = payload.original_principal
    if original_principal is None:
        original_principal = payload.principal_outstanding

    warnings = _validate_liability_payload(
        payload.liability_type,
        payload.status,
        currency,
        payload.emi_day_of_month,
        payload.interest_rate_annual,
        payload.emi_amount,
        payload.principal_outstanding,
        original_principal,
    )

    liability = Liability(
        user_id=user.id,
        liability_type=payload.liability_type,
        label=payload.label,
        principal_outstanding=payload.principal_outstanding,
        original_principal=original_principal,
        interest_rate_annual=payload.interest_rate_annual,
        emi_amount=payload.emi_amount,
        emi_day_of_month=payload.emi_day_of_month,
        remaining_months=payload.remaining_months,
        currency=currency,
        status=payload.status,
    )
    db.add(liability)
    db.commit()
    db.refresh(liability)

    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="liability",
        entity_id=liability.id,
        action="liability.created",
        after_state={
            "liability_type": liability.liability_type,
            "label": liability.label,
            "principal_outstanding": str(liability.principal_outstanding),
            "original_principal": str(liability.original_principal)
            if liability.original_principal
            else None,
            "interest_rate_annual": str(liability.interest_rate_annual),
            "emi_amount": str(liability.emi_amount),
            "emi_day_of_month": liability.emi_day_of_month,
            "remaining_months": liability.remaining_months,
            "currency": liability.currency,
            "status": liability.status,
        },
    )
    db.commit()

    liability_out = LiabilityOut.model_validate(liability)
    # Compute amortization
    if (
        liability.interest_rate_annual > ZERO
        and liability.emi_amount > ZERO
        and liability.remaining_months
    ):
        try:
            from app.services.amortization import (
                AmortizationSummary,
                compute_amortization,
            )

            amort: AmortizationSummary = compute_amortization(
                principal_outstanding=_Dec(str(liability.principal_outstanding)),
                interest_rate_annual=_Dec(str(liability.interest_rate_annual)),
                emi_amount=_Dec(str(liability.emi_amount)),
                remaining_months=liability.remaining_months,
            )
            liability_out.amortization = LiabilityAmortizationOut(
                monthly_emi=amort.monthly_emi,
                feasible=amort.feasible,
                months_to_payoff=amort.months_to_payoff,
                total_interest=amort.total_interest,
                total_payment=amort.total_payment,
                user_remaining_months=amort.user_remaining_months,
                remaining_months_mismatch=amort.remaining_months_mismatch,
                warning=amort.warning,
                schedule_preview=[
                    AmortizationScheduleRow(
                        month_index=row.month_index,
                        opening_balance=row.opening_balance,
                        emi=row.emi,
                        interest=row.interest,
                        principal=row.principal,
                        closing_balance=row.closing_balance,
                    )
                    for row in amort.schedule_preview
                ],
            )
        except ImportError:
            pass
        except Exception:
            pass

    return liability_out


@router.patch("/{liability_id}", response_model=LiabilityOut)
def update_liability(
    liability_id: UUID = Path(...),
    payload: LiabilityUpdate = ...,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LiabilityOut:
    """Update a liability."""
    liability = db.scalar(
        select(Liability).where(
            Liability.id == liability_id, Liability.user_id == user.id
        )
    )
    if liability is None:
        raise AppError(404, "not_found", "Liability not found")

    before_state = {
        "liability_type": liability.liability_type,
        "label": liability.label,
        "principal_outstanding": str(liability.principal_outstanding),
        "original_principal": str(liability.original_principal)
        if liability.original_principal
        else None,
        "interest_rate_annual": str(liability.interest_rate_annual),
        "emi_amount": str(liability.emi_amount),
        "emi_day_of_month": liability.emi_day_of_month,
        "remaining_months": liability.remaining_months,
        "currency": liability.currency,
        "status": liability.status,
    }

    update_data = payload.model_dump(exclude_unset=True)

    new_liability_type = update_data.get("liability_type", liability.liability_type)
    new_status = update_data.get("status", liability.status)
    new_currency = update_data.get("currency", liability.currency).strip().upper()
    new_emi_day = update_data.get("emi_day_of_month", liability.emi_day_of_month)
    new_interest_rate = update_data.get(
        "interest_rate_annual", liability.interest_rate_annual
    )
    new_emi_amount = update_data.get("emi_amount", liability.emi_amount)
    new_principal = update_data.get(
        "principal_outstanding", liability.principal_outstanding
    )
    new_original_principal = update_data.get(
        "original_principal", liability.original_principal
    )

    if new_original_principal is None and "principal_outstanding" in update_data:
        new_original_principal = new_principal

    _validate_liability_payload(
        new_liability_type,
        new_status,
        new_currency,
        new_emi_day,
        new_interest_rate,
        new_emi_amount,
        new_principal,
        new_original_principal,
    )

    for field, value in update_data.items():
        if field == "currency":
            value = value.strip().upper()
        setattr(liability, field, value)

    db.commit()
    db.refresh(liability)

    after_state = {
        "liability_type": liability.liability_type,
        "label": liability.label,
        "principal_outstanding": str(liability.principal_outstanding),
        "original_principal": str(liability.original_principal)
        if liability.original_principal
        else None,
        "interest_rate_annual": str(liability.interest_rate_annual),
        "emi_amount": str(liability.emi_amount),
        "emi_day_of_month": liability.emi_day_of_month,
        "remaining_months": liability.remaining_months,
        "currency": liability.currency,
        "status": liability.status,
    }
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="liability",
        entity_id=liability.id,
        action="liability.updated",
        before_state=before_state,
        after_state=after_state,
    )
    db.commit()

    liability_out = LiabilityOut.model_validate(liability)
    if (
        liability.interest_rate_annual > ZERO
        and liability.emi_amount > ZERO
        and liability.remaining_months
    ):
        try:
            from app.services.amortization import (
                AmortizationSummary,
                compute_amortization,
            )

            amort: AmortizationSummary = compute_amortization(
                principal_outstanding=_Dec(str(liability.principal_outstanding)),
                interest_rate_annual=_Dec(str(liability.interest_rate_annual)),
                emi_amount=_Dec(str(liability.emi_amount)),
                remaining_months=liability.remaining_months,
            )
            liability_out.amortization = LiabilityAmortizationOut(
                monthly_emi=amort.monthly_emi,
                feasible=amort.feasible,
                months_to_payoff=amort.months_to_payoff,
                total_interest=amort.total_interest,
                total_payment=amort.total_payment,
                user_remaining_months=amort.user_remaining_months,
                remaining_months_mismatch=amort.remaining_months_mismatch,
                warning=amort.warning,
                schedule_preview=[
                    AmortizationScheduleRow(
                        month_index=row.month_index,
                        opening_balance=row.opening_balance,
                        emi=row.emi,
                        interest=row.interest,
                        principal=row.principal,
                        closing_balance=row.closing_balance,
                    )
                    for row in amort.schedule_preview
                ],
            )
        except ImportError:
            pass
        except Exception:
            pass

    return liability_out


@router.get("/summary", response_model=LiabilitySummary)
def get_liability_summary(
    as_of: date | None = Query(
        default=None, description="Cutoff date for FX conversion (default: today)"
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LiabilitySummary:
    """Return payoff progress and monthly EMI outflow summary with FX conversion.

    Converts active liabilities to INR via stored FxRate <= cutoff only.
    Missing FX excludes item, adds warning and is_partial=true.
    """
    from datetime import datetime as _dt, timezone

    as_of = as_of or _dt.now(timezone.utc).date()
    warnings: list[str] = []
    is_partial = False

    liabs = list(
        db.scalars(
            select(Liability).where(
                Liability.user_id == user.id,
                Liability.status == "active",
            )
        ).all()
    )

    total_liabilities_inr = ZERO
    monthly_emi_inr = ZERO
    active_count = 0

    for l in liabs:
        liability_currency = l.currency or "INR"
        principal = _Dec(str(l.principal_outstanding))
        emi = _Dec(str(l.emi_amount)) if l.emi_amount is not None else ZERO

        if liability_currency != "INR":
            fx_rate = db.scalar(
                select(FxRate.rate)
                .where(
                    FxRate.base_currency == liability_currency,
                    FxRate.quote_currency == "INR",
                    FxRate.as_of <= as_of,
                )
                .order_by(FxRate.as_of.desc())
            )
            if fx_rate is None:
                warnings.append(
                    f"No FX rate for {liability_currency}/INR on or before {as_of}; "
                    f"liability '{l.label}' excluded from INR totals"
                )
                is_partial = True
                continue
            principal = principal * fx_rate
            emi = emi * fx_rate

        total_liabilities_inr += principal
        monthly_emi_inr += emi
        active_count += 1

    # Debt-to-asset ratio from compute_net_worth if available
    debt_to_asset_ratio: Decimal | None = None
    try:
        from app.services.net_worth import NetWorthSummary, compute_net_worth
        from app.core.config import get_settings

        settings = get_settings()
        net_worth: NetWorthSummary = compute_net_worth(db, settings, user, as_of=as_of)
        if net_worth.total_assets_inr > ZERO:
            debt_to_asset_ratio = (
                total_liabilities_inr / net_worth.total_assets_inr
            ) * Decimal("100")
    except (ImportError, SyntaxError):
        # net_worth service not yet available or has syntax errors - try valuation fallback
        try:
            from app.services.valuation import compute_valuation
            from app.core.config import get_settings

            settings = get_settings()
            val = compute_valuation(db, settings, user, valuation_date=as_of)
            if val.total_inr:
                total_assets_inr = _Dec(str(val.total_inr))
                if total_assets_inr > ZERO:
                    debt_to_asset_ratio = (
                        total_liabilities_inr / total_assets_inr
                    ) * Decimal("100")
        except Exception:
            # Valuation service unavailable or error - leave ratio as None
            pass

    return LiabilitySummary(
        total_liabilities_inr=total_liabilities_inr,
        monthly_emi_outflow_inr=monthly_emi_inr,
        active_liability_count=active_count,
        debt_to_asset_ratio=debt_to_asset_ratio,
        as_of=as_of,
        is_partial=is_partial,
        warnings=warnings,
    )
