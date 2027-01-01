"""Automated Recurring Engine API routes (Phase 6).

Endpoints:
- GET    /api/v1/recurring           list recurring rules
- POST   /api/v1/recurring           create a recurring rule
- PATCH  /api/v1/recurring/{id}      pause/resume/edit a rule
- POST   /api/v1/recurring/run-due   catch-up execute all due occurrences (idempotent)
- GET    /api/v1/recurring/executions   list execution history (optional rule_id filter)
- GET    /api/v1/recurring/summary   server-computed commitment totals by currency

Catch-up execution is idempotent via a unique (rule_id, due_date) constraint:
running it multiple times produces zero duplicate executions.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.decimals import Decimal as _Dec, quantize_for_storage
from app.core.errors import AppError
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr
from app.models.identity import User
from app.models.recurring import RecurringExecution, RecurringRule
from app.models.market import Price
from app.models.ledger import Transaction
from app.models.portfolio import Account
from app.services.audit import write_audit

ZERO = _Dec("0")
router = APIRouter(
    prefix="/recurring", tags=["recurring"], dependencies=[Depends(enforce_csrf)]
)

# ---------------------------------------------------------------------------
# Local request/response schemas
# ---------------------------------------------------------------------------


VALID_KINDS = {"sip", "recurring_deposit", "subscription", "daily_investment"}
VALID_FREQUENCIES = {"daily", "weekly", "monthly", "quarterly", "yearly"}
VALID_STATUSES = {"active", "paused", "completed"}
INVESTMENT_KINDS = {"sip", "recurring_deposit", "daily_investment"}


class RecurringRuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(
        ...,
        description="sip | recurring_deposit | subscription | daily_investment",
    )
    frequency: str = Field(
        ...,
        description="daily | weekly | monthly | quarterly | yearly",
    )
    amount: DecimalInput = Field(..., gt=0, description="Recurring amount")
    currency: str = Field(default="INR", max_length=3, pattern="^[A-Z]{3}$")
    start_date: date
    end_date: date | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    next_run_date: date
    instrument_id: UUID | None = None
    symbol: str | None = Field(default=None, max_length=40)
    account_id: UUID | None = None
    label: str = Field(..., min_length=1, max_length=200)
    note: str | None = None


class RecurringRuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: DecimalInput | None = Field(default=None, gt=0)
    currency: str | None = Field(default=None, max_length=3, pattern="^[A-Z]{3}$")
    end_date: date | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    next_run_date: date | None = None
    status: str | None = Field(default=None, description="active | paused | completed")
    label: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = None


class RecurringRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    kind: str
    frequency: str
    amount: DecimalStr
    currency: str
    start_date: date
    end_date: date | None
    day_of_month: int | None
    next_run_date: date
    status: str
    instrument_id: UUID | None
    symbol: str | None
    account_id: UUID | None
    label: str
    note: str | None
    created_at: datetime
    updated_at: datetime


class RecurringExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rule_id: UUID
    due_date: date
    amount: DecimalStr
    currency: str
    status: str
    transaction_id: UUID | None
    manual_valuation_id: UUID | None
    created_at: datetime


class RunDueResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executed: int
    skipped_duplicates: int
    executions: list[RecurringExecutionOut]


class RecurringSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str
    monthly_equivalent: DecimalStr
    annualized_equivalent: DecimalStr
    rule_count: int


class RecurringSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RecurringSummaryItem]
    is_estimate: bool = True
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _validate_rule_payload(
    kind: str,
    frequency: str,
    amount: Decimal,
    currency: str,
    start_date: date,
    end_date: date | None,
    day_of_month: int | None,
    next_run_date: date,
    instrument_id: UUID | None,
    symbol: str | None,
    account_id: UUID | None,
    user_id: UUID,
    db: Session,
) -> list[str]:
    """Validate recurring rule payload. Returns list of warnings."""
    warnings = []

    if kind not in VALID_KINDS:
        raise AppError(422, "validation_error", f"Invalid kind: {kind}")

    if frequency not in VALID_FREQUENCIES:
        raise AppError(422, "validation_error", f"Invalid frequency: {frequency}")

    # Kind/frequency compatibility
    if kind == "daily_investment" and frequency != "daily":
        raise AppError(
            422, "validation_error", "daily_investment kind requires daily frequency"
        )
    if kind in ("sip", "recurring_deposit") and frequency not in (
        "monthly",
        "quarterly",
    ):
        warnings.append(f"{kind} typically uses monthly or quarterly frequency")

    # Currency: 3-letter uppercase
    currency_upper = currency.strip().upper()
    if len(currency_upper) != 3 or not currency_upper.isalpha():
        raise AppError(
            422, "validation_error", "currency must be a 3-letter uppercase code"
        )

    if amount <= ZERO:
        raise AppError(422, "validation_error", "amount must be positive")

    if end_date is not None and end_date < start_date:
        raise AppError(422, "validation_error", "end_date must be >= start_date")

    if day_of_month is not None and not (1 <= day_of_month <= 31):
        raise AppError(422, "validation_error", "day_of_month must be between 1 and 31")

    if next_run_date < start_date:
        raise AppError(422, "validation_error", "next_run_date must be >= start_date")

    if end_date is not None and next_run_date > end_date:
        raise AppError(422, "validation_error", "next_run_date must be <= end_date")

    # Validate account ownership
    if account_id is not None:
        account = db.get(Account, account_id)
        if account is None or account.user_id != user_id:
            raise AppError(
                422, "validation_error", "account_id must belong to current user"
            )
        if account.currency != currency_upper:
            warnings.append(
                f"Account currency ({account.currency}) differs from rule currency ({currency_upper})"
            )

    # Validate instrument exists and is accessible
    if instrument_id is not None:
        from app.models.market import MarketInstrument

        instrument = db.get(MarketInstrument, instrument_id)
        if instrument is None:
            raise AppError(422, "validation_error", "instrument_id does not exist")

    # If both instrument_id and symbol provided, they should match
    if instrument_id is not None and symbol is not None:
        from app.models.market import MarketInstrument

        instrument = db.get(MarketInstrument, instrument_id)
        if instrument and instrument.symbol != symbol.strip().upper():
            warnings.append("symbol does not match instrument_id")

    return warnings


# ---------------------------------------------------------------------------
# Date stepping helpers (anchor-based)
# ---------------------------------------------------------------------------


def _add_months_preserving_anchor(d: date, months: int, anchor_day: int | None) -> date:
    """Add months to a date, preserving the anchor day if possible.

    E.g., Jan 31 + 1 month -> Feb 28 (or 29), + 2 months -> Mar 31.
    Uses anchor_day if provided, otherwise uses the original day.
    """
    if anchor_day is not None:
        target_day = anchor_day
    else:
        target_day = d.day

    year = d.year + (d.month - 1 + months) // 12
    month = (d.month - 1 + months) % 12 + 1

    # Get last day of target month
    last_day = calendar.monthrange(year, month)[1]
    day = min(target_day, last_day)

    return date(year, month, day)


def _advance_next_run_anchor(
    current: date, frequency: str, anchor_day: int | None
) -> date:
    """Compute the next run date after `current` for the given frequency, preserving anchor."""
    if frequency == "daily":
        return current + timedelta(days=1)
    if frequency == "weekly":
        return current + timedelta(weeks=1)
    if frequency == "monthly":
        return _add_months_preserving_anchor(current, 1, anchor_day)
    if frequency == "quarterly":
        return _add_months_preserving_anchor(current, 3, anchor_day)
    if frequency == "yearly":
        return _add_months_preserving_anchor(current, 12, anchor_day)
    return current + timedelta(days=1)


def _due_dates_between_anchor(
    start: date, end: date, frequency: str, anchor_day: int | None
) -> list[date]:
    """All due dates from `start` (inclusive) to `end` (inclusive), preserving anchor."""
    dates: list[date] = []
    current = start
    while current <= end:
        dates.append(current)
        current = _advance_next_run_anchor(current, frequency, anchor_day)
    return dates


# ---------------------------------------------------------------------------
# Materialization helper
# ---------------------------------------------------------------------------


def _materialize_execution(
    db: Session,
    rule: RecurringRule,
    due_date: date,
    user_id: UUID,
    execution: RecurringExecution | None = None,
) -> tuple[RecurringExecution, str | None]:
    """
    Attempt to materialize a recurring execution as a posted Transaction.

    If `execution` is provided, updates it in place. Otherwise creates a new one.
    Returns (execution, warning_message).
    Status 'executed' if Transaction created, 'tracked' otherwise.
    """
    # Only investment kinds can materialize
    if rule.kind not in INVESTMENT_KINDS:
        if execution is None:
            execution = RecurringExecution(
                rule_id=rule.id,
                due_date=due_date,
                amount=rule.amount,
                currency=rule.currency,
                status="tracked",
            )
            db.add(execution)
        else:
            execution.status = "tracked"
        db.flush()
        return execution, f"Rule kind '{rule.kind}' does not create transactions"

    # Require account_id
    if rule.account_id is None:
        if execution is None:
            execution = RecurringExecution(
                rule_id=rule.id,
                due_date=due_date,
                amount=rule.amount,
                currency=rule.currency,
                status="tracked",
            )
            db.add(execution)
        else:
            execution.status = "tracked"
        db.flush()
        return execution, "No account_id specified; occurrence tracked only"

    # Verify account ownership and currency match
    account = db.get(Account, rule.account_id)
    if account is None or account.user_id != user_id:
        if execution is None:
            execution = RecurringExecution(
                rule_id=rule.id,
                due_date=due_date,
                amount=rule.amount,
                currency=rule.currency,
                status="tracked",
            )
            db.add(execution)
        else:
            execution.status = "tracked"
        db.flush()
        return execution, "Account not found or not owned by user"

    if account.currency != rule.currency:
        if execution is None:
            execution = RecurringExecution(
                rule_id=rule.id,
                due_date=due_date,
                amount=rule.amount,
                currency=rule.currency,
                status="tracked",
            )
            db.add(execution)
        else:
            execution.status = "tracked"
        db.flush()
        return (
            execution,
            f"Account currency ({account.currency}) != rule currency ({rule.currency})",
        )

    # Resolve instrument
    instrument_id = rule.instrument_id
    if instrument_id is None and rule.symbol:
        # Try to find instrument by symbol
        from app.models.market import MarketInstrument

        instrument = db.scalar(
            select(MarketInstrument).where(
                MarketInstrument.symbol == rule.symbol.strip().upper()
            )
        )
        if instrument:
            instrument_id = instrument.id

    if instrument_id is None:
        if execution is None:
            execution = RecurringExecution(
                rule_id=rule.id,
                due_date=due_date,
                amount=rule.amount,
                currency=rule.currency,
                status="tracked",
            )
            db.add(execution)
        else:
            execution.status = "tracked"
        db.flush()
        return (
            execution,
            "No instrument_id or resolvable symbol; occurrence tracked only",
        )

    # Get latest price <= due_date
    price_row = db.scalar(
        select(Price)
        .where(
            Price.instrument_id == instrument_id,
            Price.price_date <= due_date,
        )
        .order_by(Price.price_date.desc())
    )

    if (
        price_row is None
        or price_row.close_price is None
        or price_row.close_price <= ZERO
    ):
        if execution is None:
            execution = RecurringExecution(
                rule_id=rule.id,
                due_date=due_date,
                amount=rule.amount,
                currency=rule.currency,
                status="tracked",
            )
            db.add(execution)
        else:
            execution.status = "tracked"
        db.flush()
        return (
            execution,
            f"No valid price for instrument on or before {due_date}; occurrence tracked only",
        )

    price = price_row.close_price

    # Compute quantity = amount / price (exact Decimal)
    quantity = quantize_for_storage(rule.amount / price)

    # Create posted Transaction
    transaction = Transaction(
        user_id=user_id,
        account_id=rule.account_id,
        instrument_id=instrument_id,
        transaction_type="buy",
        trade_date=due_date,
        quantity=quantity,
        unit_price=price,
        gross_amount=rule.amount,
        fees_amount=ZERO,
        taxes_amount=ZERO,
        currency=rule.currency,
        status="posted",
        source="recurring_engine",
        provenance={"rule_id": str(rule.id), "due_date": due_date.isoformat()},
    )
    db.add(transaction)
    db.flush()

    if execution is None:
        execution = RecurringExecution(
            rule_id=rule.id,
            due_date=due_date,
            amount=rule.amount,
            currency=rule.currency,
            status="executed",
            transaction_id=transaction.id,
        )
        db.add(execution)
    else:
        execution.status = "executed"
        execution.transaction_id = transaction.id

    db.flush()

    return execution, None


# ---------------------------------------------------------------------------
# Endpoints (order matters: /summary and /executions before /{rule_id})
# ---------------------------------------------------------------------------


@router.get("/summary", response_model=RecurringSummary)
def get_recurring_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecurringSummary:
    """Server-computed recurring commitment totals, grouped by currency.

    Monthly equivalents: daily*365/12, weekly*52/12, monthly*1, quarterly/3, yearly/12.
    No FX conversion. All fields strings where Decimal.
    """
    rules = list(
        db.scalars(
            select(RecurringRule).where(
                RecurringRule.user_id == user.id,
                RecurringRule.status == "active",
            )
        ).all()
    )

    # Group by currency
    currency_totals: dict[str, Decimal] = {}
    currency_counts: dict[str, int] = {}

    for rule in rules:
        currency = rule.currency
        amount = _Dec(str(rule.amount))
        frequency = rule.frequency

        # Compute monthly equivalent
        if frequency == "daily":
            monthly = amount * _Dec("365") / _Dec("12")
        elif frequency == "weekly":
            monthly = amount * _Dec("52") / _Dec("12")
        elif frequency == "monthly":
            monthly = amount
        elif frequency == "quarterly":
            monthly = amount / _Dec("3")
        elif frequency == "yearly":
            monthly = amount / _Dec("12")
        else:
            monthly = amount

        monthly = quantize_for_storage(monthly)
        currency_totals[currency] = currency_totals.get(currency, ZERO) + monthly
        currency_counts[currency] = currency_counts.get(currency, 0) + 1

    items = [
        RecurringSummaryItem(
            currency=currency,
            monthly_equivalent=total,
            annualized_equivalent=quantize_for_storage(total * _Dec("12")),
            rule_count=currency_counts[currency],
        )
        for currency, total in sorted(currency_totals.items())
    ]

    return RecurringSummary(items=items, is_estimate=True, warnings=[])


@router.get("/executions", response_model=list[RecurringExecutionOut])
def list_recurring_executions(
    rule_id: UUID | None = Query(default=None, description="Optional rule filter"),
    limit: int = Query(
        default=200, ge=1, le=200, description="Max executions to return"
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecurringExecutionOut]:
    """List execution history for current user's rules (newest due_date first)."""
    # Verify rule ownership if rule_id provided
    if rule_id is not None:
        rule = db.scalar(
            select(RecurringRule).where(
                RecurringRule.id == rule_id, RecurringRule.user_id == user.id
            )
        )
        if rule is None:
            raise AppError(404, "not_found", "Recurring rule not found")

        executions = list(
            db.scalars(
                select(RecurringExecution)
                .where(RecurringExecution.rule_id == rule_id)
                .order_by(RecurringExecution.due_date.desc())
                .limit(limit)
            ).all()
        )
    else:
        # Get all executions for user's rules
        user_rule_ids = [
            r.id
            for r in db.scalars(
                select(RecurringRule.id).where(RecurringRule.user_id == user.id)
            ).all()
        ]
        if not user_rule_ids:
            return []

        executions = list(
            db.scalars(
                select(RecurringExecution)
                .where(RecurringExecution.rule_id.in_(user_rule_ids))
                .order_by(RecurringExecution.due_date.desc())
                .limit(limit)
            ).all()
        )

    return [RecurringExecutionOut.model_validate(e) for e in executions]


