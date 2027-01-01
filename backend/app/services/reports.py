"""Phase 5 report generation engine.

Every report reuses the same backend calculation services as the dashboard:
``app.services.valuation`` (valuation / holdings / cost basis), ``app.services.
cost_basis`` (FIFO realized P&L), ``app.services.analytics`` (XIRR/TWR) and
``app.services.tax`` (capital-gains tax). Nothing is recomputed in the route
layer and nothing is computed in the browser.

All monetary amounts are exact :class:`decimal.Decimal`. Export formats: CSV
(primary, always available), Excel and PDF (deferred when ``openpyxl`` /
``reportlab`` are not installed).
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.decimals import ensure_decimal, quantize_half_up
from app.core.errors import AppError
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.portfolio import Account, Instrument, Portfolio
from app.services.analytics import cashflow, twr, xirr
from app.services.cost_basis import LedgerEvent, compute_fifo_summary
from app.services.tax import (
    ASSET_CLASS_ALL,
    compute_capital_gains_tax,
    compute_dividend_tax,
    compute_tax_report,
)
from app.services.valuation import compute_valuation, compute_valuation_history

ZERO = Decimal("0")
HUNDRED = Decimal("100")
MONEY = "money"

INDIAN_FY_START_MONTH = 4
INDIAN_FY_START_DAY = 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _money(value: Decimal | int | str | None) -> Decimal | None:
    if value is None:
        return None
    return quantize_half_up(ensure_decimal(value), MONEY)


def _pct(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    if denominator is None or denominator <= ZERO:
        return None
    return quantize_half_up((numerator / denominator) * HUNDRED, MONEY)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _financial_year_date_range(financial_year: str) -> tuple[date, date]:
    """Return (from_date, to_date) for an India financial year 'YYYY-YY'."""
    parts = financial_year.split("-")
    if len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 2:
        raise AppError(422, "validation_error", "financial_year must be YYYY-YY")
    start_year = int(parts[0])
    end_year = int("20" + parts[1])
    return (
        date(start_year, INDIAN_FY_START_MONTH, INDIAN_FY_START_DAY),
        date(end_year, 3, 31),
    )


def _portfolio_transactions(
    db: Session,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
):
    stmt = select(Transaction).where(
        Transaction.user_id == user.id,
        Transaction.status == "posted",
    )
    if portfolio_id is not None:
        stmt = stmt.join(Transaction.account).where(
            Account.portfolio_id == portfolio_id
        )
    if from_date is not None:
        stmt = stmt.where(Transaction.trade_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(Transaction.trade_date <= to_date)
    return list(
        db.scalars(stmt.order_by(Transaction.trade_date, Transaction.created_at)).all()
    )


def _instrument_map(db: Session, ids) -> dict:
    if not ids:
        return {}
    rows = db.execute(
        select(
            Instrument.id, Instrument.asset_class, Instrument.name, Instrument.ticker
        ).where(Instrument.id.in_(list(ids)))
    ).all()
    return {r[0]: {"asset_class": r[1], "name": r[2], "ticker": r[3]} for r in rows}


# ---------------------------------------------------------------------------
# Portfolio overview
# ---------------------------------------------------------------------------


def generate_portfolio_report(
    db: Session,
    settings: Any,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
) -> dict:
    """Portfolio overview report using the dashboard valuation service."""
    valuation_date = to_date or _today()
    val = compute_valuation(
        db, settings, user, valuation_date=valuation_date, portfolio_id=portfolio_id
    )
    return {
        "report_type": "portfolio",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "valuation_date": valuation_date.isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "total_inr": _money(val.total_inr),
        "invested_inr": _money(val.invested_inr),
        "unrealized_pnl_inr": _money(val.unrealized_pnl_inr),
        "realized_pnl_inr": _money(val.realized_pnl_inr),
        "dividends_inr": _money(val.dividends_inr),
        "total_return_inr": _money(val.total_return_inr),
        "return_is_partial": val.return_is_partial,
        "unconverted_returns": [r.model_dump(mode="json") for r in val.unconverted_returns],
        "warnings": val.warnings,
        "total_is_partial": val.total_is_partial,
        "by_asset_class": [
            {
                "asset_class": b.asset_class,
                "total_inr": _money(b.total_inr),
                "allocation_pct": _money(b.allocation_pct),
                "total_is_partial": b.total_is_partial,
                "position_count": b.position_count,
            }
            for b in (val.by_asset_class or [])
        ],
        "by_account": [
            {
                "account_id": str(b.account_id),
                "account_label": b.account_label,
                "account_type": b.account_type,
                "total_inr": _money(b.total_inr),
                "allocation_pct": _money(b.allocation_pct),
            }
            for b in (val.by_account or [])
        ],
        "is_estimate": True,
        "disclaimer": "Valuation is a point-in-time estimate; stale/unpriced positions are flagged.",
    }


# ---------------------------------------------------------------------------
# Holdings
# ---------------------------------------------------------------------------


def generate_holdings_report(
    db: Session,
    settings: Any,
    user: User,
    *,
    portfolio_id=None,
) -> dict:
    """Current holdings report (latest priced positions)."""
    val = compute_valuation(
        db, settings, user, valuation_date=_today(), portfolio_id=portfolio_id
    )
    instrument_ids = [p.instrument_id for p in (val.positions or []) if p.instrument_id]
    inst_map = _instrument_map(db, instrument_ids)
    holdings = []
    total_value = ZERO
    for p in val.positions or []:
        if p.status != "priced" or p.value_inr is None:
            continue
        value_inr = ensure_decimal(p.value_inr)
        total_value += value_inr
        inst = inst_map.get(p.instrument_id, {}) if p.instrument_id else {}
        holdings.append(
            {
                "account_id": str(p.account_id) if p.account_id else None,
                "account_label": p.account_label,
                "instrument_id": str(p.instrument_id) if p.instrument_id else None,
                "instrument_name": p.instrument_name or inst.get("name"),
                "symbol": p.symbol or inst.get("ticker"),
                "asset_class": p.asset_class or inst.get("asset_class"),
                "quantity": _money(p.quantity),
                "currency": p.currency,
                "native_value": _money(p.native_value),
                "value_inr": _money(value_inr),
                "cost_basis_inr": _money(p.cost_basis_inr),
                "unrealized_pnl_inr": _money(p.unrealized_pnl_inr),
                "status": p.status,
                "is_stale": bool(p.is_stale),
                "warning": p.warning,
            }
        )
    holdings.sort(key=lambda h: h["value_inr"] or ZERO, reverse=True)
    return {
        "report_type": "holdings",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "total_value_inr": _money(total_value),
        "holdings": holdings,
        "is_estimate": True,
        "disclaimer": "Holdings reflect the latest available price/FX; unpriced positions are excluded from value.",
    }


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def generate_transaction_report(
    db: Session,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
) -> dict:
    """Transaction report for posted transactions in a date range."""
    txns = _portfolio_transactions(
        db, user, from_date=from_date, to_date=to_date, portfolio_id=portfolio_id
    )
    inst_ids = {t.instrument_id for t in txns if t.instrument_id}
    inst_map = _instrument_map(db, inst_ids)

    lines: list[dict] = []
    total_gross = ZERO
    total_fees = ZERO
    total_taxes = ZERO
    for t in txns:
        gross = ensure_decimal(t.gross_amount) if t.gross_amount is not None else ZERO
        fees = t.fees_amount or ZERO
        taxes = t.taxes_amount or ZERO
        net = (
            ensure_decimal(t.net_amount)
            if t.net_amount is not None
            else (
                gross - fees - taxes
                if t.transaction_type in ("sell", "transfer_out")
                else -(gross + fees + taxes)
            )
        )
        total_gross += gross
        total_fees += fees
        total_taxes += taxes
        inst = inst_map.get(t.instrument_id, {}) if t.instrument_id else {}
        lines.append(
            {
                "trade_date": t.trade_date.isoformat(),
                "transaction_type": t.transaction_type,
                "instrument_name": inst.get("name"),
                "symbol": inst.get("ticker"),
                "asset_class": inst.get("asset_class"),
                "quantity": _money(t.quantity),
                "unit_price": _money(t.unit_price),
                "gross_amount": _money(gross),
                "fees_amount": _money(fees),
                "taxes_amount": _money(taxes),
                "net_amount": _money(net),
                "currency": t.currency,
                "status": t.status,
            }
        )
    lines.sort(key=lambda l: l["trade_date"])
    return {
        "report_type": "transaction",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "from_date": from_date.isoformat() if from_date else None,
        "to_date": to_date.isoformat() if to_date else None,
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "total_transactions": len(lines),
        "total_gross": _money(total_gross),
        "total_fees": _money(total_fees),
        "total_taxes": _money(total_taxes),
        "transactions": lines,
        "is_estimate": False,
        "disclaimer": None,
    }


# ---------------------------------------------------------------------------
# Realized P&L
# ---------------------------------------------------------------------------


def generate_realized_pnl_report(
    db: Session,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
) -> dict:
    """Realized P&L report using the same FIFO cost-basis service as valuation."""
    as_of = to_date or _today()
    txns = _portfolio_transactions(
        db, user, from_date=from_date, to_date=as_of, portfolio_id=portfolio_id
    )

    by_instrument: dict[Any, list] = {}
    for t in txns:
        by_instrument.setdefault(t.instrument_id, []).append(t)
    inst_ids = {i for i in by_instrument if i is not None}
    inst_map = _instrument_map(db, inst_ids)

    realized_total = ZERO
    dividends_total = ZERO
    fees_total = ZERO
    taxes_total = ZERO
    lines: list[dict] = []
    for inst_id, events in by_instrument.items():
        ledger = [
            LedgerEvent(
                trade_date=e.trade_date,
                transaction_type=e.transaction_type,
                quantity=e.quantity or ZERO,
                unit_price=e.unit_price or ZERO,
                fees_amount=e.fees_amount or ZERO,
                taxes_amount=e.taxes_amount or ZERO,
                gross_amount=e.gross_amount,
            )
            for e in events
        ]
        summary = compute_fifo_summary(ledger, as_of=as_of)
        realized_total += summary.realized_pnl_native
        dividends_total += summary.dividends_native
        fees_total += summary.total_fees_native
        taxes_total += summary.total_taxes_native
        inst = inst_map.get(inst_id, {}) if inst_id else {}
        lines.append(
            {
                "instrument_id": str(inst_id) if inst_id else None,
                "instrument_name": inst.get("name"),
                "symbol": inst.get("ticker"),
                "asset_class": inst.get("asset_class"),
                "realized_pnl_native": _money(summary.realized_pnl_native),
                "dividends_native": _money(summary.dividends_native),
                "total_fees_native": _money(summary.total_fees_native),
                "total_taxes_native": _money(summary.total_taxes_native),
                "remaining_quantity": _money(summary.remaining_quantity),
                "cost_basis_native": _money(summary.cost_basis_native),
            }
        )
    lines.sort(key=lambda l: l["symbol"] or "")
    return {
        "report_type": "realized_pnl",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "as_of": as_of.isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "realized_pnl_inr": _money(realized_total),
        "dividends_inr": _money(dividends_total),
        "total_fees_inr": _money(fees_total),
        "total_taxes_inr": _money(taxes_total),
        "net_realized_inr": _money(
            realized_total + dividends_total - fees_total - taxes_total
        ),
        "by_instrument": lines,
        "is_estimate": True,
        "disclaimer": "Realized P&L uses FIFO cost basis and is stated in the position currency; FX conversion uses the dashboard valuation service.",
    }


# ---------------------------------------------------------------------------
# Unrealized P&L
# ---------------------------------------------------------------------------


def generate_unrealized_pnl_report(
    db: Session,
    settings: Any,
    user: User,
    *,
    portfolio_id=None,
) -> dict:
    """Unrealized P&L report from current valuation positions."""
    val = compute_valuation(
        db, settings, user, valuation_date=_today(), portfolio_id=portfolio_id
    )
    total_value = ZERO
    total_cost = ZERO
    total_unrealized = ZERO
    lines: list[dict] = []
    for p in val.positions or []:
        if p.status != "priced" or p.value_inr is None:
            continue
        value_inr = ensure_decimal(p.value_inr)
        cost_inr = (
            ensure_decimal(p.cost_basis_inr) if p.cost_basis_inr is not None else ZERO
        )
        unreal = (
            ensure_decimal(p.unrealized_pnl_inr)
            if p.unrealized_pnl_inr is not None
            else ZERO
        )
        total_value += value_inr
        total_cost += cost_inr
        total_unrealized += unreal
        lines.append(
            {
                "instrument_id": str(p.instrument_id) if p.instrument_id else None,
                "instrument_name": p.instrument_name,
                "symbol": p.symbol,
                "asset_class": p.asset_class,
                "quantity": _money(p.quantity),
                "value_inr": _money(value_inr),
                "cost_basis_inr": _money(cost_inr),
                "unrealized_pnl_inr": _money(unreal),
                "unrealized_pnl_pct": _money(p.unrealized_pnl_pct),
                "is_stale": bool(p.is_stale),
            }
        )
    lines.sort(key=lambda l: l["value_inr"] or ZERO, reverse=True)
    return {
        "report_type": "unrealized_pnl",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "current_value_inr": _money(total_value),
        "invested_inr": _money(total_cost),
        "unrealized_pnl_inr": _money(total_unrealized),
        "unrealized_pnl_pct": _money(_pct(total_unrealized, total_cost)),
        "by_position": lines,
        "is_estimate": True,
        "disclaimer": "Unrealized P&L is marked to the latest available price; not realized until sold.",
    }


# ---------------------------------------------------------------------------
# XIRR / TWR
# ---------------------------------------------------------------------------


def generate_xirr_twr_report(
    db: Session,
    settings: Any,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
) -> dict:
    """XIRR/TWR report. XIRR uses posted cash flows plus terminal valuation."""
    end_date = to_date or _today()
    start_date = from_date
    txns = _portfolio_transactions(
        db, user, from_date=start_date, to_date=end_date, portfolio_id=portfolio_id
    )

    entries = cashflow.build_cash_flow_series(txns)
    flows = [(e.trade_date, e.net) for e in entries if e.net != ZERO]

    xirr_value = None
    xirr_percent = None
    date_range_days = None
    terminal_value = None

    try:
        val = compute_valuation(
            db, settings, user, valuation_date=end_date, portfolio_id=portfolio_id
        )
        terminal_value = ensure_decimal(val.total_inr)
    except AppError:
        terminal_value = None

    if terminal_value is not None:
        xirr_flows = list(flows)
        xirr_flows.append((end_date, terminal_value))
        try:
            rate = xirr.compute_xirr(xirr_flows)
            xirr_value = rate
            xirr_percent = rate * HUNDRED
            first_date = xirr_flows[0][0]
            date_range_days = (xirr_flows[-1][0] - first_date).days
        except AppError:
            xirr_value = None

    twr_value = None
    twr_percent = None
    try:
        history_start = start_date or (end_date - timedelta(days=365))
        history = compute_valuation_history(
            db,
            settings,
            user,
            from_date=history_start,
            to_date=end_date,
            portfolio_id=portfolio_id,
        )
        points = history.points or []
        if len(points) >= 2:
            sub_returns = []
            for i in range(1, len(points)):
                prev = ensure_decimal(points[i - 1].total_inr)
                curr = ensure_decimal(points[i].total_inr)
                if prev > ZERO:
                    sub_returns.append(curr / prev - ONE)
            if sub_returns:
                twr_value = twr.compute_twr(sub_returns)
                twr_percent = twr_value * HUNDRED
    except AppError:
        twr_value = None

    return {
        "report_type": "xirr_twr",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "from_date": start_date.isoformat() if start_date else None,
        "to_date": end_date.isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "xirr": _money(xirr_value),
        "xirr_percent": _money(xirr_percent),
        "twr": _money(twr_value),
        "twr_percent": _money(twr_percent),
        "date_range_days": date_range_days,
        "terminal_value_inr": _money(terminal_value),
        "cash_flow_count": len(flows),
        "is_estimate": True,
        "disclaimer": "XIRR/TWR are estimates requiring sufficient dated cash flows and valuation points.",
    }


# ---------------------------------------------------------------------------
# Dividend income
# ---------------------------------------------------------------------------


def generate_dividend_income_report(
    db: Session,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
) -> dict:
    """Dividend / interest income report."""
    txns = _portfolio_transactions(
        db, user, from_date=from_date, to_date=to_date, portfolio_id=portfolio_id
    )
    inst_ids = {t.instrument_id for t in txns if t.instrument_id}
    inst_map = _instrument_map(db, inst_ids)

    by_asset: dict[str, dict[str, Any]] = {}
    total = ZERO
    for t in txns:
        if t.transaction_type not in ("dividend", "interest"):
            continue
        gross = ensure_decimal(t.gross_amount) if t.gross_amount is not None else ZERO
        net_income = gross - (t.taxes_amount or ZERO) - (t.fees_amount or ZERO)
        total += net_income
        inst = inst_map.get(t.instrument_id, {}) if t.instrument_id else {}
        ac = inst.get("asset_class") or "other"
        bucket = by_asset.setdefault(
            ac, {"asset_class": ac, "total_inr": ZERO, "count": 0}
        )
        bucket["total_inr"] = bucket["total_inr"] + net_income
        bucket["count"] = int(bucket["count"]) + 1
    for b in by_asset.values():
        b["total_inr"] = _money(b["total_inr"])

    return {
        "report_type": "dividend_income",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "from_date": from_date.isoformat() if from_date else None,
        "to_date": to_date.isoformat() if to_date else None,
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "total_dividend_income_inr": _money(total),
        "by_asset_class": sorted(
            by_asset.values(), key=lambda b: b["total_inr"], reverse=True
        ),
        "is_estimate": True,
        "disclaimer": "Income figures use recorded gross amounts and withheld taxes; tax treatment varies by asset class.",
    }


# ---------------------------------------------------------------------------
# Asset allocation
# ---------------------------------------------------------------------------


def generate_asset_allocation_report(
    db: Session,
    settings: Any,
    user: User,
    *,
    portfolio_id=None,
) -> dict:
    """Asset allocation report from the dashboard valuation breakdown."""
    val = compute_valuation(
        db, settings, user, valuation_date=_today(), portfolio_id=portfolio_id
    )
    total = ZERO
    allocation = []
    for b in val.by_asset_class or []:
        total_inr = ensure_decimal(b.total_inr) if b.total_inr is not None else ZERO
        total += total_inr
        allocation.append(
            {
                "asset_class": b.asset_class,
                "total_inr": _money(total_inr),
                "allocation_pct": _money(b.allocation_pct),
                "position_count": b.position_count,
            }
        )
    for a in allocation:
        if total > ZERO:
            a["allocation_pct"] = _money(
                (ensure_decimal(a["total_inr"]) / total) * HUNDRED
            )
    allocation.sort(key=lambda a: a["total_inr"], reverse=True)
    return {
        "report_type": "asset_allocation",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "total_inr": _money(total),
        "allocation": allocation,
        "is_estimate": True,
        "disclaimer": "Allocation is based on the latest available market values; unpriced positions are excluded.",
    }


# ---------------------------------------------------------------------------
# Benchmark
# ---------------------------------------------------------------------------


def generate_benchmark_report(
    db: Session,
    settings: Any,
    user: User,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id=None,
) -> dict:
    """Benchmark comparison report.

    Portfolio return comes from the dashboard valuation series. Benchmark data
    is only included when a verified free source is configured; otherwise the
    benchmark fields are null rather than fabricating data.
    """
    end_date = to_date or _today()
    start_date = from_date or (end_date - timedelta(days=365))
    portfolio_return = None
    try:
        history = compute_valuation_history(
            db,
            settings,
            user,
            from_date=start_date,
            to_date=end_date,
            portfolio_id=portfolio_id,
        )
        points = history.points or []
        if len(points) < 2:
            raise AppError(422, "insufficient_data", "Need at least 2 valuation points")
        first = ensure_decimal(points[0].total_inr)
        last = ensure_decimal(points[-1].total_inr)
        if first <= ZERO:
            raise AppError(
                422, "insufficient_data", "Initial portfolio value must be positive"
            )
        portfolio_return = (last - first) / first
    except AppError:
        portfolio_return = None

    return {
        "report_type": "benchmark",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "from_date": start_date.isoformat(),
        "to_date": end_date.isoformat(),
        "portfolio_id": str(portfolio_id) if portfolio_id else None,
        "benchmark_code": None,
        "portfolio_return_pct": _money(portfolio_return * HUNDRED)
        if portfolio_return is not None
        else None,
        "benchmark_return_pct": None,
        "relative_performance_pct": None,
        "growth_pairs": [],
        "is_estimate": True,
        "disclaimer": "Benchmark comparison requires a verified free data source; none is fabricated.",
    }


# ---------------------------------------------------------------------------
# Tax report (capital gains)
# ---------------------------------------------------------------------------


def generate_tax_report(
    db: Session,
    user: User,
    *,
    financial_year: str,
) -> dict:
    """Capital-gains tax report for an India financial year.

    Uses versioned tax rules for the given financial year only — current rules
    are never applied to prior years.
    """
    from_date, to_date = _financial_year_date_range(financial_year)
    txns = _portfolio_transactions(db, user, from_date=from_date, to_date=to_date)
    report = compute_tax_report(
        txns, from_date=from_date, to_date=to_date, financial_year=financial_year, db=db
    )
    return {
        "report_type": "tax",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "financial_year": financial_year,
        "from_date": from_date.isoformat(),
        "to_date": to_date.isoformat(),
        "total_stcg_gain": _money(report["total_stcg_gain"]),
        "total_ltcg_gain": _money(report["total_ltcg_gain"]),
        "total_dividend": _money(report["total_dividend"]),
        "total_stcg_tax": _money(report["total_stcg_tax"]),
        "total_ltcg_tax": _money(report["total_ltcg_tax"]),
        "total_dividend_tax": _money(report["total_dividend_tax"]),
        "total_tax_payable": _money(report["total_tax_payable"]),
        "line_items": [
            {
                "trade_date": (
                    li["sell_date"].isoformat() if li["sell_date"] else None
                ),
                "instrument_id": None,
                "symbol": None,
                "asset_class": li.get("asset_class"),
                "transaction_type": li.get("classification", "stcg"),
                "gain_amount": _money(li["gain_amount"]),
                "holding_period_days": li.get("holding_period_days"),
                "classification": li.get("classification"),
                "tax_payable": _money(li["tax_payable"]),
            }
            for li in report["line_items"]
        ],
        "is_estimate": True,
        "disclaimer": report["disclaimer"],
    }


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def _report_rows(report: dict) -> list[dict[str, Any]]:
    """Flatten a report dict into CSV rows."""
    rows: list[dict[str, Any]] = []
    summary = {k: v for k, v in report.items() if not isinstance(v, list)}
    for key in (
        "holdings",
        "transactions",
        "by_instrument",
        "by_position",
        "by_asset_class",
        "allocation",
        "line_items",
        "growth_pairs",
    ):
        items = report.get(key)
        if isinstance(items, list):
            for item in items:
                row = dict(summary)
                row.update(item)
                rows.append(row)
    if not rows:
        rows.append(dict(summary))
    return rows


def export_csv(report: dict, filename: str | None = None) -> str:
    """Serialize a report to CSV (always available)."""
    if filename is None:
        filename = f"{report.get('report_type', 'report')}.csv"
    rows = _report_rows(report)
    if not rows:
        rows.append({})
    fieldnames: list[str] = []
    for row in rows:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        clean: dict[str, Any] = {}
        for k, v in row.items():
            if isinstance(v, Decimal):
                clean[k] = format(v, "f")
            elif isinstance(v, (date, datetime)):
                clean[k] = v.isoformat()
            elif v is None:
                clean[k] = ""
            else:
                clean[k] = v
        writer.writerow(clean)
    return buf.getvalue()


def _require_library(library: str, install_name: str):
    try:
        __import__(library)
    except ModuleNotFoundError as exc:
        raise AppError(
            501,
            "export_format_unavailable",
            f"{install_name} export is not available: the '{library}' library "
            "is not installed. Install it or use CSV export instead.",
        ) from exc


def export_excel(report: dict, filename: str | None = None) -> bytes:
    """Serialize a report to Excel (deferred: requires openpyxl)."""
    _require_library("openpyxl", "Excel")
    from openpyxl import Workbook  # type: ignore

    if filename is None:
        filename = f"{report.get('report_type', 'report')}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = report.get("report_type", "report")
    rows = _report_rows(report)
    if not rows:
        rows.append({})
    fieldnames: list[str] = []
    for row in rows:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)
    ws.append(fieldnames)
    for row in rows:
        ws.append([row.get(k) for k in fieldnames])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_pdf(report: dict, filename: str | None = None) -> bytes:
    """Serialize a report to PDF (deferred: requires reportlab)."""
    _require_library("reportlab", "PDF")
    from reportlab.lib.pagesizes import A4  # type: ignore
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle  # type: ignore
    from reportlab.lib import colors  # type: ignore

    if filename is None:
        filename = f"{report.get('report_type', 'report')}.pdf"
    rows = _report_rows(report)
    if not rows:
        rows.append({})
    fieldnames: list[str] = []
    for row in rows:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)
    data = [fieldnames]
    for row in rows:
        data.append([str(row.get(k, "")) for k in fieldnames])
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    table = Table(data)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ]
        )
    )
    doc.build([table])
    return buf.getvalue()


__all__ = [
    "generate_portfolio_report",
    "generate_holdings_report",
    "generate_transaction_report",
    "generate_realized_pnl_report",
    "generate_unrealized_pnl_report",
    "generate_xirr_twr_report",
    "generate_dividend_income_report",
    "generate_asset_allocation_report",
    "generate_benchmark_report",
    "generate_tax_report",
    "export_csv",
    "export_excel",
    "export_pdf",
]
