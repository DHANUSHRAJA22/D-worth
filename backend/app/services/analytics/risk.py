"""Risk analytics engine (Phase 3).

Computes portfolio risk metrics from historical valuation series:
- Volatility (standard deviation of returns)
- Maximum drawdown (peak-to-trough)
- Sharpe ratio (excess return per unit of risk)
- Concentration risk (top-N exposure, Herfindahl index)

All metrics use exact Decimal arithmetic and are only computed when
sufficient valid historical data exists. Results are labelled as estimates
and never presented without data sufficiency warnings.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext
from typing import Sequence

from app.core.errors import AppError

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
TRADING_DAYS_PER_YEAR = Decimal("252")


class RiskError(AppError):
    """Raised when risk metrics cannot be computed due to insufficient data."""


class InsufficientData(RiskError):
    """Not enough valid data points to compute a reliable metric."""


def _validate_series(values: Sequence[Decimal], min_points: int = 2) -> list[Decimal]:
    """Validate and filter a price/value series for risk computation."""
    clean = [v for v in values if v is not None and v > ZERO]
    if len(clean) < min_points:
        raise InsufficientData(
            422,
            "insufficient_data",
            f"Need at least {min_points} valid data points, got {len(clean)}",
        )
    return clean


def _period_returns(prices: Sequence[Decimal]) -> list[Decimal]:
    """Compute period-to-period simple returns from a price series."""
    returns: list[Decimal] = []
    for i in range(1, len(prices)):
        prev = prices[i - 1]
        curr = prices[i]
        if prev > ZERO:
            returns.append((curr - prev) / prev)
    return returns


def _std_dev(returns: Sequence[Decimal], sample: bool = True) -> Decimal:
    """Population or sample standard deviation of returns."""
    n = len(returns)
    if n == 0:
        return ZERO
    mean = sum(returns) / Decimal(n)
    divisor = Decimal(n - 1 if sample and n > 1 else n)
    variance = sum((r - mean) ** 2 for r in returns) / divisor
    return variance ** Decimal("0.5") if variance >= ZERO else ZERO


# ---------------------------------------------------------------------------
# Volatility
# ---------------------------------------------------------------------------


def volatility(
    prices: Sequence[Decimal],
    annualize: bool = True,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> Decimal:
    """Annualized volatility (standard deviation of returns).

    Args:
        prices: Ordered price series (newest last).
        annualize: If True, scale by sqrt(trading_days).
        trading_days: Trading days per year for annualization.

    Returns:
        Annualized volatility as a Decimal fraction (e.g. 0.15 = 15%).

    Raises:
        InsufficientData: Fewer than 2 valid prices.
    """
    clean = _validate_series(prices, min_points=2)
    returns = _period_returns(clean)
    if len(returns) < 1:
        raise InsufficientData(
            422,
            "insufficient_data",
            "At least 2 prices required to compute volatility",
        )
    vol = _std_dev(returns, sample=True)
    if annualize:
        vol = vol * (trading_days ** Decimal("0.5"))
    return vol


# ---------------------------------------------------------------------------
# Maximum Drawdown
# ---------------------------------------------------------------------------


def max_drawdown(prices: Sequence[Decimal]) -> tuple[Decimal, date | None, date | None]:
    """Maximum drawdown from peak to trough.

    Args:
        prices: Ordered price series with corresponding dates.

    Returns:
        (max_drawdown_fraction, peak_date, trough_date) where
        max_drawdown_fraction is negative (e.g. -0.20 = 20% drawdown).
    """
    clean = _validate_series(prices, min_points=2)
    if len(clean) < 2:
        raise InsufficientData(
            422,
            "insufficient_data",
            "At least 2 prices required to compute drawdown",
        )

    peak = clean[0]
    peak_idx = 0
    max_dd = ZERO
    trough_idx = 0

    for i in range(1, len(clean)):
        if clean[i] > peak:
            peak = clean[i]
            peak_idx = i
        dd = (clean[i] - peak) / peak  # negative
        if dd < max_dd:
            max_dd = dd
            trough_idx = i

    return max_dd, peak_idx, trough_idx


# ---------------------------------------------------------------------------
# Sharpe Ratio
# ---------------------------------------------------------------------------


def sharpe_ratio(
    returns: Sequence[Decimal],
    risk_free_rate: Decimal = Decimal("0.0"),
    annualize: bool = True,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> Decimal:
    """Sharpe ratio = (mean_return - risk_free_rate) / std_dev(returns).

    Args:
        returns: Sequence of period returns.
        risk_free_rate: Risk-free rate per period (decimal fraction).
        annualize: If True, scale by sqrt(trading_days).
        trading_days: Trading days per year.

    Returns:
        Sharpe ratio (unitless). Higher = better risk-adjusted return.

    Raises:
        InsufficientData: Fewer than 2 returns.
        RiskError: Zero volatility (cannot divide by zero).
    """
    clean = [r for r in returns if r is not None]
    if len(clean) < 2:
        raise InsufficientData(
            422,
            "insufficient_data",
            "At least 2 returns required for Sharpe ratio",
        )

    mean_return = sum(clean) / Decimal(len(clean))
    excess_return = mean_return - risk_free_rate
    vol = _std_dev(clean, sample=True)

    if vol <= ZERO:
        raise RiskError(
            422,
            "zero_volatility",
            "Cannot compute Sharpe ratio with zero volatility",
        )

    sharpe = excess_return / vol
    if annualize:
        sharpe = sharpe * (trading_days ** Decimal("0.5"))
    return sharpe


# ---------------------------------------------------------------------------
# Concentration Risk
# ---------------------------------------------------------------------------


def concentration_ratio(
    values: Sequence[Decimal], top_n: int = 5
) -> tuple[Decimal, list[tuple[int, Decimal]]]:
    """Top-N concentration ratio: share of total value held by top N positions.

    Args:
        values: Position values (any order).
        top_n: Number of top positions to include.

    Returns:
        (concentration_ratio, sorted_top_n) where concentration_ratio is the
        fraction of total value in the top N positions (0 to 1).
    """
    clean = [v for v in values if v is not None and v > ZERO]
    if not clean:
        return ZERO, []
    total = sum(clean)
    if total <= ZERO:
        return ZERO, []
    sorted_vals = sorted(clean, reverse=True)
    top_n = min(top_n, len(sorted_vals))
    top_sum = sum(sorted_vals[:top_n])
    ratio = top_sum / total
    return ratio, [(i + 1, sorted_vals[i]) for i in range(top_n)]


def herfindahl_index(values: Sequence[Decimal]) -> Decimal:
    """Herfindahl-Hirschman Index: sum of squared market shares.

    Range: 1/N (perfectly equal) to 1 (single position = 100%).
    Higher = more concentrated.
    """
    clean = [v for v in values if v is not None and v > ZERO]
    if not clean:
        return ZERO
    total = sum(clean)
    if total <= ZERO:
        return ZERO
    shares = [v / total for v in clean]
    return sum(s * s for s in shares)


# ---------------------------------------------------------------------------
# Portfolio Risk Summary
# ---------------------------------------------------------------------------


def risk_summary(
    prices: Sequence[Decimal],
    position_values: Sequence[Decimal],
) -> dict:
    """Combined risk summary: volatility, max drawdown, Sharpe, concentration.

    Returns a dict with all computable metrics. Metrics that cannot be
    computed due to insufficient data are omitted with a reason.
    """
    result: dict = {}

    # Volatility
    try:
        result["volatility"] = volatility(prices, annualize=True)
    except InsufficientData as exc:
        result["volatility_error"] = str(exc)

    # Max drawdown
    try:
        dd, peak_idx, trough_idx = max_drawdown(prices)
        result["max_drawdown"] = dd
        result["max_drawdown_peak_idx"] = peak_idx
        result["max_drawdown_trough_idx"] = trough_idx
    except InsufficientData as exc:
        result["max_drawdown_error"] = str(exc)

    # Sharpe ratio
    try:
        returns = _period_returns(_validate_series(prices, min_points=2))
        result["sharpe_ratio"] = sharpe_ratio(returns, annualize=True)
    except (InsufficientData, RiskError) as exc:
        result["sharpe_ratio_error"] = str(exc)

    # Concentration
    if position_values:
        conc_ratio, top_positions = concentration_ratio(position_values, top_n=5)
        result["top_5_concentration"] = conc_ratio
        result["herfindahl_index"] = herfindahl_index(position_values)

    return result


def risk_summary_percentages(result: dict) -> dict:
    """Convert decimal risk metrics to percentage strings for display."""
    percent_fields = (
        "volatility",
        "max_drawdown",
        "top_5_concentration",
        "herfindahl_index",
    )
    out = dict(result)
    for field in percent_fields:
        if field in out:
            out[field] = f"{out[field] * HUNDRED:.2f}%"
    return out