@router.get("", response_model=list[RecurringRuleOut])
def list_recurring_rules(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecurringRuleOut]:
    """List the authenticated user's recurring rules."""
    rules = list(
        db.scalars(
            select(RecurringRule)
            .where(RecurringRule.user_id == user.id)
            .order_by(RecurringRule.created_at.desc())
        ).all()
    )
    return [RecurringRuleOut.model_validate(r) for r in rules]


@router.post("", response_model=RecurringRuleOut, status_code=status.HTTP_201_CREATED)
def create_recurring_rule(
    payload: RecurringRuleCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecurringRuleOut:
    """Create a new recurring rule."""
    currency = payload.currency.strip().upper()

    warnings = _validate_rule_payload(
        payload.kind,
        payload.frequency,
        payload.amount,
        currency,
        payload.start_date,
        payload.end_date,
        payload.day_of_month,
        payload.next_run_date,
        payload.instrument_id,
        payload.symbol,
        payload.account_id,
        user.id,
        db,
    )

    rule = RecurringRule(
        user_id=user.id,
        kind=payload.kind,
        frequency=payload.frequency,
        amount=payload.amount,
        currency=currency,
        start_date=payload.start_date,
        end_date=payload.end_date,
        day_of_month=payload.day_of_month,
        next_run_date=payload.next_run_date,
        instrument_id=payload.instrument_id,
        symbol=payload.symbol.strip().upper() if payload.symbol else None,
        account_id=payload.account_id,
        label=payload.label,
        note=payload.note,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)

    # Audit
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="recurring_rule",
        entity_id=rule.id,
        action="recurring_rule.created",
        after_state={
            "kind": rule.kind,
            "frequency": rule.frequency,
            "amount": str(rule.amount),
            "currency": rule.currency,
            "start_date": rule.start_date.isoformat(),
            "end_date": rule.end_date.isoformat() if rule.end_date else None,
            "day_of_month": rule.day_of_month,
            "next_run_date": rule.next_run_date.isoformat(),
            "instrument_id": str(rule.instrument_id) if rule.instrument_id else None,
            "symbol": rule.symbol,
            "account_id": str(rule.account_id) if rule.account_id else None,
            "label": rule.label,
            "status": rule.status,
        },
    )
    db.commit()

    return RecurringRuleOut.model_validate(rule)


