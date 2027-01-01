"""Corporate action engine (Phase 4).

Applies splits, reverse splits, bonus issues and mergers to historical
transactions through the audited supersede pattern: original rows are marked
``superseded`` and replacement rows carry the adjusted quantities/prices.
Nothing is ever silently overwritten; every correction is written to the
audit log. The corporate action record itself is marked applied by the
caller.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Sequence

from app.core.decimals import ensure_decimal, quantize_for_storage
from app.core.errors import AppError
from app.services.audit import write_audit
from app.models.identity import User
from app.models.ledger import Transaction

QUANTITY_ACTION_TYPES = ("buy", "sell", "bonus", "transfer_in", "transfer_out")

ZERO = Decimal("0")
ONE = Decimal("1")


def _adjusted(
    action_type: str,
    quantity: Decimal | None,
    unit_price: Decimal | None,
    ratio: Decimal,
) -> tuple[Decimal, Decimal | None]:
    """Return ``(new_quantity, new_unit_price)`` for a corporate action."""
    if quantity is None or quantity <= ZERO:
        return ZERO, None
    if action_type == "split":
        return quantity * ratio, (unit_price / ratio) if unit_price is not None else None
    if action_type == "reverse_split":
        return quantity / ratio, (unit_price * ratio) if unit_price is not None else None
    if action_type == "bonus":
        return quantity * (ONE + ratio), (unit_price / (ONE + ratio)) if unit_price is not None else None
    if action_type == "merger":
        return quantity * ratio, (unit_price / ratio) if unit_price is not None else None
    raise AppError(422, "validation_error", f"Unsupported action type: {action_type}")


def _apply_ratio_action(
    db,
    user: User,
    transactions: Sequence[Transaction],
    action_type: str,
    ratio: Decimal,
    ex_date: date,
) -> list[Transaction]:
    ratio = ensure_decimal(ratio)
    if ratio <= ZERO:
        raise AppError(422, "validation_error", f"{action_type} ratio must be positive")

    replacements: list[Transaction] = []
    # Deterministic order; never touch already-superseded or non-posted rows.
    ordered = sorted(
        (t for t in transactions if t.status == "posted"),
        key=lambda t: (t.trade_date, t.created_at, t.id),
    )
    for txn in ordered:
        if txn.transaction_type not in QUANTITY_ACTION_TYPES:
            continue
        if txn.trade_date >= ex_date:
            continue  # trades on/after the ex-date already reflect the action
        if txn.corporate_action_type and (
            txn.corporate_action_ex_date is None or txn.corporate_action_ex_date >= ex_date
        ):
            raise AppError(409, "invalid_state", "The action must follow the previous effective date")
        new_quantity, new_price = _adjusted(
            action_type, txn.quantity, txn.unit_price, ratio
        )
        new_quantity = quantize_for_storage(new_quantity, "quantity", field="quantity")
        new_price = (
            quantize_for_storage(new_price, "price", field="unit_price")
            if new_price is not None
            else None
        )
        # Changing share units does not change the amount settled on the trade.
        gross = txn.gross_amount
        if gross is None and txn.quantity is not None and txn.unit_price is not None:
            gross = quantize_for_storage(txn.quantity * txn.unit_price, "money", field="gross_amount")

        before_status = txn.status
        txn.status = "superseded"

        replacement = Transaction(
            user_id=txn.user_id,
            account_id=txn.account_id,
            instrument_id=txn.instrument_id,
            transaction_type=txn.transaction_type,
            trade_date=txn.trade_date,
            settlement_date=txn.settlement_date,
            quantity=new_quantity,
            unit_price=new_price,
            unit_price_source=txn.unit_price_source,
            unit_price_as_of=txn.unit_price_as_of,
            gross_amount=gross,
            fees_amount=txn.fees_amount,
            taxes_amount=txn.taxes_amount,
            net_amount=txn.net_amount,
            currency=txn.currency,
            provider_code=txn.provider_code,
            external_id=None,  # The original row retains the unique provider identifier.
            sync_run_id=txn.sync_run_id,
            status="posted",
            supersedes_transaction_id=txn.id,
            corporate_action_type=action_type,
            corporate_action_ex_date=ex_date,
        )
        db.add(replacement)
        db.flush()

        write_audit(
            db,
            user_id=user.id,
            actor=user.email,
            action=f"corporate_action.{action_type}_applied",
            entity_type="transaction",
            entity_id=replacement.id,
            before_state={
                "id": str(txn.id),
                "status": before_status,
                "quantity": str(txn.quantity) if txn.quantity is not None else None,
                "unit_price": str(txn.unit_price) if txn.unit_price is not None else None,
                "gross_amount": str(txn.gross_amount) if txn.gross_amount is not None else None,
            },
            after_state={
                "supersedes_transaction_id": str(txn.id),
                "trade_date": txn.trade_date.isoformat(),
                "ex_date": ex_date.isoformat(),
                "ratio": str(ratio),
                "quantity": str(replacement.quantity) if replacement.quantity is not None else None,
                "unit_price": str(replacement.unit_price) if replacement.unit_price is not None else None,
                "gross_amount": str(replacement.gross_amount) if replacement.gross_amount is not None else None,
            },
        )
        replacements.append(replacement)

    return replacements


def apply_split(
    db,
    user: User,
    transactions: Sequence[Transaction],
    split_ratio: Decimal | int | str,
    ex_date: date,
) -> list[Transaction]:
    """Adjust quantities/prices for a stock split (ratio = post-split units per pre-split unit, e.g. 2 for 1:2)."""
    return _apply_ratio_action(db, user, transactions, "split", split_ratio, ex_date)


def apply_reverse_split(
    db,
    user: User,
    transactions: Sequence[Transaction],
    ratio: Decimal | int | str,
    ex_date: date,
) -> list[Transaction]:
    """Adjust quantities/prices for a reverse split."""
    return _apply_ratio_action(db, user, transactions, "reverse_split", ratio, ex_date)


def apply_bonus(
    db,
    user: User,
    transactions: Sequence[Transaction],
    bonus_ratio: Decimal | int | str,
    ex_date: date,
) -> list[Transaction]:
    """Adjust quantities for a bonus issue (ratio = bonus units per held unit)."""
    return _apply_ratio_action(db, user, transactions, "bonus", bonus_ratio, ex_date)


def apply_merger(
    db,
    user: User,
    transactions: Sequence[Transaction],
    merger_ratio: Decimal | int | str,
    ex_date: date,
) -> list[Transaction]:
    """Adjust quantities/prices for a merger (ratio = post-merger units per pre-merger unit)."""
    return _apply_ratio_action(db, user, transactions, "merger", merger_ratio, ex_date)
