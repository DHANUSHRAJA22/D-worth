"""Analytics API routes (Phase 2+).

XIRR, TWR, cash-flow analysis, historical portfolio valuation, and Phase 4
MF SIP analytics, MF allocation, dividend income, stock-level P&L, dividend
history and corporate-action application endpoints. All financial
calculations are performed server-side with exact Decimal arithmetic.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db, get_app_settings
from app.core.config import Settings
from app.core.decimals import (
    PrecisionError,
    quantize_half_up,
    quantize_for_storage,
)
from app.core.errors import AppError
from app.core.service_bridge import (
    import_service_symbol,
    invoke_by_signature,
    result_value,
)
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.market import FxRate, MarketInstrument
from app.models.portfolio import Account, Portfolio
from app.services.analytics import (
    cashflow,
    dividends as dividends_service,
    mf,
    sip,
    stock_analytics,
    twr,
    xirr,
)
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr
from app.schemas.valuation import UnconvertedReturnOut
from app.services.corporate_actions import (
    apply_bonus,
    apply_merger,
    apply_reverse_split,
    apply_split,
)
from app.services.valuation import compute_valuation, compute_valuation_history
from app.schemas.analytics import (
    CategoryAllocationRequest,
    CategoryAllocationResponse,
    DividendIncomeRequest,
    DividendIncomeResponse,
    DividendYieldOnCostRequest,
    DividendYieldOnCostResponse,
    FifoSummaryInput,
    IncomeByAssetEntry,
    IncomeByAssetResponse,
    MfAllocationRequest,
    MfAllocationResponse,
    CorporateActionApplyRequest,
    CorporateActionApplyResponse,
    SipFlowItem,
    SipLumpsumEquivalentRequest,
    SipLumpsumEquivalentResponse,
    SipXirrRequest,
    SipXirrResponse,
    StockPnlRequest,
    StockPnlResponse,
)
from app.schemas.transactions import TransactionOut

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
DAYS_PER_YEAR = Decimal("365")

router = APIRouter(
    prefix="/analytics", tags=["analytics"], dependencies=[Depends(enforce_csrf)]
)


# ---------------------------------------------------------------------------
# Request/response schemas (local, ad-hoc shapes)
# ---------------------------------------------------------------------------


class CashFlowItem(BaseModel):
    """One dated cash flow for XIRR calculation."""

    model_config = ConfigDict(extra="forbid")

    flow_date: date = Field(..., description="Cash flow date (ISO 8601)")
    amount: DecimalInput = Field(
        ..., description="Signed amount: negative = outflow, positive = inflow"
    )


class XirrRequest(BaseModel):
    """Request to compute XIRR from dated cash flows."""

    model_config = ConfigDict(extra="forbid")

    flows: list[CashFlowItem] = Field(..., min_length=2, max_length=10000)
    guess: DecimalInput | None = Field(
        default=Decimal("0.1"), ge=-Decimal("0.99"), le=Decimal("10")
    )
    tolerance: DecimalInput | None = Field(default=Decimal("1e-10"), gt=Decimal("0"))
    max_iterations: int | None = Field(default=100, ge=1, le=10000)


class XirrResponse(BaseModel):
    """XIRR computation result."""

    model_config = ConfigDict(extra="forbid")

    xirr: DecimalStr = Field(
        ..., description="Effective annual rate as decimal fraction (e.g. 0.10 = 10%)"
    )
    xirr_percent: DecimalStr = Field(
        ..., description="Effective annual rate as percentage"
    )
    npv_at_solution: DecimalStr = Field(
        ..., description="Net present value at the solved rate (should be ~0)"
    )
    flows_count: int = Field(..., description="Number of cash flows used")
    date_range_days: int = Field(..., description="Days between first and last flow")


class CashFlowPoint(BaseModel):
    """One point in a cash-flow time series."""

    model_config = ConfigDict(extra="forbid")

    period: str
    inflows: DecimalStr
    outflows: DecimalStr
    net: DecimalStr
    running_balance: DecimalStr


class CashFlowTotals(BaseModel):
    """Aggregate cash-flow totals for the statement."""

    model_config = ConfigDict(extra="forbid")

    inflows: DecimalStr
    outflows: DecimalStr
    net: DecimalStr


class CashFlowResponse(BaseModel):
    """Cash-flow statement response."""

    model_config = ConfigDict(extra="forbid")

    group_by: str
    points: list[CashFlowPoint]
    totals: CashFlowTotals
    is_partial: bool = False
    warnings: list[str] = Field(default_factory=list)


class TwrRequest(BaseModel):
    """Request to compute TWR from sub-period returns."""

    model_config = ConfigDict(extra="forbid")

    sub_period_returns: list[DecimalInput] = Field(..., min_length=1, max_length=10000)


class TwrResponse(BaseModel):
    """TWR computation result."""

    model_config = ConfigDict(extra="forbid")

    twr: DecimalStr = Field(..., description="Time-weighted return as decimal fraction")
    twr_percent: DecimalStr = Field(
        ..., description="Time-weighted return as percentage"
    )
    sub_period_count: int = Field(..., description="Number of sub-periods linked")


class AnalyticsSummary(BaseModel):
    """Combined analytics summary for a portfolio over a date range.

    Includes valuation totals plus optional XIRR and risk metrics. Risk
    metrics are reported as null (with warnings) when there is insufficient
    data, never as a 500 error.
    """

    model_config = ConfigDict(extra="forbid")

    valuation_date: date
    generated_at: datetime
    total_inr: DecimalStr
    invested_inr: OptionalDecimalStr
    unrealized_pnl_inr: OptionalDecimalStr
    realized_pnl_inr: OptionalDecimalStr
    dividends_inr: OptionalDecimalStr
    total_return_inr: OptionalDecimalStr
    return_is_partial: bool
    unconverted_returns: list[UnconvertedReturnOut]
    xirr: OptionalDecimalStr = Field(
        default=None, description="XIRR if terminal valuation available, else null"
    )
    xirr_percent: OptionalDecimalStr = Field(
        default=None, description="XIRR as percentage, else null"
    )
    twr: OptionalDecimalStr = Field(
        default=None, description="Time-weighted return, else null"
    )
    twr_percent: OptionalDecimalStr = Field(
        default=None, description="Time-weighted return as percentage, else null"
    )
    volatility_pct: str | None = Field(
        default=None, description="Annualized volatility as percentage string"
    )
    max_drawdown_pct: str | None = Field(
        default=None, description="Maximum drawdown as percentage string"
    )
    sharpe_ratio: str | None = Field(default=None, description="Sharpe ratio as string")
    concentration_pct: str | None = Field(
        default=None, description="Top-5 concentration as percentage string"
    )
    herfindahl: str | None = Field(
        default=None, description="Herfindahl index as string"
    )
    warnings: list[str] = Field(default_factory=list)


class SipXirrPercentageResponse(BaseModel):
    """SIP XIRR as a percentage."""

    model_config = ConfigDict(extra="forbid")

    xirr_percent: DecimalStr


class DividendHistoryRequest(BaseModel):
    """Request for dividend history per stock."""

    model_config = ConfigDict(extra="forbid")

    instrument_ids: list[str] | None = Field(default=None, max_length=1000)
    from_date: date | None = None
    to_date: date | None = None


class DividendHistoryResponse(BaseModel):
    """Dividend history per instrument (dates/amounts as strings)."""

    model_config = ConfigDict(extra="forbid")

    history: dict[str, list[dict]]


# ---------------------------------------------------------------------------
# XIRR endpoint
# ---------------------------------------------------------------------------


@router.post("/xirr", response_model=XirrResponse)
def compute_xirr_endpoint(
    payload: XirrRequest,
    user: User = Depends(get_current_user),
) -> XirrResponse:
    """Compute XIRR from dated cash flows.

    All flows must be dated and signed. Negative amounts represent money
    out of the investor's pocket (buys, fees); positive amounts represent
    money received (sells, dividends taken as cash, terminal value).

    The terminal portfolio value must be included as the final positive
    flow for a closed XIRR computation.
    """
    # Sort flows by date before solver/NPV/date_range
    flows = sorted(
        ((item.flow_date, item.amount) for item in payload.flows),
        key=lambda item: item[0],
    )

    try:
        rate = xirr.compute_xirr(
            flows,
            guess=payload.guess if payload.guess is not None else Decimal("0.1"),
            tolerance=(
                payload.tolerance if payload.tolerance is not None else Decimal("1e-10")
            ),
            max_iterations=(
                payload.max_iterations if payload.max_iterations is not None else 100
            ),
        )
    except AppError as exc:
        if exc.code in ("xirr_insufficient_data", "xirr_same_date"):
            raise AppError(422, "insufficient_data", exc.message) from exc
        if exc.code == "xirr_no_sign_change":
            raise AppError(422, "no_sign_change", exc.message) from exc
        if exc.code == "xirr_non_convergent":
            raise AppError(422, "no_convergence", exc.message) from exc
        raise

    # Verify NPV ≈ 0 at the solution (using sorted flows)
    first_day = flows[0][0]
    npv = sum(
        amount
        * (ONE + rate) ** (Decimal(-(flow_date - first_day).days) / DAYS_PER_YEAR)
        for flow_date, amount in flows
    )

    date_range_days = (flows[-1][0] - flows[0][0]).days

    return XirrResponse(
        xirr=rate,
        xirr_percent=rate * HUNDRED,
        npv_at_solution=npv,
        flows_count=len(flows),
        date_range_days=date_range_days,
    )


# ---------------------------------------------------------------------------
# TWR endpoint
# ---------------------------------------------------------------------------


@router.post("/twr", response_model=TwrResponse)
def compute_twr_endpoint(
    payload: TwrRequest,
    user: User = Depends(get_current_user),
) -> TwrResponse:
    """Compute Time-Weighted Return from sub-period returns.

    Links sub-period returns geometrically, removing the effect of external
    cash-flow timing.
    """
    returns = payload.sub_period_returns
    try:
        rate = twr.compute_twr(returns)
    except twr.TwrInsufficientData as exc:
        raise AppError(422, "insufficient_data", str(exc)) from exc
    except twr.TwrDomainError as exc:
        raise AppError(422, "domain_error", str(exc)) from exc

    return TwrResponse(
        twr=rate,
        twr_percent=rate * HUNDRED,
        sub_period_count=len(returns),
    )


# ---------------------------------------------------------------------------
# Cash-flow endpoint
# ---------------------------------------------------------------------------


class CashFlowQueryParams(BaseModel):
    """Query parameters for the cash-flow statement."""

    model_config = ConfigDict(extra="forbid")

    from_date: date | None = None
    to_date: date | None = None
    portfolio_id: uuid.UUID | None = None
    group_by: str = Field(
        default="monthly", pattern="^(daily|weekly|monthly|quarterly|annual)$"
    )


@router.get("/cash-flow", response_model=CashFlowResponse)
def get_cash_flow_endpoint(
    query: CashFlowQueryParams = Depends(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CashFlowResponse:
    """Build a cash-flow statement from posted transactions.

    Groups transactions by period and separates inflows from outflows, with a
    running cash balance. All amounts are Decimal end to end.
    Converts foreign currency amounts to INR using stored FxRate only.
    Missing FX rates exclude the transaction with a warning (is_partial=true).
    """
    from app.models.ledger import Transaction as _Transaction

    stmt = select(_Transaction).where(
        _Transaction.user_id == user.id,
        _Transaction.status == "posted",
    )
    if query.from_date is not None:
        stmt = stmt.where(_Transaction.trade_date >= query.from_date)
    if query.to_date is not None:
        stmt = stmt.where(_Transaction.trade_date <= query.to_date)
    if query.portfolio_id is not None:
        from app.models.portfolio import Account as _Account

        stmt = stmt.join(_Transaction.account).where(
            _Transaction.account.has(portfolio_id=query.portfolio_id)
        )

    transactions = list(
        db.scalars(
            stmt.order_by(_Transaction.trade_date, _Transaction.created_at)
        ).all()
    )

    # Build daily INR amounts with FX conversion at transaction level
    daily_inr: dict[date, dict[str, Decimal]] = {}
    fx_warnings: set[str] = set()
    is_partial = False

    for t in transactions:
        trade_date = t.trade_date

        ttype = t.transaction_type
        quantity = t.quantity if t.quantity is not None else ZERO
        unit_price = t.unit_price if t.unit_price is not None else ZERO
        gross = t.gross_amount if t.gross_amount is not None else quantity * unit_price
        fees = t.fees_amount if t.fees_amount is not None else ZERO
        taxes = t.taxes_amount if t.taxes_amount is not None else ZERO

        amount = cashflow._signed_amount(
            ttype, gross, quantity, unit_price, fees, taxes
        )

        # Convert to INR using stored FxRate
        txn_currency = t.currency or "INR"
        if txn_currency != "INR":
            fx_rate = db.scalar(
                select(FxRate.rate)
                .where(
                    FxRate.base_currency == txn_currency,
                    FxRate.quote_currency == "INR",
                    FxRate.rate_date <= trade_date,
                )
                .order_by(FxRate.rate_date.desc())
            )
            if fx_rate is None:
                fx_warnings.add(
                    f"No FX rate for {txn_currency}/INR on or before {trade_date}"
                )
                is_partial = True
                continue  # Skip this transaction
            amount = amount * fx_rate

        bucket = daily_inr.setdefault(trade_date, {"inflows": ZERO, "outflows": ZERO})
        if amount >= ZERO:
            bucket["inflows"] += amount
        else:
            bucket["outflows"] += abs(amount)

    # Build daily CashFlowEntry with running balance
    sorted_dates = sorted(daily_inr.keys())
    daily_entries = []
    running = ZERO
    for trade_date in sorted_dates:
        bucket = daily_inr[trade_date]
        inflows = bucket["inflows"]
        outflows = bucket["outflows"]
        net = inflows - outflows
        running += net
        daily_entries.append(
            cashflow.CashFlowEntry(
                trade_date=trade_date,
                inflows=inflows,
                outflows=outflows,
                net=net,
                running_balance=running,
            )
        )

    # Group by period
    grouped = cashflow.group_by_period(daily_entries, period=query.group_by)

    points = [
        CashFlowPoint(
            period=g["period_start"].isoformat(),
            inflows=g["inflows"],
            outflows=g["outflows"],
            net=g["net"],
            running_balance=ZERO,  # Will compute below
        )
        for g in grouped
    ]

    # Compute running balance across grouped points
    running = ZERO
    for point in points:
        running += point.net
        point.running_balance = running

    total_inflows = sum((p.inflows for p in points), ZERO)
    total_outflows = sum((p.outflows for p in points), ZERO)

    if fx_warnings:
        warnings_list = sorted(fx_warnings)
    else:
        warnings_list = []

    return CashFlowResponse(
        group_by=query.group_by,
        points=points,
        totals=CashFlowTotals(
            inflows=total_inflows,
            outflows=total_outflows,
            net=total_inflows - total_outflows,
        ),
        is_partial=is_partial,
        warnings=warnings_list,
    )


# ---------------------------------------------------------------------------
# SIP XIRR endpoints
# ---------------------------------------------------------------------------


@router.post("/sip/xirr", response_model=SipXirrResponse)
def sip_xirr_endpoint(
    payload: SipXirrRequest,
    user: User = Depends(get_current_user),
) -> SipXirrResponse:
    """SIP XIRR from dated installments.

    Installments are negative flows, the terminal portfolio value is the
    final positive flow. Irregular dates, missed installments and partial
    withdrawals are handled natively.
    """
    flows = [(item.flow_date, item.amount) for item in payload.flows]
    # Sort by date
    flows = sorted(flows, key=lambda x: x[0])
    rate = sip.compute_sip_xirr(flows, guess=payload.guess or Decimal("0.1"))

    # Compute NPV at solution
    first_day = flows[0][0]
    npv = sum(
        amount
        * (ONE + rate) ** (Decimal(-(flow_date - first_day).days) / DAYS_PER_YEAR)
        for flow_date, amount in flows
    )

    date_range_days = (flows[-1][0] - flows[0][0]).days

    return SipXirrResponse(
        xirr=rate,
        xirr_percent=rate * HUNDRED,
        npv_at_solution=npv,
        flows_count=len(flows),
        date_range_days=date_range_days,
    )


@router.post("/sip/xirr-percentage", response_model=SipXirrPercentageResponse)
def sip_xirr_percentage_endpoint(
    payload: SipXirrRequest,
    user: User = Depends(get_current_user),
) -> SipXirrPercentageResponse:
    """SIP XIRR expressed as a percentage."""
    flows = [(item.flow_date, item.amount) for item in payload.flows]
    flows = sorted(flows, key=lambda x: x[0])
    rate = sip.compute_sip_xirr_percentage(flows)
    return SipXirrPercentageResponse(xirr_percent=rate)


@router.post("/sip/lumpsum-equivalent", response_model=SipLumpsumEquivalentResponse)
def sip_lumpsum_equivalent_endpoint(
    payload: SipLumpsumEquivalentRequest,
    user: User = Depends(get_current_user),
) -> SipLumpsumEquivalentResponse:
    """Lumpsum at start_date equivalent to the SIP corpus at end_date."""
    flows = [(item.flow_date, item.amount) for item in payload.sip_flows]
    flows = sorted(flows, key=lambda x: x[0])
    result = sip.compute_sip_lumpsum_equivalent(
        flows, payload.lumpsum_amount, payload.start_date, payload.end_date
    )
    return SipLumpsumEquivalentResponse(
        equivalent_lumpsum=result.equivalent_lumpsum,
        sip_terminal_value=result.sip_terminal_value,
        lumpsum_terminal_value=result.lumpsum_terminal_value,
        difference=result.difference,
    )


# ---------------------------------------------------------------------------
# MF allocation endpoints
# ---------------------------------------------------------------------------


@router.post("/mf/allocation", response_model=MfAllocationResponse)
def mf_allocation_endpoint(
    payload: MfAllocationRequest,
    user: User = Depends(get_current_user),
) -> MfAllocationResponse:
    """Category-wise MF allocation (equity, debt, hybrid, ...)."""
    entries = mf.compute_mf_allocation(payload.holdings)
    total = sum((entry.value for entry in entries), ZERO)
    return MfAllocationResponse(total=total, allocations=entries)


@router.post("/mf/category-allocation", response_model=CategoryAllocationResponse)
def mf_category_allocation_endpoint(
    payload: CategoryAllocationRequest,
    user: User = Depends(get_current_user),
) -> CategoryAllocationResponse:
    """Group positions by MF category (raw totals)."""
    allocation = mf.compute_category_allocation(payload.positions)
    return CategoryAllocationResponse(allocation=dict(allocation))


# ---------------------------------------------------------------------------
# Dividend income endpoints
# ---------------------------------------------------------------------------


@router.post("/dividends/income", response_model=DividendIncomeResponse)
def dividends_income_endpoint(
    payload: DividendIncomeRequest,
    user: User = Depends(get_current_user),
) -> DividendIncomeResponse:
    """Dividend/interest income over a date range, confirmed vs estimated."""
    summary = dividends_service.compute_dividend_income(
        payload.transactions,
        from_date=payload.from_date,
        to_date=payload.to_date,
        estimated=payload.estimated,
    )
    return DividendIncomeResponse(
        confirmed=summary.confirmed, estimated=summary.estimated, total=summary.total
    )


@router.post("/dividends/by-asset", response_model=IncomeByAssetResponse)
def dividends_by_asset_endpoint(
    payload: DividendIncomeRequest,
    user: User = Depends(get_current_user),
) -> IncomeByAssetResponse:
    """Dividend/interest income grouped by instrument key."""
    by_asset = dividends_service.compute_income_by_asset(payload.transactions)
    return IncomeByAssetResponse(
        by_asset=[
            IncomeByAssetEntry(instrument_key=key, income=value)
            for key, value in sorted(by_asset.items())
        ]
    )


@router.post("/dividends/yield-on-cost", response_model=DividendYieldOnCostResponse)
def dividend_yield_on_cost_endpoint(
    payload: DividendYieldOnCostRequest,
    user: User = Depends(get_current_user),
) -> DividendYieldOnCostResponse:
    """Dividend yield on cost = total dividends / total cost invested."""
    yield_on_cost = dividends_service.compute_dividend_yield_on_cost(
        {"cost_basis": payload.cost_basis}, payload.dividends
    )
    total_dividends = sum(payload.dividends, ZERO)
    return DividendYieldOnCostResponse(
        yield_on_cost=yield_on_cost,
        yield_on_cost_percent=yield_on_cost * HUNDRED,
        total_dividends=total_dividends,
        cost_basis=payload.cost_basis,
    )


# ---------------------------------------------------------------------------
# Stock-level P&L endpoint
# ---------------------------------------------------------------------------


@router.post("/stock/pnl", response_model=StockPnlResponse)
def stock_pnl_endpoint(
    payload: StockPnlRequest,
    user: User = Depends(get_current_user),
) -> StockPnlResponse:
    """Realized/unrealized P&L for one stock from FIFO lot state."""
    from app.services.cost_basis import FifoSummary

    fifo = FifoSummary(
        remaining_quantity=payload.fifo_summary.remaining_quantity,
        cost_basis_native=payload.fifo_summary.cost_basis_native,
        average_buy_price=payload.fifo_summary.average_buy_price,
        realized_pnl_native=payload.fifo_summary.realized_pnl_native,
        dividends_native=ZERO,
        total_fees_native=ZERO,
        total_taxes_native=ZERO,
    )
    pnl = stock_analytics.compute_stock_pnl(
        payload.position.model_dump(), fifo, payload.position.current_price
    )
    return StockPnlResponse(
        instrument_id=str(pnl.instrument_id) if pnl.instrument_id is not None else None,
        instrument=pnl.instrument,
        quantity=pnl.quantity,
        cost_basis=pnl.cost_basis,
        average_buy_price=pnl.average_buy_price,
        market_value=pnl.market_value,
        unrealized_pnl=pnl.unrealized_pnl,
        realized_pnl=pnl.realized_pnl,
        total_pnl=pnl.total_pnl,
        unrealized_pnl_percent=pnl.unrealized_pnl_percent,
        total_pnl_percent=pnl.total_pnl_percent,
    )


# ---------------------------------------------------------------------------
# Dividend history endpoint
# ---------------------------------------------------------------------------


@router.post("/dividends/history", response_model=DividendHistoryResponse)
def dividend_history_endpoint(
    payload: DividendHistoryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DividendHistoryResponse:
    """Dividend history per instrument for the user's posted transactions."""
    stmt = select(Transaction).where(
        Transaction.user_id == user.id,
        Transaction.transaction_type == "dividend",
    )
    if payload.instrument_ids:
        stmt = stmt.where(
            Transaction.instrument_id.in_(
                [uuid.UUID(value) for value in payload.instrument_ids]
            )
        )
    if payload.from_date is not None:
        stmt = stmt.where(Transaction.trade_date >= payload.from_date)
    if payload.to_date is not None:
        stmt = stmt.where(Transaction.trade_date <= payload.to_date)
    transactions = list(
        db.scalars(
            stmt.order_by(Transaction.instrument_id, Transaction.trade_date)
        ).all()
    )
    history = stock_analytics.compute_dividend_history(transactions)
    serialized: dict[str, list[dict]] = {}
    for key, entries in history.items():
        serialized[key] = [
            {
                "trade_date": entry["trade_date"].isoformat(),
                "transaction_type": entry["transaction_type"],
                "instrument_key": key,
                "gross_amount": (
                    str(entry["gross_amount"])
                    if entry["gross_amount"] is not None
                    else None
                ),
                "fees_amount": str(entry["fees_amount"]),
                "taxes_amount": str(entry["taxes_amount"]),
                "net_amount": (
                    str(entry["net_amount"])
                    if entry["net_amount"] is not None
                    else None
                ),
            }
            for entry in entries
        ]
    return DividendHistoryResponse(history=serialized)


