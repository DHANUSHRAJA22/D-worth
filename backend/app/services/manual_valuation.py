"""Manual valuation service (D-008/D-009, T9).

Manual valuations are only accepted for accounts with ``entry_mode='manual'``.
Corrections supersede the previous row inside one transaction with an audit
record; rows are never edited in place or deleted.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.decimals import validate_numeric
from app.core.errors import AppError
from app.models.identity import User
from app.models.market import ManualValuation
from app.models.portfolio import Account, Instrument
from app.schemas.manual import ManualValuationCreate, ManualValuationSupersede
from app.services.audit import write_audit
from app.services.portfolio import MANUAL_INSTRUMENT_ASSET_CLASSES

# Normalized valuation states are strings inside JSONB-safe dicts.
def _state(row: ManualValuation) -> dict:
    return {
        "account_id": row.account_id,
        "instrument_id": row.instrument_id,
        "valuation_date": row.valuation_date,
        "value_amount": row.value_amount,
        "currency": row.currency,
        "quantity": row.quantity,
        "quantity_unit": row.quantity_unit,
        "source_kind": row.source_kind,
        "freshness": row.freshness,
        "status": row.status,
        "supersedes_id": row.supersedes_id,
    }


def _get_owned_valuation(db: Session, user: User, valuation_id: uuid.UUID) -> ManualValuation:
    row = db.scalar(
        select(ManualValuation).where(
            ManualValuation.id == valuation_id, ManualValuation.user_id == user.id
        )
    )
    if row is None:
        raise AppError(404, "not_found", "Manual valuation not found")
    return row


def _validate_manual_account(db: Session, user: User, account_id: uuid.UUID) -> Account:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise AppError(404, "not_found", "Account not found")
    if account.entry_mode != "manual":
        raise AppError(
            422,
            "invalid_account_entry_mode",
            "Manual valuations are only allowed for manual-entry accounts",
        )
    if not account.is_active:
        raise AppError(422, "account_inactive", "Account is inactive")
    return account


def _validate_manual_instrument(db: Session, instrument_id: uuid.UUID | None) -> None:
    if instrument_id is None:
        return
    instrument = db.get(Instrument, instrument_id)
    if instrument is None:
        raise AppError(404, "not_found", "Instrument not found")
    if instrument.asset_class not in MANUAL_INSTRUMENT_ASSET_CLASSES:
        raise AppError(
            422,
            "invalid_instrument",
            "Manual valuations cannot reference market-security instruments",
        )


def _normalize_inputs(
    value_amount: Decimal,
    currency: str,
    quantity: Decimal | None,
    quantity_unit: str | None,
) -> tuple[Decimal, Decimal | None]:
    try:
        amount = validate_numeric(value_amount, "money", field="value_amount")
    except (ValueError, TypeError) as exc:
        raise AppError(
            422,
            "validation_error",
            str(exc),
            details=[{"field": "value_amount", "message": str(exc)}],
        ) from exc
    if amount < 0:
        raise AppError(422, "validation_error", "value_amount must be non-negative")
    qty: Decimal | None = None
    if quantity is not None:
        try:
            qty = validate_numeric(quantity, "quantity", field="quantity")
        except (ValueError, TypeError) as exc:
            raise AppError(
                422,
                "validation_error",
                str(exc),
                details=[{"field": "quantity", "message": str(exc)}],
            ) from exc
        if qty < 0:
            raise AppError(422, "validation_error", "quantity must be non-negative")
    if qty is not None and not quantity_unit:
        raise AppError(
            422,
            "validation_error",
            "quantity_unit is required when quantity is provided",
            details=[{"field": "quantity_unit", "message": "Required when quantity is provided"}],
        )
    if qty is None and quantity_unit:
        raise AppError(
            422,
            "validation_error",
            "quantity_unit requires quantity",
            details=[{"field": "quantity", "message": "Required when quantity_unit is provided"}],
        )
    return amount, qty


def _active_duplicate(
    db: Session,
    *,
    account_id: uuid.UUID,
    instrument_id: uuid.UUID | None,
    valuation_date,
    exclude_id: uuid.UUID | None = None,
) -> ManualValuation | None:
    stmt = select(ManualValuation).where(
        ManualValuation.account_id == account_id,
        ManualValuation.valuation_date == valuation_date,
        ManualValuation.status == "active",
    )
    if instrument_id is None:
        stmt = stmt.where(ManualValuation.instrument_id.is_(None))
    else:
        stmt = stmt.where(ManualValuation.instrument_id == instrument_id)
    if exclude_id is not None:
        stmt = stmt.where(ManualValuation.id != exclude_id)
    return db.scalar(stmt)


def list_manual_valuations(
    db: Session,
    user: User,
    *,
    account_id: uuid.UUID | None = None,
    status_filter: str = "active",
    limit: int = 50,
    offset: int = 0,
) -> list[ManualValuation]:
    stmt = select(ManualValuation).where(ManualValuation.user_id == user.id)
    if account_id is not None:
        stmt = stmt.where(ManualValuation.account_id == account_id)
    if status_filter in ("active", "superseded"):
        stmt = stmt.where(ManualValuation.status == status_filter)
    stmt = (
        stmt.order_by(ManualValuation.valuation_date.desc(), ManualValuation.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())


def get_manual_valuation(db: Session, user: User, valuation_id: uuid.UUID) -> ManualValuation:
    return _get_owned_valuation(db, user, valuation_id)


def create_manual_valuation(
    db: Session, user: User, data: ManualValuationCreate
) -> ManualValuation:
    account = _validate_manual_account(db, user, data.account_id)
    _validate_manual_instrument(db, data.instrument_id)
    amount, qty = _normalize_inputs(
        data.value_amount, data.currency, data.quantity, data.quantity_unit
    )
    duplicate = _active_duplicate(
        db,
        account_id=account.id,
        instrument_id=data.instrument_id,
        valuation_date=data.valuation_date,
    )
    if duplicate is not None:
        raise AppError(
            409,
            "duplicate_valuation",
            "An active valuation already exists for this account, instrument and date; supersede it instead",
        )
    row = ManualValuation(
        user_id=user.id,
        account_id=account.id,
        instrument_id=data.instrument_id,
        valuation_date=data.valuation_date,
        value_amount=amount,
        currency=data.currency,
        quantity=qty,
        quantity_unit=data.quantity_unit,
        source_kind="MANUAL",
        freshness="manual",
        entered_by=user.id,
        note=data.note,
        status="active",
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="manual_valuation",
        entity_id=row.id,
        action="manual_valuation.created",
        after_state=_state(row),
    )
    db.commit()
    return row


def supersede_manual_valuation(
    db: Session, user: User, valuation_id: uuid.UUID, data: ManualValuationSupersede
) -> ManualValuation:
    old = _get_owned_valuation(db, user, valuation_id)
    if old.status != "active":
        raise AppError(409, "invalid_state", "Only an active valuation can be superseded")
    amount, qty = _normalize_inputs(
        data.value_amount, data.currency, data.quantity, data.quantity_unit
    )
    duplicate = _active_duplicate(
        db,
        account_id=old.account_id,
        instrument_id=old.instrument_id,
        valuation_date=data.valuation_date,
        exclude_id=old.id,
    )
    if duplicate is not None:
        raise AppError(
            409,
            "duplicate_valuation",
            "An active valuation already exists for this account, instrument and date; supersede that valuation instead",
        )
    before = _state(old)
    old.status = "superseded"
    # Flush the status change before inserting the replacement so the partial
    # unique index (one active valuation per key/date) is satisfied.
    db.flush()
    new_row = ManualValuation(
        user_id=user.id,
        account_id=old.account_id,
        instrument_id=old.instrument_id,
        valuation_date=data.valuation_date,
        value_amount=amount,
        currency=data.currency,
        quantity=qty,
        quantity_unit=data.quantity_unit,
        source_kind="MANUAL",
        freshness="manual",
        entered_by=user.id,
        note=data.note,
        status="active",
        supersedes_id=old.id,
    )
    db.add(new_row)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="manual_valuation",
        entity_id=old.id,
        action="manual_valuation.superseded",
        before_state=before,
        after_state=_state(old),
    )
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="manual_valuation",
        entity_id=new_row.id,
        action="manual_valuation.created",
        after_state=_state(new_row),
    )
    db.commit()
    return new_row
