"""Cash-flow statement generator (Phase 2).

Builds a dated cash-flow series from posted transactions for use with
XIRR/TWR analytics. Groups by period (daily, weekly, monthly, quarterly,
annual) and separates inflows from outflows.

All amounts remain Decimal end to end.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Sequence

from app.core.errors import AppError

__all__ = [
    "CashFlowEntry",
    "build_cash_flow_series",
    "group_by_period",
]

ZERO = Decimal("0")


class CashFlowEntry:
    """One dated cash-flow line item."""

    def __init__(
        self,
        trade_date: date,
        inflows: Decimal,
        outflows: Decimal,
        net: Decimal,
        running_balance: Decimal,
    ) -> None:
        self.trade_date = trade_date
        self.inflows = inflows
        self.outflows = outflows
        self.net = net
        self.running_balance = running_balance

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"CashFlowEntry(date={self.trade_date.isoformat()}, "
            f"inflows={self.inflows}, outflows={self.outflows}, "
            f"net={self.net}, running_balance={self.running_balance})"
        )


def _signed_amount(
    transaction_type: str,
    gross_amount: Decimal | None,
    quantity: Decimal | None,
    unit_price: Decimal | None,
    fees_amount: Decimal,
    taxes_amount: Decimal,
) -> Decimal:
    """Return the signed cash amount for a transaction.

    Positive = cash received by investor (sell proceeds, dividends, maturities).
    Negative = cash paid by investor (buys, fees, taxes, transfers in).
    """
    gross = gross_amount if gross_amount is not None else ZERO
    fees = fees_amount if fees_amount is not None else ZERO
    taxes = taxes_amount if taxes_amount is not None else ZERO

    inflow_types = ("sell", "transfer_out", "maturity", "dividend", "interest")
    outflow_types = ("buy", "transfer_in", "fee", "tax")

    if transaction_type in inflow_types:
        return gross - fees - taxes
    if transaction_type in outflow_types:
        return -(gross + fees + taxes)
    if transaction_type == "bonus":
        return ZERO  # internal — no external cash flow
    if transaction_type in ("split", "reverse_split"):
        return ZERO  # internal adjustment
    return -abs(gross)  # unknown type: conservative outflow


def build_cash_flow_series(
    transactions: Sequence[object],
) -> list[CashFlowEntry]:
    """Build a chronological cash-flow series from posted transactions.

    Each transaction contributes one line item on its trade date. Items with
    the same date are aggregated (inflows/outflows summed separately).

    Args:
        transactions: Objects with ``trade_date`` (date),
            ``transaction_type`` (str), ``quantity``, ``unit_price``,
            ``gross_amount``, ``fees_amount``, ``taxes_amount`` attributes.

    Returns:
        List of :class:`CashFlowEntry` sorted by date ascending, with a
        running cash balance.
    """
    daily: dict[date, dict[str, Decimal]] = defaultdict(
        lambda: {"inflows": ZERO, "outflows": ZERO}
    )

    for t in transactions:
        date_ = t.trade_date
        ttype = t.transaction_type
        quantity = t.quantity if t.quantity is not None else ZERO
        unit_price = t.unit_price if t.unit_price is not None else ZERO
        gross = t.gross_amount if t.gross_amount is not None else quantity * unit_price
        fees = t.fees_amount if t.fees_amount is not None else ZERO
        taxes = t.taxes_amount if t.taxes_amount is not None else ZERO

        amount = _signed_amount(ttype, gross, quantity, unit_price, fees, taxes)
        bucket = daily[date_]
        if amount >= ZERO:
            bucket["inflows"] += amount
        else:
            bucket["outflows"] += abs(amount)

    entries: list[CashFlowEntry] = []
    running = ZERO
    for trade_date in sorted(daily):
        bucket = daily[trade_date]
        inflows = bucket["inflows"]
        outflows = bucket["outflows"]
        net = inflows - outflows
        running += net
        entries.append(
            CashFlowEntry(
                trade_date=trade_date,
                inflows=inflows,
                outflows=outflows,
                net=net,
                running_balance=running,
            )
        )
    return entries


def group_by_period(
    entries: Sequence[CashFlowEntry],
    *,
    period: str = "monthly",
) -> list[dict[str, object]]:
    """Aggregate daily entries into periods (daily/weekly/monthly/quarterly/annual).

    Args:
        entries: Chronological cash-flow entries.
        period: One of ``daily``, ``weekly``, ``monthly``, ``quarterly``,
            ``annual``.

    Returns:
        List of dicts with ``period_start``, ``period_end``, ``inflows``,
        ``outflows``, ``net`` for each non-empty period.
    """
    from calendar import monthrange

    if period not in ("daily", "weekly", "monthly", "quarterly", "annual"):
        raise AppError(422, "validation_error", f"Unknown period: {period}")

    buckets: dict[tuple[int, ...], dict[str, Decimal]] = defaultdict(
        lambda: {"inflows": ZERO, "outflows": ZERO, "net": ZERO}
    )

    for entry in entries:
        d = entry.trade_date
        if period == "daily":
            key = (d.year, d.month, d.day)
        elif period == "weekly":
            # ISO week: (year, week_number)
            iso = d.isocalendar()
            key = (iso.year, iso.week)
        elif period == "monthly":
            key = (d.year, d.month)
        elif period == "quarterly":
            key = (d.year, (d.month - 1) // 3 + 1)
        else:  # annual
            key = (d.year,)

        bucket = buckets[key]
        bucket["inflows"] += entry.inflows
        bucket["outflows"] += entry.outflows
        bucket["net"] += entry.net

    results: list[dict[str, object]] = []
    for key in sorted(buckets):
        bucket = buckets[key]
        if period == "daily":
            period_start = period_end = date(*key)
        elif period == "weekly":
            year, week = key
            period_start = date.fromisocalendar(year, week, 1)
            period_end = date.fromisocalendar(year, week, 7)
        elif period == "monthly":
            year, month = key
            period_start = date(year, month, 1)
            last_day = monthrange(year, month)[1]
            period_end = date(year, month, last_day)
        elif period == "quarterly":
            year, quarter = key
            start_month = (quarter - 1) * 3 + 1
            period_start = date(year, start_month, 1)
            end_month = start_month + 2
            last_day = monthrange(year, end_month)[1]
            period_end = date(year, end_month, last_day)
        else:  # annual
            year = key[0]
            period_start = date(year, 1, 1)
            period_end = date(year, 12, 31)

        results.append(
            {
                "period_start": period_start,
                "period_end": period_end,
                "inflows": bucket["inflows"],
                "outflows": bucket["outflows"],
                "net": bucket["net"],
            }
        )
    return results
