"""Independent hand-derived golden tests for the FIFO cost-basis engine (D-022)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.services.cost_basis import LedgerEvent, compute_fifo_summary


def test_fifo_multiple_buys_and_partial_sell_with_fees():
    # Buy 10 @ 100 (+ 10 fee) = 1010 (101/unit)
    # Buy 10 @ 120 (+ 10 fee) = 1210 (121/unit)
    # Sell 12 @ 150 (- 15 fee - 5 tax) = 1780 net proceeds
    # Consumes: 10 from lot 1 (1010) + 2 from lot 2 (2 * 121 = 242) => 1252 cost
    # Realized P&L = 1780 - 1252 = 528
    # Remaining: 8 from lot 2 => 8 * 121 = 968
    events = [
        LedgerEvent(date(2026, 1, 10), "buy", Decimal("10"), Decimal("100"), fees_amount=Decimal("10")),
        LedgerEvent(date(2026, 2, 10), "buy", Decimal("10"), Decimal("120"), fees_amount=Decimal("10")),
        LedgerEvent(
            date(2026, 3, 10),
            "sell",
            Decimal("12"),
            Decimal("150"),
            fees_amount=Decimal("15"),
            taxes_amount=Decimal("5"),
        ),
    ]
    summary = compute_fifo_summary(events)
    assert summary.remaining_quantity == Decimal("8")
    assert summary.cost_basis_native == Decimal("968")
    assert summary.average_buy_price == Decimal("121")
    assert summary.realized_pnl_native == Decimal("528")
    assert summary.total_fees_native == Decimal("35")
    assert summary.total_taxes_native == Decimal("5")


def test_fifo_bonus_and_dividend_and_as_of_cutoff():
    events = [
        LedgerEvent(date(2026, 1, 1), "buy", Decimal("10"), Decimal("500")),
        LedgerEvent(date(2026, 2, 1), "bonus", Decimal("5"), Decimal("0")),
        LedgerEvent(
            date(2026, 2, 15),
            "dividend",
            Decimal("0"),
            Decimal("0"),
            gross_amount=Decimal("250"),
            taxes_amount=Decimal("25"),
        ),
        LedgerEvent(date(2026, 4, 1), "sell", Decimal("15"), Decimal("400")),
    ]
    mid = compute_fifo_summary(events, as_of=date(2026, 3, 1))
    assert mid.remaining_quantity == Decimal("15")
    assert mid.cost_basis_native == Decimal("5000")
    assert mid.dividends_native == Decimal("225")
    assert mid.realized_pnl_native == Decimal("0")

    end = compute_fifo_summary(events)
    assert end.remaining_quantity == Decimal("0")
    assert end.cost_basis_native == Decimal("0")
    assert end.average_buy_price is None
    assert end.realized_pnl_native == Decimal("1000")  # 6000 proceeds - 5000 cost