# ---------------------------------------------------------------------------
# Corporate action application endpoints (audited supersede pattern)
# ---------------------------------------------------------------------------


def _apply_corporate_action(
    db: Session,
    user: User,
    payload: CorporateActionApplyRequest,
    action_type: str,
) -> CorporateActionApplyResponse:
    from app.models.ledger import Transaction as _Transaction

    ids = [uuid.UUID(value) for value in payload.transaction_ids]
    stmt = select(_Transaction).where(
        _Transaction.id.in_(ids),
        _Transaction.user_id == user.id,
        _Transaction.status == "posted",
    )
    transactions = list(db.scalars(stmt.order_by(_Transaction.id).with_for_update()).all())
    if not transactions or len(transactions) != len(set(ids)):
        raise AppError(
            404, "not_found", "One or more posted transactions were not found"
        )
    instrument_id = transactions[0].instrument_id
    if any(txn.instrument_id != instrument_id for txn in transactions):
        raise AppError(
            422,
            "validation_error",
            "All transactions must reference the same instrument",
        )

    applier = {
        "split": apply_split,
        "reverse_split": apply_reverse_split,
        "bonus": apply_bonus,
        "merger": apply_merger,
    }[action_type]
    replacements = applier(db, user, transactions, payload.ratio, payload.ex_date)
    db.commit()
    return CorporateActionApplyResponse(
        replacements=len(replacements),
        instrument_id=str(instrument_id) if instrument_id is not None else None,
        replacement_ids=[str(replacement.id) for replacement in replacements],
    )


