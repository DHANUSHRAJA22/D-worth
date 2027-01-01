"""Dividend and income tracking (Phase 4).

Dividend/interest income over date ranges, per-asset grouping and yield on
cost. Confirmed income comes from posted transactions; estimated income
(declared but not yet received) is passed separately and never blended into
confirmed figures. All arithmetic is exact Decimal; no floats.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence

from app.core.decimals import ensure_decimal

ZERO = Decimal("0")
HUNDRED = Decimal("100")

INCOME_TYPES = ("dividend", "interest")


def _income_amount(item: object) -> Decimal:
    """Net income for one dividend/interest item (net, else gross)."""
    amount = getattr(item, "net_amount", None)
    if amount is None:
        amount = item["net_amount"] if isinstance(item, dict) else None
    if amount is None:
        amount = getattr(item, "gross_amount", None)
        if amount is None:
            amount = item["gross_amount"] if isinstance(item, dict) else None
    return ensure_decimal(amount if amount is not None else ZERO)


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


@dataclass(frozen=True)
class DividendIncomeSummary:
    """Dividend income split into confirmed vs estimated."""

    from_date: date
    to_date: date
    confirmed: Decimal
    estimated: Decimal

    @property
    def total(self) -> Decimal:
        return self.confirmed + self.estimated


def compute_dividend_income(
    transactions: Sequence[object],
    *,
    from_date: date,
    to_date: date,
    estimated: Sequence[object] = (),
) -> DividendIncomeSummary:
    """Dividend/interest income for ``[from_date, to_date]``.

    Args:
        transactions: Posted dividend/interest transactions (confirmed
            income). Each item exposes ``transaction_type``, ``trade_date``
            and ``net_amount`` (falls back to ``gross_amount``).
        from_date / to_date: Inclusive trade-date bounds.
        estimated: Declared-but-not-received dividends kept separate from
            confirmed income (each item exposes an amount as above).

    Returns:
        :class:`DividendIncomeSummary` with confirmed, estimated and total
        income. All amounts are exact Decimal; callers quantize at the
        presentation boundary.
    """
    if from_date > to_date:
        raise AppError(
            422,
            "dividend_invalid_range",
            "from_date must not be after to_date",
        )
    confirmed = ZERO
    for t in transactions:
        if getattr(t, "transaction_type", None) not in INCOME_TYPES:
            continue
        trade_date = _trade_date(t)
        if not (from_date <= trade_date <= to_date):
            continue
        confirmed += _income_amount(t)
    estimated_total = ZERO
    for t in estimated:
        if getattr(t, "transaction_type", None) not in INCOME_TYPES:
            continue
        estimated_total += _income_amount(t)
    return DividendIncomeSummary(
        from_date=from_date, to_date=to_date, confirmed=confirmed, estimated=estimated_total
    )


def compute_income_by_asset(transactions: Sequence[object]) -> dict[str, Decimal]:
    """Group dividend/interest income by instrument key (instrument_id/symbol)."""
    totals: dict[str, Decimal] = {}
    for t in transactions:
        if getattr(t, "transaction_type", None) not in INCOME_TYPES:
            continue
        totals[_instrument_key(t)] = totals.get(_instrument_key(t), ZERO) + _income_amount(t)
    return totals


def compute_dividend_yield_on_cost(position: object, dividends: Sequence[Decimal | object]) -> Decimal:
    """Dividend yield on cost = total dividends / total cost invested.

    Args:
        position: Object with ``cost_basis`` (preferred) or
            ``average_buy_price`` * ``quantity``, or mapping with
            ``cost_basis``.
        dividends: Dividend amounts (Decimal) or items exposing ``amount``
            / ``net_amount`` / ``gross_amount``.

    Returns:
        Yield as a Decimal fraction (e.g. 0.025 = 2.5%). Returns 0 when the
        cost basis is not positive (yield on cost is undefined there).
    """
    cost_basis = getattr(position, "cost_basis", None)
    if cost_basis is None:
        cost_basis = position["cost_basis"] if isinstance(position, dict) else None
    if cost_basis is None:
        avg_price = getattr(position, "average_buy_price", None)
        quantity = getattr(position, "quantity", None)
        if avg_price is not None and quantity is not None:
            cost_basis = ensure_decimal(avg_price) * ensure_decimal(quantity)
    cost_basis = ensure_decimal(cost_basis) if cost_basis is not None else ZERO

    total_dividends = ZERO
    for d in dividends:
        if isinstance(d, Decimal):
            total_dividends += d
        elif hasattr(d, "amount"):
            total_dividends += ensure_decimal(d.amount)
        elif isinstance(d, dict):
            total_dividends += ensure_decimal(d.get("amount", d.get("net_amount", d.get("gross_amount", 0))))
        else:
            total_dividends += _income_amount(d)

    if cost_basis <= ZERO:
        return ZERO
    return total_dividends / cost_basis