@router.patch("/{rule_id}", response_model=RecurringRuleOut)
def update_recurring_rule(
    rule_id: UUID = Path(...),
    payload: RecurringRuleUpdate = ...,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecurringRuleOut:
    """Pause/resume/edit a recurring rule."""
    rule = db.scalar(
        select(RecurringRule).where(
            RecurringRule.id == rule_id, RecurringRule.user_id == user.id
        )
    )
    if rule is None:
        raise AppError(404, "not_found", "Recurring rule not found")

    # Capture before state for audit
    before_state = {
        "kind": rule.kind,
        "frequency": rule.frequency,
        "amount": str(rule.amount),
        "currency": rule.currency,
        "start_date": rule.start_date.isoformat(),
        "end_date": rule.end_date.isoformat() if rule.end_date else None,
        "day_of_month": rule.day_of_month,
        "next_run_date": rule.next_run_date.isoformat(),
        "status": rule.status,
        "label": rule.label,
        "note": rule.note,
    }

    update_data = payload.model_dump(exclude_unset=True)

    # Validate effective merged values
    new_kind = update_data.get("kind", rule.kind)
    new_frequency = update_data.get("frequency", rule.frequency)
    new_amount = update_data.get("amount", rule.amount)
    new_currency = update_data.get("currency", rule.currency).strip().upper()
    new_end_date = update_data.get("end_date", rule.end_date)
    new_day_of_month = update_data.get("day_of_month", rule.day_of_month)
    new_next_run = update_data.get("next_run_date", rule.next_run_date)
    new_status = update_data.get("status", rule.status)

    if new_status and new_status not in VALID_STATUSES:
        raise AppError(422, "validation_error", f"Invalid status: {new_status}")

    _validate_rule_payload(
        new_kind,
        new_frequency,
        new_amount,
        new_currency,
        rule.start_date,
        new_end_date,
        new_day_of_month,
        new_next_run,
        rule.instrument_id,
        rule.symbol,
        rule.account_id,
        user.id,
        db,
    )

    for field, value in update_data.items():
        if field == "currency":
            value = value.strip().upper()
        if field == "symbol" and value:
            value = value.strip().upper()
        setattr(rule, field, value)

    db.commit()
    db.refresh(rule)

    # Audit
    after_state = {
        "kind": rule.kind,
        "frequency": rule.frequency,
        "amount": str(rule.amount),
        "currency": rule.currency,
        "start_date": rule.start_date.isoformat(),
        "end_date": rule.end_date.isoformat() if rule.end_date else None,
        "day_of_month": rule.day_of_month,
        "next_run_date": rule.next_run_date.isoformat(),
        "status": rule.status,
        "label": rule.label,
        "note": rule.note,
    }
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="recurring_rule",
        entity_id=rule.id,
        action="recurring_rule.updated",
        before_state=before_state,
        after_state=after_state,
    )
    db.commit()

    return RecurringRuleOut.model_validate(rule)


