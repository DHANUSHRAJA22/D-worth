"""Loan amortization service.

Computes reducing-balance EMI schedules with exact Decimal arithmetic.
All monetary values rounded half-up to 2 decimals per month at each step.

Rules (accepted):
- Monthly rate = annual_rate_pct / 100 / 12
- Deterministic money rounding: each month's interest, principal, EMI rounded
  to 2 dp (money scale) using ROUND_HALF_UP before computing next month
- Cap at 1200 months (100 years) to prevent infinite loops
- EMI <= monthly interest while rate > 0 => infeasible (no fabricated payoff)
- Zero interest: payoff = ceil(principal / emi), total interest = 0,
  final payment adjusted to clear balance
- Standard loans: last payment clears residual, closing balance = 0
- schedule_preview returns first 12 months
- Compare computed months with user_remaining_months: mismatch when abs(diff) > 1
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, ROUND_CEILING
from typing import Sequence

from app.core.decimals import (
    PrecisionError,
    ensure_decimal,
    quantize_for_storage,
)

ZERO = Decimal("0")
HUNDRED = Decimal("100")
TWELVE = Decimal("12")
MAX_MONTHS = 1200
MONEY_QUANT = Decimal("0.01")  # 2 decimal places for money rounding


@dataclass(frozen=True)
class AmortizationMonth:
    """One month in an amortization schedule.

    All monetary fields are rounded to 2 decimal places (money scale)
    using ROUND_HALF_UP at each step.
    """

    month_index: int
    opening_balance: Decimal
    emi: Decimal
    interest: Decimal
    principal: Decimal
    closing_balance: Decimal


@dataclass(frozen=True)
class AmortizationSummary:
    """Complete amortization summary.

    monthly_emi: The EMI amount (quantized to 2 dp).
    feasible: True if the loan can be paid off with the given EMI.
    months_to_payoff: Computed months to payoff (None if not feasible).
    total_interest: Total interest paid over the loan life (None if not feasible).
    total_payment: Total payments made (None if not feasible).
    schedule_preview: First 12 months of the schedule.
    user_remaining_months: User-provided remaining months (if any).
    remaining_months_mismatch: True if abs(computed - user) > 1, False if within 1,
        None if either is missing.
    warning: Human-readable warning when infeasible or mismatch detected.
    """

    monthly_emi: Decimal
    feasible: bool
    months_to_payoff: int | None
    total_interest: Decimal | None
    total_payment: Decimal | None
    schedule_preview: tuple[AmortizationMonth, ...]
    user_remaining_months: int | None
    remaining_months_mismatch: bool | None
    warning: str | None


def _round_money(value: Decimal) -> Decimal:
    """Round to 2 decimal places (money scale) using ROUND_HALF_UP."""
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def compute_amortization(
    principal_outstanding: Decimal | int | str,
    annual_interest_rate_pct: Decimal | int | str,
    emi_amount: Decimal | int | str,
    user_remaining_months: int | None = None,
) -> AmortizationSummary:
    """Compute reducing-balance amortization schedule.

    Args:
        principal_outstanding: Current outstanding principal (> 0).
        annual_interest_rate_pct: Annual interest rate in percentage points
            (e.g., 8.5 for 8.5%).
        emi_amount: Monthly EMI amount (> 0).
        user_remaining_months: Optional user-provided remaining months for comparison.

    Returns:
        AmortizationSummary with schedule and feasibility analysis.

    Raises:
        ValueError: For non-finite or negative inputs.

    Rounding behavior (per month):
        1. interest = round(opening_balance * monthly_rate, 2 dp)
        2. principal = round(emi - interest, 2 dp)
        3. If principal > opening_balance: principal = opening_balance, emi = opening_balance + interest
        4. closing_balance = round(opening_balance - principal, 2 dp)
        5. Next month's opening_balance = this month's closing_balance

    This ensures deterministic, auditable schedules where each step uses
    rounded values. The final month adjusts EMI to clear the residual balance.
    """
    # Validate and normalize inputs
    principal = ensure_decimal(principal_outstanding)
    annual_rate_pct = ensure_decimal(annual_interest_rate_pct)
    emi = ensure_decimal(emi_amount)

    # Check finiteness
    for val, name in [
        (principal, "principal_outstanding"),
        (annual_rate_pct, "annual_interest_rate_pct"),
        (emi, "emi_amount"),
    ]:
        if not val.is_finite():
            raise ValueError(f"{name} must be finite")

    # Check non-negative
    if principal <= ZERO:
        raise ValueError("principal_outstanding must be positive")
    if annual_rate_pct < ZERO:
        raise ValueError("annual_interest_rate_pct must be non-negative")
    if emi <= ZERO:
        return AmortizationSummary(
            monthly_emi=_round_money(emi),
            feasible=False,
            months_to_payoff=None,
            total_interest=None,
            total_payment=None,
            schedule_preview=(),
            user_remaining_months=user_remaining_months,
            remaining_months_mismatch=None,
            warning="EMI must be positive",
        )

    # Quantize EMI to money scale for consistency
    emi = _round_money(emi)
    principal = _round_money(principal)

    monthly_rate = (annual_rate_pct / HUNDRED) / TWELVE

    # Zero interest case
    if monthly_rate == ZERO:
        # Payoff months = ceil(principal / emi)
        months = int((principal / emi).to_integral_value(rounding=ROUND_CEILING))
        if months == 0:
            months = 1
        if months > MAX_MONTHS:
            months = MAX_MONTHS

        # Total interest = 0
        # Total payment = (months - 1) * emi + final_payment
        # Final payment = principal - (months - 1) * emi
        if months == 1:
            total_payment = principal
            schedule = [
                AmortizationMonth(
                    month_index=1,
                    opening_balance=principal,
                    emi=principal,
                    interest=ZERO,
                    principal=principal,
                    closing_balance=ZERO,
                )
            ]
        else:
            full_months = months - 1
            paid_before_final = _round_money(emi * full_months)
            final_payment = _round_money(principal - paid_before_final)
            if final_payment <= ZERO:
                # Should not happen with correct ceil, but guard
                final_payment = ZERO
                months = full_months
            total_payment = _round_money(paid_before_final + final_payment)

            schedule = []
            balance = principal
            for i in range(1, months + 1):
                if i == months:
                    this_emi = final_payment
                    this_principal = final_payment
                else:
                    this_emi = emi
                    this_principal = emi
                schedule.append(
                    AmortizationMonth(
                        month_index=i,
                        opening_balance=balance,
                        emi=this_emi,
                        interest=ZERO,
                        principal=this_principal,
                        closing_balance=_round_money(balance - this_principal),
                    )
                )
                balance = _round_money(balance - this_principal)

        preview = tuple(schedule[:12])

        mismatch = None
        warn = None
        if user_remaining_months is not None:
            diff = abs(months - user_remaining_months)
            mismatch = diff > 1
            if mismatch:
                warn = (
                    f"Computed payoff ({months} months) differs from "
                    f"user remaining months ({user_remaining_months}) by more than 1 month"
                )

        return AmortizationSummary(
            monthly_emi=emi,
            feasible=True,
            months_to_payoff=months,
            total_interest=ZERO,
            total_payment=total_payment,
            schedule_preview=preview,
            user_remaining_months=user_remaining_months,
            remaining_months_mismatch=mismatch,
            warning=warn,
        )

    # Positive interest rate case
    monthly_interest_first = _round_money(principal * monthly_rate)

    # Check feasibility: EMI must exceed monthly interest
    if emi <= monthly_interest_first:
        return AmortizationSummary(
            monthly_emi=emi,
            feasible=False,
            months_to_payoff=None,
            total_interest=None,
            total_payment=None,
            schedule_preview=(),
            user_remaining_months=user_remaining_months,
            remaining_months_mismatch=None,
            warning=(
                f"EMI ({emi}) is less than or equal to first month's interest "
                f"({monthly_interest_first}); loan will never be paid off"
            ),
        )

    # Compute schedule
    schedule: list[AmortizationMonth] = []
    balance = principal
    total_interest = ZERO
    total_principal = ZERO
    month = 0

    while balance > ZERO and month < MAX_MONTHS:
        month += 1
        opening = balance
        interest = _round_money(opening * monthly_rate)

        if month == 1:
            # First month uses the original EMI
            this_emi = emi
        else:
            this_emi = emi

        principal_paid = _round_money(this_emi - interest)

        # Adjust if principal_paid would exceed balance
        if principal_paid > opening:
            principal_paid = opening
            this_emi = _round_money(opening + interest)

        closing = _round_money(opening - principal_paid)

        # Guard against rounding artifacts
        if closing < ZERO:
            closing = ZERO

        schedule.append(
            AmortizationMonth(
                month_index=month,
                opening_balance=opening,
                emi=this_emi,
                interest=interest,
                principal=principal_paid,
                closing_balance=closing,
            )
        )

        total_interest = _round_money(total_interest + interest)
        total_principal = _round_money(total_principal + principal_paid)
        balance = closing

        if balance <= ZERO:
            break

    # If we hit MAX_MONTHS without paying off, mark as infeasible
    if balance > ZERO and month >= MAX_MONTHS:
        return AmortizationSummary(
            monthly_emi=emi,
            feasible=False,
            months_to_payoff=None,
            total_interest=None,
            total_payment=None,
            schedule_preview=tuple(schedule[:12]),
            user_remaining_months=user_remaining_months,
            remaining_months_mismatch=None,
            warning=f"Loan not paid off within {MAX_MONTHS} months (cap reached)",
        )

    months_to_payoff = month
    total_payment = _round_money(total_interest + total_principal)

    preview = tuple(schedule[:12])

    mismatch = None
    warn = None
    if user_remaining_months is not None:
        diff = abs(months_to_payoff - user_remaining_months)
        mismatch = diff > 1
        if mismatch:
            warn = (
                f"Computed payoff ({months_to_payoff} months) differs from "
                f"user remaining months ({user_remaining_months}) by more than 1 month"
            )

    return AmortizationSummary(
        monthly_emi=emi,
        feasible=True,
        months_to_payoff=months_to_payoff,
        total_interest=total_interest,
        total_payment=total_payment,
        schedule_preview=preview,
        user_remaining_months=user_remaining_months,
        remaining_months_mismatch=mismatch,
        warning=warn,
    )
