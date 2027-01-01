"""User-entered buy/sell/dividend transactions (D-021 superseding D-004)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.decimals import PrecisionError, quantize_for_storage
from app.core.errors import AppError
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.portfolio import Account, Instrument
from app.schemas.transactions import (
    ManualTransactionCreate,
    ManualTransactionSupersede,
    TransactionOut,
)
from app.services.audit import write_audit

router = APIRouter(
    prefix="/transactions", tags=["transactions"], dependencies=[Depends(enforce_csrf)]
)


def _to_out(txn: Transaction, instrument: Instrument | None) -> TransactionOut:
    return TransactionOut(
        id=txn.id,
        user_id=txn.user_id,
        account_id=txn.account_id,
        instrument_id=txn.instrument_id,
        instrument_name=instrument.name if instrument else None,
        symbol=instrument.ticker if instrument else None,
        transaction_type=txn.transaction_type,
        trade_date=txn.trade_date,
        quantity=txn.quantity,
        unit_price=txn.unit_price,
        unit_price_source=txn.unit_price_source,
        unit_price_as_of=txn.unit_price_as_of,
        exchange=instrument.exchange if instrument else None,
        asset_class=instrument.asset_class if instrument else None,
        gross_amount=txn.gross_amount,
        fees_amount=txn.fees_amount,
        taxes_amount=txn.taxes_amount,
        net_amount=txn.net_amount,
        currency=txn.currency,
        provider_code=txn.provider_code,
        status=txn.status,
        supersedes_transaction_id=txn.supersedes_transaction_id,
        is_user_entered=txn.provider_code is None,
        created_at=txn.created_at,
    )


def _compute_amounts(
    transaction_type: str,
    quantity: Decimal | None,
    unit_price: Decimal | None,
    gross_amount: Decimal | None,
    fees_amount: Decimal,
    taxes_amount: Decimal,
) -> tuple[Decimal | None, Decimal | None]:
    if gross_amount is None and quantity is not None and unit_price is not None:
        gross_raw = quantity * unit_price
    else:
        gross_raw = gross_amount

    if gross_raw is None:
        return None, None
    try:
        gross = quantize_for_storage(gross_raw, "money", field="gross_amount")
        if transaction_type in ("buy", "transfer_in"):
            net_raw = -(gross + fees_amount + taxes_amount)
        else:
            net_raw = gross - fees_amount - taxes_amount
        net = quantize_for_storage(net_raw, "money", field="net_amount")
        return gross, net
    except PrecisionError as exc:
        raise AppError(422, "precision_overflow", str(exc)) from exc


def _resolve_instrument(db: Session, payload: ManualTransactionCreate) -> Instrument:
    exchange = payload.exchange
    if exchange is None:
        if payload.asset_class in ("indian_equity", "gold_etf", "sgb"):
            exchange = "NSE"
        elif payload.asset_class in ("us_equity", "etf"):
            exchange = "NASDAQ"
        elif payload.asset_class == "indian_mutual_fund":
            exchange = "AMFI"

    stmt = select(Instrument).where(Instrument.ticker == payload.symbol)
    if exchange is not None:
        stmt = stmt.where(Instrument.exchange == exchange)
    instrument = db.scalar(stmt.limit(1))
    if instrument is not None:
        return instrument

    instrument = Instrument(
        asset_class=payload.asset_class,
        name=(payload.instrument_name or payload.symbol).strip(),
        currency=payload.currency,
        exchange=exchange,
        ticker=payload.symbol,
        metadata_={"entry_origin": "user_entered"},
    )
    db.add(instrument)
    db.flush()
    return instrument


@router.post(
    "/manual", response_model=TransactionOut, status_code=status.HTTP_201_CREATED
)
def create_manual_transaction(
    payload: ManualTransactionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionOut:
    account = db.scalar(
        select(Account).where(
            Account.id == payload.account_id, Account.user_id == user.id
        )
    )
    if account is None:
        raise AppError(404, "not_found", "Account not found")

    if payload.transaction_type in (
        "buy",
        "sell",
        "bonus",
        "transfer_in",
        "transfer_out",
    ):
        if payload.quantity is None or payload.quantity <= Decimal("0"):
            raise AppError(
                422, "validation_error", "Quantity must be greater than zero"
            )
    if (
        payload.transaction_type in ("buy", "sell")
        and payload.unit_price is None
        and payload.gross_amount is None
    ):
        raise AppError(422, "validation_error", "Provide unit_price or gross_amount")
    if (
        payload.transaction_type in ("dividend", "interest")
        and payload.gross_amount is None
    ):
        raise AppError(
            422, "validation_error", "Provide gross_amount for dividend or interest"
        )

    instrument = _resolve_instrument(db, payload)
    gross, net = _compute_amounts(
        payload.transaction_type,
        payload.quantity,
        payload.unit_price,
        payload.gross_amount,
        payload.fees_amount,
        payload.taxes_amount,
    )

    txn = Transaction(
        user_id=user.id,
        account_id=account.id,
        instrument_id=instrument.id,
        transaction_type=payload.transaction_type,
        trade_date=payload.trade_date,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        gross_amount=gross,
        fees_amount=payload.fees_amount,
        taxes_amount=payload.taxes_amount,
        net_amount=net,
        currency=payload.currency,
        provider_code=None,
        external_id=None,
        status="posted",
        # A user-entered price is recorded as 'user' provenance with a NULL
        # as_of (the check constraint requires exactly that pairing); entries
        # without a unit price keep NULL provenance.
        unit_price_source="user" if payload.unit_price is not None else None,
        unit_price_as_of=None,
    )
    db.add(txn)
    db.flush()

    write_audit(
        db,
        user_id=user.id,
        actor=user.email,
        action="transaction.manual_created",
        entity_type="transaction",
        entity_id=txn.id,
        after_state={
            "account_id": str(account.id),
            "symbol": payload.symbol,
            "transaction_type": txn.transaction_type,
            "trade_date": txn.trade_date.isoformat(),
            "quantity": str(txn.quantity) if txn.quantity is not None else None,
            "unit_price": str(txn.unit_price) if txn.unit_price is not None else None,
            "gross_amount": str(txn.gross_amount)
            if txn.gross_amount is not None
            else None,
            "currency": txn.currency,
        },
    )
    db.commit()
    db.refresh(txn)
    return _to_out(txn, instrument)


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    account_id: uuid.UUID | None = Query(default=None),
    transaction_type: str | None = Query(default=None),
    status_filter: str = Query(default="all", alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TransactionOut]:
    stmt = (
        select(Transaction, Instrument)
        .outerjoin(Instrument, Transaction.instrument_id == Instrument.id)
        .where(Transaction.user_id == user.id)
    )
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    if transaction_type is not None:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)
    if status_filter != "all":
        stmt = stmt.where(Transaction.status == status_filter)
    stmt = (
        stmt.order_by(Transaction.trade_date.desc(), Transaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    return [_to_out(txn, inst) for txn, inst in rows]


def _locked_transaction_query(transaction_id: uuid.UUID, user_id: uuid.UUID):
    """User-scoped target transaction locked for the supersede transaction."""
    return (
        select(Transaction)
        .where(Transaction.id == transaction_id, Transaction.user_id == user_id)
        .with_for_update()
    )


@router.post(
    "/{transaction_id}/supersede",
    response_model=TransactionOut,
    status_code=status.HTTP_201_CREATED,
)
def supersede_manual_transaction(
    transaction_id: uuid.UUID,
    payload: ManualTransactionSupersede,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionOut:
    existing = db.scalar(_locked_transaction_query(transaction_id, user.id))
    if existing is None:
        raise AppError(404, "not_found", "Transaction not found")
    if existing.status != "posted":
        raise AppError(
            409, "invalid_state", "Only posted transactions can be superseded"
        )
    if existing.provider_code is not None:
        raise AppError(
            422,
            "validation_error",
            "Provider-synced transactions cannot be manually superseded",
        )

    new_date = payload.trade_date or existing.trade_date
    new_qty = payload.quantity if payload.quantity is not None else existing.quantity
    new_price = (
        payload.unit_price if payload.unit_price is not None else existing.unit_price
    )
    if existing.transaction_type in (
        "buy",
        "sell",
        "bonus",
        "transfer_in",
        "transfer_out",
    ) and (new_qty is None or new_qty <= Decimal("0")):
        raise AppError(422, "validation_error", "Quantity must be greater than zero")
    gross, net = _compute_amounts(
        existing.transaction_type,
        new_qty,
        new_price,
        payload.gross_amount,
        payload.fees_amount,
        payload.taxes_amount,
    )

    existing.status = "superseded"
    # Provenance: a user-supplied correction price is 'user' provenance (which
    # requires a NULL as_of); an inherited (unchanged) price keeps the
    # original recorded provenance (auto provenance is preserved, never
    # silently relabelled); no price means no provenance.
    if payload.unit_price is not None:
        new_source: str | None = "user"
        new_as_of = None
    else:
        new_source = existing.unit_price_source
        new_as_of = existing.unit_price_as_of
    if new_price is None:
        new_source = None
        new_as_of = None
    replacement = Transaction(
        user_id=user.id,
        account_id=existing.account_id,
        instrument_id=existing.instrument_id,
        transaction_type=existing.transaction_type,
        trade_date=new_date,
        quantity=new_qty,
        unit_price=new_price,
        gross_amount=gross,
        fees_amount=payload.fees_amount,
        taxes_amount=payload.taxes_amount,
        net_amount=net,
        currency=existing.currency,
        provider_code=None,
        external_id=None,
        status="posted",
        supersedes_transaction_id=existing.id,
        unit_price_source=new_source,
        unit_price_as_of=new_as_of,
    )
    db.add(replacement)
    db.flush()

    write_audit(
        db,
        user_id=user.id,
        actor=user.email,
        action="transaction.manual_superseded",
        entity_type="transaction",
        entity_id=replacement.id,
        before_state={
            "id": str(existing.id),
            "status": "posted",
            "quantity": str(existing.quantity)
            if existing.quantity is not None
            else None,
            "unit_price": str(existing.unit_price)
            if existing.unit_price is not None
            else None,
        },
        after_state={
            "supersedes_transaction_id": str(existing.id),
            "trade_date": new_date.isoformat(),
            "quantity": str(new_qty) if new_qty is not None else None,
            "unit_price": str(new_price) if new_price is not None else None,
            "gross_amount": str(gross) if gross is not None else None,
        },
    )
    db.commit()
    db.refresh(replacement)
    instrument = (
        db.get(Instrument, replacement.instrument_id)
        if replacement.instrument_id
        else None
    )
    return _to_out(replacement, instrument)
