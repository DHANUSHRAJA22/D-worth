"""FIFO cost-basis and P&L engine (D-022 / O-02).

Pure Decimal arithmetic only — zero float, zero built-in round().
All values are maintained at full working precision; callers quantize once
at the persistence or presentation boundary using ROUND_HALF_UP.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

ZERO = Decimal("0")


@dataclass(frozen=True)
class LedgerEvent:
    trade_date: date
    transaction_type: str  # buy | sell | dividend | bonus | transfer_in | transfer_out | interest
    quantity: Decimal
    unit_price: Decimal
    fees_amount: Decimal = ZERO
    taxes_amount: Decimal = ZERO
    gross_amount: Decimal | None = None


@dataclass
class _Lot:
    quantity: Decimal
    total_cost: Decimal  # includes buy-side fees & taxes for that lot


@dataclass(frozen=True)
class FifoSummary:
    remaining_quantity: Decimal
    cost_basis_native: Decimal
    average_buy_price: Decimal | None
    realized_pnl_native: Decimal
    dividends_native: Decimal
    total_fees_native: Decimal
    total_taxes_native: Decimal


def compute_fifo_summary(events: Iterable[LedgerEvent], *, as_of: date | None = None) -> FifoSummary:
    """Compute exact FIFO lot state for a single (account, instrument) stream."""
    lots: deque[_Lot] = deque()
    realized_pnl = ZERO
    dividends = ZERO
    total_fees = ZERO
    total_taxes = ZERO

    # Deterministic chronological order; inflows before outflows on the same day.
    order_rank = {
        "buy": 0,
        "transfer_in": 0,
        "bonus": 1,
        "dividend": 2,
        "interest": 2,
        "sell": 3,
        "transfer_out": 3,
    }
    ordered = sorted(
        (e for e in events if as_of is None or e.trade_date <= as_of),
        key=lambda e: (e.trade_date, order_rank.get(e.transaction_type, 9)),
    )

    for event in ordered:
        qty = event.quantity if event.quantity is not None else ZERO
        price = event.unit_price if event.unit_price is not None else ZERO
        fees = event.fees_amount if event.fees_amount is not None else ZERO
        taxes = event.taxes_amount if event.taxes_amount is not None else ZERO
        total_fees += fees
        total_taxes += taxes

        if event.transaction_type in ("buy", "transfer_in"):
            if qty > ZERO:
                gross = event.gross_amount if event.gross_amount is not None else qty * price
                lots.append(_Lot(quantity=qty, total_cost=gross + fees + taxes))
        elif event.transaction_type == "bonus":
            if qty > ZERO:
                # Bonus units carry zero additional cost basis.
                lots.append(_Lot(quantity=qty, total_cost=ZERO))
        elif event.transaction_type in ("dividend", "interest"):
            gross = event.gross_amount if event.gross_amount is not None else qty * price
            dividends += gross - fees - taxes
        elif event.transaction_type in ("sell", "transfer_out"):
            if qty <= ZERO:
                continue
            remaining_to_sell = qty
            consumed_cost = ZERO
            while remaining_to_sell > ZERO and lots:
                head = lots[0]
                if head.quantity <= remaining_to_sell:
                    consumed_cost += head.total_cost
                    remaining_to_sell -= head.quantity
                    lots.popleft()
                else:
                    fraction_cost = head.total_cost * (remaining_to_sell / head.quantity)
                    consumed_cost += fraction_cost
                    head.quantity -= remaining_to_sell
                    head.total_cost -= fraction_cost
                    remaining_to_sell = ZERO
            if event.transaction_type == "sell":
                gross_proceeds = (
                    event.gross_amount if event.gross_amount is not None else qty * price
                )
                net_proceeds = gross_proceeds - fees - taxes
                realized_pnl += net_proceeds - consumed_cost

    remaining_qty = sum((lot.quantity for lot in lots), ZERO)
    cost_basis = sum((lot.total_cost for lot in lots), ZERO)
    avg_price = (cost_basis / remaining_qty) if remaining_qty > ZERO else None

    return FifoSummary(
        remaining_quantity=remaining_qty,
        cost_basis_native=cost_basis,
        average_buy_price=avg_price,
        realized_pnl_native=realized_pnl,
        dividends_native=dividends,
        total_fees_native=total_fees,
        total_taxes_native=total_taxes,
    )
