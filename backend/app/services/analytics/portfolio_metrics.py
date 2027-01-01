"""Portfolio metrics computation service.

Aggregates XIRR, TWR, risk metrics, concentration, and Herfindahl index
from valuation history and transaction data.

Rules (accepted):
- All metrics use exact Decimal arithmetic
- Insufficient/partial data => None + warning, never exception (except invalid args)
- to_date default = UTC today; from_date default = to_date - 365 days
- from_date > to_date => ValueError
- TWR from valuation history with external cash-flow adjustment where valid
- XIRR from posted cash-flow transactions + terminal valuation at to_date
- Risk metrics from history returns (existing risk helpers)
- Concentration/Herfindahl from positions at to_date
- Percent fields are percentage points (e.g., 12.5), ratios are decimal
- Honor portfolio_id ownership if provided
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.decimals import (
    PrecisionError,
    ensure_decimal,
    quantize_for_storage,
)
from app.models.ledger import Transaction
from app.models.portfolio import Account, Instrument, Portfolio
from app.services.analytics.cashflow import build_cash_flow_series
from app.services.analytics.risk import (
    concentration_ratio,
    herfindahl_index,
    max_drawdown,
    sharpe_ratio,
    volatility,
)
from app.services.analytics.twr import compute_twr
from app.services.analytics.xirr import compute_xirr
from app.services.analytics.cashflow import build_cash_flow_series
from app.services.valuation import compute_valuation, compute_valuation_history


@dataclass(frozen=True)
class PortfolioMetrics:
    """Complete portfolio metrics for a date range.

    All metrics are None when insufficient data exists, with warnings explaining why.
    Percent fields (xirr_percent, twr_percent, volatility_pct, max_drawdown_pct,
    concentration_pct) are percentage points (e.g., 12.5 = 12.5%).
    Ratios (sharpe_ratio, herfindahl) are decimal fractions.
    """

    xirr: Decimal | None
    xirr_percent: Decimal | None
    twr: Decimal | None
    twr_percent: Decimal | None
    volatility_pct: Decimal | None
    max_drawdown_pct: Decimal | None
    sharpe_ratio: Decimal | None
    concentration_pct: Decimal | None
    herfindahl: Decimal | None
    warnings: tuple[str, ...]
    generated_at: datetime


HUNDRED = Decimal("100")


def _to_percent(value: Decimal | None) -> Decimal | None:
    """Convert decimal fraction to percentage points."""
    if value is None:
        return None
    return quantize_for_storage(value * HUNDRED, "ratio")


def compute_risk_metrics(
    db: Session,
    settings: Settings,
    user,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id: UUID | None = None,
) -> dict:
    """Compute risk metrics independently of the return metrics.

    Volatility, maximum drawdown and Sharpe ratio derive from valuation history
    points (a price-like series); concentration and Herfindahl derive from
    positions valued at ``to_date``. Any metric that cannot be computed is
    returned as ``None`` with a reason string, never as a zero or an exception,
    so callers can distinguish "no data" from "zero risk".

    Returns a dict with keys ``volatility_pct``, ``max_drawdown_pct``,
    ``sharpe_ratio``, ``concentration_pct``, ``herfindahl`` and
    ``warnings`` (list of strings). Percentage fields are percentage points,
    ``sharpe_ratio`` and ``herfindahl`` are decimal fractions.
    """
    warnings: list[str] = []
    resolved_to_date = to_date or datetime.now().date()
    resolved_from_date = from_date or date.fromordinal(
        resolved_to_date.toordinal() - 365
    )
    if resolved_from_date > resolved_to_date:
        raise ValueError("from_date must be on or before to_date")

    volatility_pct: Decimal | None = None
    max_drawdown_pct: Decimal | None = None
    sharpe_ratio_val: Decimal | None = None

    try:
        hist = compute_valuation_history(
            db,
            settings,
            user,
            from_date=resolved_from_date,
            to_date=resolved_to_date,
            portfolio_id=portfolio_id,
            max_points=252,
        )
        values = [
            ensure_decimal(p.total_inr)
            for p in hist.points
            if p.total_inr is not None and ensure_decimal(p.total_inr) > 0
        ]
        if len(values) < 2:
            warnings.append(
                "Risk metrics: insufficient valuation history (need at least "
                "two positive valuation points)"
            )
        else:
            try:
                volatility_pct = _to_percent(volatility(values, annualize=True))
            except Exception as exc:
                warnings.append(f"Volatility: {exc}")
            try:
                drawdown, _peak, _trough = max_drawdown(values)
                max_drawdown_pct = _to_percent(-drawdown)
            except Exception as exc:
                warnings.append(f"Max drawdown: {exc}")
            try:
                returns = [
                    (values[i] - values[i - 1]) / values[i - 1]
                    for i in range(1, len(values))
                ]
                if len(returns) >= 2:
                    sharpe_value = sharpe_ratio(returns, annualize=True)
                    sharpe_ratio_val = sharpe_value
                else:
                    warnings.append("Sharpe: insufficient returns for calculation")
            except Exception as exc:
                warnings.append(f"Sharpe ratio: {exc}")
    except Exception as exc:
        warnings.append(f"Risk metrics computation failed: {exc}")

    concentration_pct: Decimal | None = None
    herfindahl_val: Decimal | None = None
    try:
        positions = _get_positions_at_date(
            db,
            user.id,
            resolved_to_date,
            portfolio_id,
            settings,
        )
        if positions:
            values = [val for _instrument_id, val in positions]
            if values:
                concentration_ratio_value, _ = concentration_ratio(
                    values, top_n=5
                )
                concentration_pct = _to_percent(concentration_ratio_value)
                herfindahl_val = herfindahl_index(values)
            else:
                warnings.append("Concentration: no priced positions at to_date")
        else:
            warnings.append("Concentration: no priced positions at to_date")
    except Exception as exc:
        warnings.append(f"Concentration/Herfindahl computation failed: {exc}")

    return {
        "volatility_pct": volatility_pct,
        "max_drawdown_pct": max_drawdown_pct,
        "sharpe_ratio": sharpe_ratio_val,
        "concentration_pct": concentration_pct,
        "herfindahl": herfindahl_val,
        "warnings": warnings,
    }


def _get_user_transactions(
    db: Session,
    user_id: UUID,
    to_date: date,
    portfolio_id: UUID | None = None,
) -> list[Transaction]:
    """Get posted transactions for user up to to_date."""
    stmt = select(Transaction).where(
        Transaction.user_id == user_id,
        Transaction.status == "posted",
        Transaction.trade_date <= to_date,
    )
    if portfolio_id is not None:
        # Join through accounts to filter by portfolio
        stmt = stmt.join(Account).where(Account.portfolio_id == portfolio_id)
    return list(
        db.scalars(stmt.order_by(Transaction.trade_date, Transaction.created_at)).all()
    )


def _get_positions_at_date(
    db: Session,
    user_id: UUID,
    valuation_date: date,
    portfolio_id: UUID | None = None,
    settings: Settings | None = None,
) -> list[tuple[UUID, Decimal]]:
    """Get position values (instrument_id, value_inr) at valuation_date.

    Uses compute_valuation internally to get priced positions.
    Returns list of (instrument_id, value_inr) for positions with value_inr > 0.
    """
    from app.models.identity import User

    user = db.get(User, user_id)
    if user is None:
        return []

    val = compute_valuation(
        db,
        settings if settings is not None else Settings(),
        user,
        valuation_date=valuation_date,
        portfolio_id=portfolio_id,
    )
    positions = []
    for pos in val.positions:
        if pos.value_inr is not None and pos.instrument_id is not None:
            val_dec = ensure_decimal(pos.value_inr)
            if val_dec > Decimal("0"):
                positions.append((pos.instrument_id, val_dec))
    return positions


def compute_portfolio_metrics(
    db: Session,
    settings: Settings,
    user,
    from_date: date | None = None,
    to_date: date | None = None,
    portfolio_id: UUID | None = None,
) -> PortfolioMetrics:
    """Compute comprehensive portfolio metrics for a date range.

    Args:
        db: Database session.
        settings: Application settings.
        user: User object (must have id attribute).
        from_date: Start date (inclusive). Defaults to to_date - 365 days.
        to_date: End date (inclusive). Defaults to UTC today.
        portfolio_id: Optional portfolio filter (must belong to user).

    Returns:
        PortfolioMetrics with all computable metrics and warnings.

    Raises:
        ValueError: If from_date > to_date, or portfolio_id doesn't belong to user.
    """
    warnings: list[str] = []
    generated_at = datetime.now()

    # Resolve dates
    resolved_to_date = to_date or datetime.now().date()
    resolved_from_date = from_date or date.fromordinal(
        resolved_to_date.toordinal() - 365
    )

    if resolved_from_date > resolved_to_date:
        raise ValueError("from_date must be on or before to_date")

    # Validate portfolio ownership if provided
    if portfolio_id is not None:
        portfolio = db.get(Portfolio, portfolio_id)
        if portfolio is None or portfolio.user_id != user.id:
            raise ValueError("Portfolio not found or does not belong to user")

    # --- XIRR ---
    xirr_val: Decimal | None = None
    xirr_pct: Decimal | None = None
    try:
        # Get cash flows from transactions
        transactions = _get_user_transactions(
            db, user.id, resolved_to_date, portfolio_id
        )
        if len(transactions) < 2:
            warnings.append("XIRR: insufficient transactions (need at least 2)")
        else:
            # Build cash flow series
            cash_flows = build_cash_flow_series(transactions)
            if len(cash_flows) < 2:
                warnings.append("XIRR: insufficient dated cash flows after aggregation")
            else:
                # Add terminal valuation as positive cash flow at to_date
                val_terminal = compute_valuation(
                    db,
                    settings,
                    user,
                    valuation_date=resolved_to_date,
                    portfolio_id=portfolio_id,
                )
                terminal_value = ensure_decimal(val_terminal.total_inr)
                if terminal_value > Decimal("0"):
                    cash_flows.append(
                        type(
                            "CashFlowEntry",
                            (),
                            {
                                "trade_date": resolved_to_date,
                                "inflows": terminal_value,
                                "outflows": Decimal("0"),
                                "net": terminal_value,
                                "running_balance": Decimal("0"),
                            },
                        )()
                    )
                    # Convert to (date, amount) pairs for XIRR
                    xirr_pairs = []
                    for cf in cash_flows:
                        if cf.net != 0:
                            xirr_pairs.append((cf.trade_date, cf.net))
                    if len(xirr_pairs) >= 2:
                        # Check sign change
                        has_pos = any(amt > 0 for _, amt in xirr_pairs)
                        has_neg = any(amt < 0 for _, amt in xirr_pairs)
                        if has_pos and has_neg:
                            xirr_val = compute_xirr(xirr_pairs)
                            xirr_pct = _to_percent(xirr_val)
                        else:
                            warnings.append(
                                "XIRR: no sign change in cash flows (all inflows or all outflows)"
                            )
                    else:
                        warnings.append(
                            "XIRR: insufficient cash flows with non-zero amounts"
                        )
                else:
                    warnings.append("XIRR: terminal valuation is zero or unavailable")
    except Exception as exc:
        warnings.append(f"XIRR computation failed: {exc}")

    # --- TWR ---
    twr_val: Decimal | None = None
    twr_pct: Decimal | None = None
    try:
        # Get valuation history
        hist = compute_valuation_history(
            db,
            settings,
            user,
            from_date=resolved_from_date,
            to_date=resolved_to_date,
            portfolio_id=portfolio_id,
            max_points=100,  # Get more points for TWR
        )
        # Filter to points with positive valuation for TWR computation
        hist_points = [
            p
            for p in hist.points
            if p.total_inr is not None and ensure_decimal(p.total_inr) > Decimal("0")
        ]
        if len(hist_points) < 2:
            warnings.append(
                "TWR: insufficient valuation history points with positive value (need at least 2)"
            )
        else:
            # Get external cash flows for sub-period adjustment
            transactions = _get_user_transactions(
                db, user.id, resolved_to_date, portfolio_id
            )
            cash_flows = build_cash_flow_series(transactions)

            # Build sub-period returns using valuation history points
            # TWR = product(1 + r_i) - 1 where r_i = (V_i - F_i) / V_{i-1} - 1
            # V_i = valuation at point i, F_i = external flows in sub-period i
            values = [ensure_decimal(p.total_inr) for p in hist_points]
            dates = [p.valuation_date for p in hist_points]

            # Aggregate cash flows by sub-period (between valuation dates)
            sub_period_flows: list[Decimal] = []
            for i in range(len(dates) - 1):
                period_start = dates[i]
                period_end = dates[i + 1]
                period_net = Decimal("0")
                for cf in cash_flows:
                    if period_start < cf.trade_date <= period_end:
                        period_net += cf.net
                sub_period_flows.append(period_net)

            # Compute sub-period returns
            sub_returns: list[Decimal] = []
            for i in range(len(values) - 1):
                v_before = values[i]
                v_after = values[i + 1]
                flow = (
                    sub_period_flows[i] if i < len(sub_period_flows) else Decimal("0")
                )
                if v_before > Decimal("0"):
                    r = (v_after - flow) / v_before - Decimal("1")
                    if r > Decimal("-1"):  # linking factor > 0
                        sub_returns.append(r)
                    else:
                        warnings.append(
                            f"TWR: sub-period {i} has return <= -100%, skipping"
                        )
                        break
                else:
                    warnings.append(
                        f"TWR: sub-period {i} has non-positive starting value, skipping"
                    )
                    break

            if len(sub_returns) == len(values) - 1 and sub_returns:
                twr_val = compute_twr(sub_returns)
                twr_pct = _to_percent(twr_val)
            elif not sub_returns:
                warnings.append("TWR: no valid sub-period returns could be computed")
            else:
                warnings.append(
                    "TWR: incomplete sub-period returns (some periods invalid)"
                )
    except Exception as exc:
        warnings.append(f"TWR computation failed: {exc}")

    # --- Risk Metrics (from valuation history) ---
    volatility_pct: Decimal | None = None
    max_drawdown_pct: Decimal | None = None
    sharpe_ratio_val: Decimal | None = None
    try:
        hist = compute_valuation_history(
            db,
            settings,
            user,
            from_date=resolved_from_date,
            to_date=resolved_to_date,
            portfolio_id=portfolio_id,
            max_points=252,  # Daily-ish points for risk metrics
        )
        values = [
            ensure_decimal(p.total_inr) for p in hist.points if p.total_inr is not None
        ]
        clean_values = [v for v in values if v > Decimal("0")]

        if len(clean_values) >= 2:
            # Volatility
            try:
                vol = volatility(clean_values, annualize=True)
                volatility_pct = _to_percent(vol)
            except Exception as exc:
                warnings.append(f"Volatility: {exc}")

            # Max Drawdown
            try:
                dd, _, _ = max_drawdown(clean_values)
                # max_drawdown returns negative fraction (e.g., -0.20 for 20% drawdown)
                # Report as positive percentage
                max_drawdown_pct = _to_percent(-dd)
            except Exception as exc:
                warnings.append(f"Max drawdown: {exc}")

            # Sharpe Ratio
            try:
                returns = []
                for i in range(1, len(clean_values)):
                    prev = clean_values[i - 1]
                    curr = clean_values[i]
                    if prev > Decimal("0"):
                        returns.append((curr - prev) / prev)
                if len(returns) >= 2:
                    sr = sharpe_ratio(
                        returns, risk_free_rate=Decimal("0"), annualize=True
                    )
                    sharpe_ratio_val = sr
                else:
                    warnings.append("Sharpe: insufficient returns for calculation")
            except Exception as exc:
                warnings.append(f"Sharpe ratio: {exc}")
        else:
            warnings.append(
                "Risk metrics: insufficient valuation history (need at least 2 positive values)"
            )
    except Exception as exc:
        warnings.append(f"Risk metrics computation failed: {exc}")

    # --- Concentration & Herfindahl (from positions at to_date) ---
    concentration_pct: Decimal | None = None
    herfindahl_val: Decimal | None = None
    try:
        positions = _get_positions_at_date(db, user.id, resolved_to_date, portfolio_id)
        if positions:
            position_values = [val for _, val in positions]
            if position_values:
                # Top 5 concentration
                conc_ratio, _ = concentration_ratio(position_values, top_n=5)
                concentration_pct = _to_percent(conc_ratio)

                # Herfindahl
                herfindahl_val = herfindahl_index(position_values)
        else:
            warnings.append("Concentration: no priced positions at to_date")
    except Exception as exc:
        warnings.append(f"Concentration/Herfindahl computation failed: {exc}")

    return PortfolioMetrics(
        xirr=xirr_val,
        xirr_percent=xirr_pct,
        twr=twr_val,
        twr_percent=twr_pct,
        volatility_pct=volatility_pct,
        max_drawdown_pct=max_drawdown_pct,
        sharpe_ratio=sharpe_ratio_val,
        concentration_pct=concentration_pct,
        herfindahl=herfindahl_val,
        warnings=tuple(warnings),
        generated_at=generated_at,
    )