@router.post("/run-due", response_model=RunDueResponse)
def run_due_recurring(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunDueResponse:
    """Catch-up execute every due occurrence for active rules.

    Idempotent: uses PostgreSQL INSERT ... ON CONFLICT (rule_id, due_date) DO NOTHING
    to prevent duplicates. Returns the number of newly executed and skipped
    (already-existing) occurrences.
    """
    from datetime import datetime as _dt

    today = _dt.now(timezone.utc).date()

    # Lock active rules for this user to prevent concurrent run-due races
    rules = list(
        db.scalars(
            select(RecurringRule)
            .where(
                RecurringRule.user_id == user.id,
                RecurringRule.status == "active",
            )
            .with_for_update()
        ).all()
    )

    executed_count = 0
    skipped_count = 0
    created_executions: list[RecurringExecution] = []
    warnings: list[str] = []

    for rule in rules:
        if rule.end_date is not None and rule.end_date < rule.next_run_date:
            continue
        if rule.next_run_date > today:
            continue

        # Generate due dates using anchor-based stepping
        due_dates = _due_dates_between_anchor(
            rule.next_run_date, today, rule.frequency, rule.day_of_month
        )

        # Respect end_date
        if rule.end_date is not None:
            due_dates = [d for d in due_dates if d <= rule.end_date]

        for due_date in due_dates:
            # Idempotent insert using raw SQL with ON CONFLICT DO NOTHING
            # This ensures the ON CONFLICT clause is properly generated
            insert_sql = text("""
                INSERT INTO recurring_executions (id, rule_id, due_date, amount, currency, status, transaction_id, manual_valuation_id)
                VALUES (gen_random_uuid(), :rule_id, :due_date, :amount, :currency, :status, NULL, NULL)
                ON CONFLICT (rule_id, due_date) DO NOTHING
                RETURNING id
            """)
            result = db.execute(
                insert_sql,
                {
                    "rule_id": rule.id,
                    "due_date": due_date,
                    "amount": rule.amount,
                    "currency": rule.currency,
                    "status": "executed",
                },
            )
            inserted_id = result.scalar()

            if inserted_id is None:
                skipped_count += 1
                continue

            # Get the newly inserted execution
            execution = db.get(RecurringExecution, inserted_id)

            # Attempt materialization
            if rule.kind in INVESTMENT_KINDS:
                execution, warn = _materialize_execution(
                    db, rule, due_date, user.id, execution
                )
                if warn:
                    warnings.append(f"Rule {rule.id} due {due_date}: {warn}")
            else:
                execution.status = "tracked"

            db.flush()
            created_executions.append(execution)
            executed_count += 1

        # Advance next_run_date past the last due date processed
        if due_dates:
            last_due = due_dates[-1]
            rule.next_run_date = _advance_next_run_anchor(
                last_due, rule.frequency, rule.day_of_month
            )
            # If past end_date, mark completed
            if rule.end_date is not None and rule.next_run_date > rule.end_date:
                rule.status = "completed"

    db.commit()

    # Refresh executions for response
    for execution in created_executions:
        db.refresh(execution)

    # Audit run-due
    if executed_count > 0 or skipped_count > 0:
        write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="recurring_rule",
            entity_id=user.id,  # batch operation
            action="recurring.run_due",
            after_state={
                "executed": executed_count,
                "skipped_duplicates": skipped_count,
                "rules_processed": len(rules),
            },
        )
        db.commit()

    return RunDueResponse(
        executed=executed_count,
        skipped_duplicates=skipped_count,
        executions=[
            RecurringExecutionOut.model_validate(e) for e in created_executions
        ],
    )


@router.get("/{rule_id}/executions", response_model=list[RecurringExecutionOut])
def list_recurring_executions_by_rule(
    rule_id: UUID = Path(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecurringExecutionOut]:
    """List execution history for a recurring rule."""
    # Verify ownership
    rule = db.scalar(
        select(RecurringRule).where(
            RecurringRule.id == rule_id, RecurringRule.user_id == user.id
        )
    )
    if rule is None:
        raise AppError(404, "not_found", "Recurring rule not found")

    executions = list(
        db.scalars(
            select(RecurringExecution)
            .where(RecurringExecution.rule_id == rule_id)
            .order_by(RecurringExecution.due_date.desc())
        ).all()
    )
    return [RecurringExecutionOut.model_validate(e) for e in executions]