@router.post("/corporate-actions/split", response_model=CorporateActionApplyResponse)
def corporate_action_split_endpoint(
    payload: CorporateActionApplyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CorporateActionApplyResponse:
    """Apply a stock split to posted transactions (audited supersede pattern)."""
    return _apply_corporate_action(db, user, payload, "split")


@router.post(
    "/corporate-actions/reverse-split", response_model=CorporateActionApplyResponse
)
def corporate_action_reverse_split_endpoint(
    payload: CorporateActionApplyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CorporateActionApplyResponse:
    """Apply a reverse split to posted transactions (audited supersede pattern)."""
    return _apply_corporate_action(db, user, payload, "reverse_split")


@router.post("/corporate-actions/bonus", response_model=CorporateActionApplyResponse)
def corporate_action_bonus_endpoint(
    payload: CorporateActionApplyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CorporateActionApplyResponse:
    """Apply a bonus issue to posted transactions (audited supersede pattern)."""
    return _apply_corporate_action(db, user, payload, "bonus")


@router.post("/corporate-actions/merger", response_model=CorporateActionApplyResponse)
def corporate_action_merger_endpoint(
    payload: CorporateActionApplyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CorporateActionApplyResponse:
    """Apply a merger to posted transactions (audited supersede pattern)."""
    return _apply_corporate_action(db, user, payload, "merger")


# ---------------------------------------------------------------------------
# Analytics summary endpoint
# ---------------------------------------------------------------------------


@router.get("/summary", response_model=AnalyticsSummary)
def get_analytics_summary(
    from_date: date | None = Query(
        default=None, description="Start date for metrics window"
    ),
    to_date: date | None = Query(
        default=None, description="End date for metrics window (default: today)"
    ),
    portfolio_id: uuid.UUID | None = Query(
        default=None, description="Optional portfolio scope"
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AnalyticsSummary:
    """Get combined analytics summary for a portfolio.

    Returns valuation at to_date (or today) plus XIRR, TWR and risk metrics.
    Risk metrics are reported as null with warnings when there is insufficient
    data, never as a 500 error.
    """
    from datetime import datetime as _dt

    # Use to_date as valuation date, default to today
    valuation_date = to_date or _dt.now(timezone.utc).date()
    generated_at = _dt.now(timezone.utc)

    # Validate date range
    if from_date is not None and to_date is not None and from_date > to_date:
        raise AppError(
            422, "validation_error", "from_date must be before or equal to to_date"
        )

    # If portfolio_id provided, verify ownership
    if portfolio_id is not None:
        portfolio = db.get(Portfolio, portfolio_id)
        if portfolio is None or portfolio.user_id != user.id:
            raise AppError(404, "not_found", "Portfolio not found")

    valuation = compute_valuation(
        db,
        settings,
        user,
        valuation_date=valuation_date,
        portfolio_id=str(portfolio_id) if portfolio_id else None,
    )

    # --- XIRR (graceful) ----------------------------------------------------
    xirr_value: Decimal | None = None
    xirr_percent: Decimal | None = None

    txn_stmt = select(Transaction).where(
        Transaction.user_id == user.id,
        Transaction.status == "posted",
    )
    if portfolio_id is not None:
        from app.models.portfolio import Account as _Account

        txn_stmt = txn_stmt.join(Transaction.account).where(
            Transaction.account.has(portfolio_id=portfolio_id)
        )
    txns = list(
        db.scalars(
            txn_stmt.order_by(Transaction.trade_date, Transaction.created_at)
        ).all()
    )

    if txns and valuation.total_inr:
        try:
            terminal_value = Decimal(valuation.total_inr)
            flows = xirr.cash_flow_from_transactions(
                txns, terminal_value=terminal_value, terminal_date=valuation_date
            )
            xirr_rate = xirr.compute_xirr(flows)
            xirr_value = xirr_rate
            xirr_percent = xirr_rate * HUNDRED
        except (AppError, ValueError):
            xirr_value = None
            xirr_percent = None

    # --- Risk metrics (graceful, insufficient_data instead of 500) ---------
    warnings_list: list[str] = list(valuation.warnings)
    twr_value: Decimal | None = None
    twr_percent: Decimal | None = None
    volatility_pct: str | None = None
    max_drawdown_pct: str | None = None
    sharpe_ratio: str | None = None
    concentration_pct: str | None = None
    herfindahl: str | None = None

    from app.services.analytics.portfolio_metrics import (
        compute_portfolio_metrics,
        compute_risk_metrics,
    )

    metrics = compute_portfolio_metrics(
        db,
        settings,
        user,
        from_date=from_date,
        to_date=to_date,
        portfolio_id=portfolio_id,
    )

    if metrics.xirr is not None:
        xirr_value = metrics.xirr
        xirr_percent = metrics.xirr_percent
    if metrics.twr is not None:
        twr_value = metrics.twr
        twr_percent = metrics.twr_percent
    elif twr_value is not None:
        warnings_list.append(
            "TWR recomputation from valuation history is unavailable; "
            "the flow-based value is reported."
        )
    if metrics.xirr is not None and metrics.xirr != xirr_value:
        warnings_list.append(
            "XIRR recomputed from valuation history differs from the flow-based "
            "computation; both are recorded here rather than averaged."
        )
    if metrics.xirr is None and xirr_value is None:
        warnings_list.append(
            "XIRR could not be computed from either flow-based or valuation "
            "history inputs."
        )
    if metrics.twr is None and twr_value is None:
        warnings_list.append(
            "TWR could not be computed from either valuation history or flow inputs."
        )
    # Risk metrics come from an independent helper so the endpoint does not
    # depend on the combined return service's internals for risk output.
    risk = compute_risk_metrics(
        db,
        settings,
        user,
        from_date=from_date,
        to_date=to_date,
        portfolio_id=portfolio_id,
    )
    volatility_pct = (
        f"{risk['volatility_pct']:.2f}%"
        if risk["volatility_pct"] is not None
        else None
    )
    max_drawdown_pct = (
        f"{risk['max_drawdown_pct']:.2f}%"
        if risk["max_drawdown_pct"] is not None
        else None
    )
    sharpe_ratio = (
        f"{risk['sharpe_ratio']:.4f}"
        if risk["sharpe_ratio"] is not None
        else None
    )
    concentration_pct = (
        f"{risk['concentration_pct']:.2f}%"
        if risk["concentration_pct"] is not None
        else None
    )
    herfindahl = (
        f"{risk['herfindahl']:.4f}" if risk["herfindahl"] is not None else None
    )
    warnings_list.extend(risk["warnings"])

    return AnalyticsSummary(
        valuation_date=valuation_date,
        generated_at=generated_at,
        total_inr=valuation.total_inr,
        invested_inr=valuation.invested_inr,
        unrealized_pnl_inr=valuation.unrealized_pnl_inr,
        realized_pnl_inr=valuation.realized_pnl_inr,
        dividends_inr=valuation.dividends_inr,
        total_return_inr=valuation.total_return_inr,
        return_is_partial=valuation.return_is_partial,
        unconverted_returns=valuation.unconverted_returns,
        xirr=xirr_value,
        xirr_percent=xirr_percent,
        twr=twr_value,
        twr_percent=twr_percent,
        volatility_pct=volatility_pct,
        max_drawdown_pct=max_drawdown_pct,
        sharpe_ratio=sharpe_ratio,
        concentration_pct=concentration_pct,
        herfindahl=herfindahl,
        warnings=warnings_list,
    )


# ---------------------------------------------------------------------------
# Valuation history endpoint (re-exported for analytics)
# ---------------------------------------------------------------------------


@router.get("/valuation-history", response_model=None)
def get_valuation_history(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    portfolio_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    """Get historical valuation points for charting.

    Delegates to the valuation service; returns the same schema as
    GET /valuation/history.
    """
    return compute_valuation_history(
        db,
        settings,
        user,
        from_date=from_date,
        to_date=to_date,
        portfolio_id=str(portfolio_id) if portfolio_id else None,
    )
