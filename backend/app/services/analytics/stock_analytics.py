"""Stock-level P&L analytics (Phase 4).

Realized/unrealized P&L per stock built on the FIFO cost-basis engine
(``app.services.cost_basis``), dividend history per stock, and projected
corporate-action impact. All arithmetic is exact Decimal; projections never
mutate stored data (audited application lives in
``app.services.corporate_actions``).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence

from app.core.decimals import ensure_decimal
from app.core.errors import AppError
from app.services.cost_basis import FifoSummary

ZERO = Decimal("0")
HUNDRED = Decimal("100")


@dataclass(frozen=True)
class StockPnl:
    """Realized and unrealized P&L for one stock position."""

    instrument_id: object
    instrument: str | None
    quantity: Decimal
    cost_basis: Decimal
    average_buy_price: Decimal | None
    market_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    total_pnl: Decimal
    unrealized_pnl_percent: Decimal
    total_pnl_percent: Decimal


def _position_attribute(position: object, names: Sequence[str], default=None):
    for name in names:
        if hasattr(position, name):
            return getattr(position, name)
        if isinstance(position, dict) and name in position:
            return position[name]
    return default


def compute_stock_pnl(
    position: object,
    fifo_summary: FifoSummary,
    current_price: Decimal | int | str,
) -> StockPnl:
    """Realized/unrealized P&L for one stock.

    Args:
        position: Object/dict with ``quantity`` and optional ``instrument_id``
            / ``instrument``.
        fifo_summary: FIFO lot state from
            :func:`app.services.cost_basis.compute_fifo_summary`
            (remaining quantity, cost basis, realized P&L).
        current_price: Current market price per unit.

    Returns:
        :class:`StockPnl` with unrealized P&L = market value - cost basis
        and total P&L = realized + unrealized.
    """
    quantity = _position_attribute(position, ("quantity",)) or ZERO
    quantity = ensure_decimal(quantity)
    current_price = ensure_decimal(current_price)
    if quantity < ZERO:
        raise AppError(422, "validation_error", "Position quantity must not be negative")

    cost_basis = ensure_decimal(fifo_summary.cost_basis_native)
    realized_pnl = ensure_decimal(fifo_summary.realized_pnl_native)
    market_value = quantity * current_price
    unrealized_pnl = market_value - cost_basis
    total_pnl = realized_pnl + unrealized_pnl
    average_buy_price = fifo_summary.average_buy_price
    unrealized_pnl_percent = (
        (unrealized_pnl / cost_basis * HUNDRED) if cost_basis > ZERO else ZERO
    )
    total_pnl_percent = (total_pnl / cost_basis * HUNDRED) if cost_basis > ZERO else ZERO
    return StockPnl(
        instrument_id=_position_attribute(position, ("instrument_id", "instrument")),
        instrument=_position_attribute(position, ("instrument", "name")),
        quantity=quantity,
        cost_basis=cost_basis,
        average_buy_price=average_buy_price,
        market_value=market_value,
        unrealized_pnl=unrealized_pnl,
        realized_pnl=realized_pnl,
        total_pnl=total_pnl,
        unrealized_pnl_percent=unrealized_pnl_percent,
        total_pnl_percent=total_pnl_percent,
    )


def compute_dividend_history(
    transactions: Sequence[object],
) -> dict[str, list[dict]]:
    """Dividend history per stock: ``{instrument_key: [entries]}``.

    Each entry: ``trade_date``, ``transaction_type``, ``gross_amount``,
    ``fees_amount``, ``taxes_amount``, ``net_amount``. Entries are sorted by
    trade date within each instrument.
    """
    by_instrument: dict[str, list[dict]] = defaultdict(list)
    for t in transactions:
        if getattr(t, "transaction_type", None) != "dividend":
            continue
        entry = {
            "trade_date": _trade_date(t),
            "transaction_type": t.transaction_type,
            "gross_amount": getattr(t, "gross_amount", None),
            "fees_amount": getattr(t, "fees_amount", ZERO),
            "taxes_amount": getattr(t, "taxes_amount", ZERO),
            "net_amount": getattr(t, "net_amount", None),
        }
        by_instrument[_instrument_key(t)].append(entry)
    for entries in by_instrument.values():
        entries.sort(key=lambda e: e["trade_date"])
    return dict(by_instrument)


def compute_corporate_action_impact(
    position: object,
    actions: Sequence[object],
) -> dict:
    """Projected effect of corporate actions on a position (no mutation).

    Args:
        position: Object/dict with ``quantity`` and optional ``unit_price``
            / ``average_buy_price``.
        actions: Ordered (oldest first) items exposing ``action_type`` and
            ``ratio``. Supported types: split, reverse_split, bonus, merger.

    Returns:
        Dict with per-action steps and the adjusted quantity/price. The
        position's cost basis is unchanged by splits/mergers/bonuses (bonus
        units carry zero cost); only the per-unit price and quantity move.
        Nothing is written to the database here.
    """
    quantity = ensure_decimal(_position_attribute(position, ("quantity",)) or ZERO)
    price = _position_attribute(position, ("unit_price", "average_buy_price"))
    price = ensure_decimal(price) if price is not None else None

    steps: list[dict] = []
    for action in actions:
        action_type = getattr(action, "action_type", None) or action.get(  # type: ignore[union-attr]
            "action_type"
        )
        ratio = ensure_decimal(
            getattr(action, "ratio", None) or action.get("ratio")  # type: ignore[union-attr]
        )
        if ratio <= ZERO:
            raise AppError(
                422, "validation_error", f"Corporate action ratio must be positive: {action_type}"
            )
        before_qty, before_price = quantity, price
        if action_type == "split":
            quantity = quantity * ratio
            price = price / ratio if price is not None else None
        elif action_type == "reverse_split":
            quantity = quantity / ratio
            price = price * ratio if price is not None else None
        elif action_type == "bonus":
            quantity = quantity * (ONE + ratio)
        elif action_type == "merger":
            quantity = quantity * ratio
            price = price / ratio if price is not None else None
        else:
            raise AppError(
                422,
                "validation_error",
                f"Unsupported corporate action type for impact: {action_type}",
            )
        steps.append(
            {
                "action_type": action_type,
                "ratio": ratio,
                "quantity_before": before_qty,
                "quantity_after": quantity,
                "price_before": before_price,
                "price_after": price,
            }
        )
    return {
        "actions": steps,
        "adjusted_quantity": quantity,
        "adjusted_price": price,
        "cost_basis_unchanged": True,
    }


def _trade_date(item: object) -> date:
    return item.trade_date if hasattr(item, "trade_date") else item["trade_date"]  # type: ignore[no-any-return]


def _instrument_key(item: object) -> str:
    key = getattr(item, "instrument_id", None)
    if key is None:
        key = item["instrument_id"] if isinstance(item, dict) else None
    if key is None:
        key = getattr(item, "symbol", None)
        if key is None:
            key = item["symbol"] if isinstance(item, dict) else "unknown"
    return str(key)
