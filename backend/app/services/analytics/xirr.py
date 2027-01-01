"""XIRR (internal rate of return for irregular, dated cash flows).

Exact Decimal arithmetic only — zero float, zero built-in ``round()``. All
intermediate values are maintained at full working precision; callers quantize
the returned rate once at the presentation boundary using ROUND_HALF_UP.

Convention (standard XIRR / effective annual rate, 365-day basis):

    NPV(r) = sum(cf_i * (1 + r) ** (-(d_i - d_0) / 365)) = 0

where ``r`` is the annualised effective rate, ``d_0`` is the date of the first
cash flow, and each cash flow is discounted by its fractional year offset from
``d_0``. The solver is Newton-Raphson on NPV with a safeguard that keeps
``1 + r`` strictly positive (rates <= -100% are outside the valid domain).

The caller must supply every dated cash flow, including the terminal portfolio
valuation as a positive flow. Missing valuations surface as an error (insufficient
data or no sign change) rather than a fabricated value.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.core.decimals import ensure_decimal
from app.core.errors import AppError

ZERO = Decimal("0")
ONE = Decimal("1")
DAYS_PER_YEAR = Decimal("365")

DEFAULT_GUESS = Decimal("0.1")
DEFAULT_TOLERANCE = Decimal("1e-10")
DEFAULT_MAX_ITERATIONS = 100


def compute_xirr(
    cash_flows: list[tuple[date, Decimal]],
    *,
    guess: Decimal = DEFAULT_GUESS,
    tolerance: Decimal = DEFAULT_TOLERANCE,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> Decimal:
    """Solve for the annualised XIRR of dated cash flows.

    Args:
        cash_flows: ``(date, amount)`` pairs. Amounts are signed (negative for
            investments/withdrawals of capital into the portfolio, positive for
            proceeds/valuations out of it). Floats are forbidden.
        guess: Initial annual rate guess (default 10%).
        tolerance: Convergence tolerance on the rate and NPV.
        max_iterations: Maximum Newton-Raphson iterations.

    Returns:
        The annualised effective rate as a :class:`Decimal` (e.g.
        ``Decimal("0.1")`` for 10%).

    Raises:
        AppError(422): when XIRR cannot be computed — fewer than two cash
            flows, all cash flows on one date, all flows the same sign (no
            sign change), the iterate leaving the valid rate domain, or no
            convergence within ``max_iterations``.
        TypeError: if any amount is a float (forbidden in financial paths).
    """
    if len(cash_flows) < 2:
        raise AppError(
            422,
            "xirr_insufficient_data",
            "XIRR requires at least two dated cash flows",
        )

    # Exact Decimal amounts only; floats are rejected by ensure_decimal.
    ordered = sorted(
        ((d, ensure_decimal(amount)) for d, amount in cash_flows),
        key=lambda item: item[0],
    )
    dates = [item[0] for item in ordered]
    flows = [item[1] for item in ordered]

    # A solvable XIRR needs at least one inflow and one outflow (a sign change).
    if not any(amount > ZERO for amount in flows):
        raise AppError(
            422,
            "xirr_no_sign_change",
            "XIRR requires at least one positive cash flow",
        )
    if not any(amount < ZERO for amount in flows):
        raise AppError(
            422,
            "xirr_no_sign_change",
            "XIRR requires at least one negative cash flow",
        )

    base_date = dates[0]
    fractions = [Decimal((d - base_date).days) / DAYS_PER_YEAR for d in dates]
    if max(fractions) == ZERO:
        raise AppError(
            422,
            "xirr_same_date",
            "XIRR requires cash flows on at least two distinct dates",
        )

    guess = ensure_decimal(guess)
    tolerance = ensure_decimal(tolerance)
    if ONE + guess <= ZERO:
        raise AppError(
            422,
            "xirr_non_convergent",
            "XIRR guess must be greater than -100%",
        )

    def npv(r: Decimal) -> Decimal:
        base = ONE + r
        return sum(
            amount * (base ** (-fraction)) for amount, fraction in zip(flows, fractions)
        )

    def npv_prime(r: Decimal) -> Decimal:
        base = ONE + r
        return sum(
            amount * (-fraction) * (base ** (-fraction - ONE))
            for amount, fraction in zip(flows, fractions)
        )

    rate = guess
    for _ in range(max_iterations):
        base = ONE + rate
        if base <= ZERO:
            raise AppError(
                422,
                "xirr_non_convergent",
                "XIRR iteration left the valid rate domain (rate <= -100%)",
            )
        f_val = npv(rate)
        if abs(f_val) < tolerance:
            return rate
        f_prime = npv_prime(rate)
        if f_prime == ZERO:
            break
        step = f_val / f_prime
        new_rate = rate - step
        if new_rate <= -ONE:
            # Safeguard: a Newton step outside the valid domain falls back to
            # halving the distance toward zero (always > -100%).
            new_rate = rate / 2
        if abs(new_rate - rate) <= tolerance:
            rate = new_rate
            break
        rate = new_rate

    if abs(npv(rate)) >= tolerance:
        raise AppError(
            422,
            "xirr_non_convergent",
            "XIRR did not converge within the maximum iterations",
        )
    return rate
