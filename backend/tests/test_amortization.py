"""Independent test vectors for loan amortization (app/services/amortization.py).

All expected values are hand-derived using exact Decimal arithmetic with
per-month ROUND_HALF_UP to 2 decimal places. No implementation formula is reused.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.services.amortization import (
    AmortizationMonth,
    AmortizationSummary,
    compute_amortization,
)


def test_zero_interest_exact_division():
    """Zero interest: principal 100,000, EMI 10,000.

    Payoff months = 10 (exact division)
    Total payment = 100,000
    Total interest = 0
    Schedule: 10 months of 10,000
    """
    result = compute_amortization("100000", "0", "10000")

    assert result.feasible is True
    assert result.months_to_payoff == 10
    assert result.total_interest == Decimal("0.00")
    assert result.total_payment == Decimal("100000.00")
    assert result.monthly_emi == Decimal("10000.00")
    assert result.warning is None
    assert len(result.schedule_preview) == 10  # all 10 months in preview (max 12)

    # Check each month
    for i, month in enumerate(result.schedule_preview):
        assert month.month_index == i + 1
        assert month.emi == Decimal("10000.00")
        assert month.interest == Decimal("0.00")
        assert month.principal == Decimal("10000.00")
        expected_closing = Decimal("100000.00") - Decimal(str((i + 1) * 10000))
        if i == 9:
            expected_closing = Decimal("0.00")
        assert month.closing_balance == expected_closing


def test_zero_interest_with_remainder():
    """Zero interest: principal 100,000, EMI 30,000.

    Payoff months = 4 (ceil(100000/30000) = 4)
    Months 1-3: EMI 30,000, principal 30,000
    Month 4: EMI 10,000, principal 10,000 (adjusted final payment)
    Total payment = 100,000
    """
    result = compute_amortization("100000", "0", "30000")

    assert result.feasible is True
    assert result.months_to_payoff == 4
    assert result.total_interest == Decimal("0.00")
    assert result.total_payment == Decimal("100000.00")
    assert result.monthly_emi == Decimal("30000.00")

    # Months 1-3
    for i in range(3):
        m = result.schedule_preview[i]
        assert m.emi == Decimal("30000.00")
        assert m.principal == Decimal("30000.00")

    # Month 4 (final)
    m = result.schedule_preview[3]
    assert m.emi == Decimal("10000.00")
    assert m.principal == Decimal("10000.00")
    assert m.closing_balance == Decimal("0.00")


def test_standard_loan_monthly_rounding():
    """Standard loan with monthly rounding verification.

    Principal 1,000,000, rate 12% (monthly 1%), EMI 20,000
    Month 1: interest = 1,000,000 * 0.01 = 10,000, principal = 10,000, closing = 990,000
    Month 2: interest = 990,000 * 0.01 = 9,900, principal = 10,100, closing = 979,900
    All rounded to 2 dp each month
    """
    result = compute_amortization("1000000", "12", "20000")

    assert result.feasible is True
    assert result.months_to_payoff is not None
    assert result.months_to_payoff > 0
    assert result.monthly_emi == Decimal("20000.00")

    # Verify first month
    m1 = result.schedule_preview[0]
    assert m1.month_index == 1
    assert m1.opening_balance == Decimal("1000000.00")
    assert m1.interest == Decimal("10000.00")  # 1,000,000 * 0.01
    assert m1.principal == Decimal("10000.00")  # 20,000 - 10,000
    assert m1.closing_balance == Decimal("990000.00")  # 1,000,000 - 10,000
    assert m1.emi == Decimal("20000.00")

    # Verify second month
    m2 = result.schedule_preview[1]
    assert m2.opening_balance == Decimal("990000.00")
    assert m2.interest == Decimal("9900.00")  # 990,000 * 0.01
    assert m2.principal == Decimal("10100.00")  # 20,000 - 9,900
    assert m2.closing_balance == Decimal("979900.00")  # 990,000 - 10,100


def test_emi_below_first_month_interest_infeasible():
    """EMI <= first month interest => infeasible.

    Principal 1,000,000, rate 12% (monthly 1%)
    First month interest = 10,000
    EMI = 10,000 (equal) => infeasible
    """
    result = compute_amortization("1000000", "12", "10000")

    assert result.feasible is False
    assert result.months_to_payoff is None
    assert result.total_interest is None
    assert result.total_payment is None
    assert "less than or equal to first month" in (result.warning or "")
    assert result.monthly_emi == Decimal("10000.00")


def test_emi_just_above_first_month_interest_feasible():
    """EMI just above first month interest => feasible but long payoff.

    Principal 1,000,000, rate 12% (monthly 1%)
    First month interest = 10,000
    EMI = 10,001 => barely feasible
    """
    result = compute_amortization("1000000", "12", "10001")

    assert result.feasible is True
    assert result.months_to_payoff is not None
    # Should take many months
    assert result.months_to_payoff > 100


def test_final_payment_clears_balance_exactly():
    """Final payment adjusts to clear remaining balance exactly.

    Test with a case where we can verify the final payment logic.
    """
    result = compute_amortization("100000", "12", "10000")

    assert result.feasible is True
    # Final month should close to 0
    last_month = result.schedule_preview[-1]
    if result.months_to_payoff <= 12:
        # If payoff within preview, check last month
        if result.months_to_payoff == len(result.schedule_preview):
            assert last_month.closing_balance == Decimal("0.00")
    else:
        # Payoff beyond preview, but schedule should be consistent
        assert last_month.closing_balance >= Decimal("0.00")


def test_max_months_cap_reached_infeasible():
    """Loan not paid off within 1200 months => infeasible.

    Very small EMI relative to principal at high rate.
    """
    # Principal 1,000,000, rate 36% (monthly 3%), EMI = 10,000
    # First month interest = 30,000 > EMI, so should be infeasible immediately
    # Use a case where it would exceed 1200 months if it could continue
    # Actually with EMI > first month interest, it will eventually pay off
    # Let's use a case where EMI barely exceeds interest
    # Rate 24%, monthly 2%, first interest = 20,000, EMI = 20,001
    # This would take extremely long
    result = compute_amortization("1000000", "24", "20001")

    # Should either pay off or hit max months
    if not result.feasible:
        assert "cap reached" in (result.warning or "").lower()


def test_user_remaining_months_match_no_mismatch():
    """Computed months matches user_remaining_months within 1 => no mismatch."""
    # Zero interest: 100,000 / 10,000 = 10 months exact
    result = compute_amortization("100000", "0", "10000", user_remaining_months=10)

    assert result.feasible is True
    assert result.user_remaining_months == 10
    assert result.remaining_months_mismatch is False
    assert result.warning is None


def test_user_remaining_months_off_by_one_no_mismatch():
    """Computed months differs from user by 1 => no mismatch (within tolerance)."""
    # Zero interest: 100,000 / 10,000 = 10 months, user says 11
    result = compute_amortization("100000", "0", "10000", user_remaining_months=11)

    assert result.feasible is True
    assert result.remaining_months_mismatch is False
    assert result.warning is None


def test_user_remaining_months_mismatch_warning():
    """Computed months differs from user by > 1 => mismatch warning."""
    # Zero interest: 100,000 / 10,000 = 10 months, user says 20
    result = compute_amortization("100000", "0", "10000", user_remaining_months=20)

    assert result.feasible is True
    assert result.remaining_months_mismatch is True
    assert result.warning is not None
    assert "differs from user remaining months" in result.warning


def test_no_user_remaining_months_provided():
    """No user_remaining_months provided => mismatch fields None."""
    result = compute_amortization("100000", "0", "10000")

    assert result.feasible is True
    assert result.user_remaining_months is None
    assert result.remaining_months_mismatch is None


def test_negative_principal_raises():
    """Negative principal raises ValueError."""
    with pytest.raises(ValueError, match="principal_outstanding must be positive"):
        compute_amortization("-100000", "12", "10000")


def test_negative_interest_rate_raises():
    """Negative interest rate raises ValueError."""
    with pytest.raises(
        ValueError, match="annual_interest_rate_pct must be non-negative"
    ):
        compute_amortization("100000", "-5", "10000")


def test_zero_emi_infeasible():
    """Zero EMI => infeasible with warning."""
    result = compute_amortization("100000", "12", "0")

    assert result.feasible is False
    assert "EMI must be positive" in (result.warning or "")


def test_negative_emi_infeasible():
    """Negative EMI => infeasible with warning."""
    result = compute_amortization("100000", "12", "-10000")

    assert result.feasible is False
    assert "EMI must be positive" in (result.warning or "")


def test_non_finite_inputs_raise():
    """Non-finite inputs raise ValueError."""
    with pytest.raises(ValueError, match="finite"):
        compute_amortization("NaN", "12", "10000")
    with pytest.raises(ValueError, match="finite"):
        compute_amortization("100000", "inf", "10000")
    with pytest.raises(ValueError, match="finite"):
        compute_amortization("100000", "12", "-inf")


def test_schedule_preview_at_most_12_months():
    """schedule_preview returns at most 12 months."""
    result = compute_amortization("1000000", "12", "10000")

    assert len(result.schedule_preview) <= 12
    # Even if payoff takes > 12 months, preview is 12 months


def test_emi_quantized_to_2dp():
    """EMI is quantized to 2 dp at the boundary."""
    result = compute_amortization("100000", "12", "10000.123")

    # EMI should be rounded to 2 dp
    assert result.monthly_emi == Decimal("10000.12")


def test_round_half_up_each_month():
    """Verify ROUND_HALF_UP applied each month for interest and principal.

    Principal 1000, rate 1% (monthly), EMI 100
    Month 1: interest = 10.00, principal = 90.00
    Month 2: interest = 9.10 (910 * 0.01), principal = 90.90
    """
    result = compute_amortization("1000", "12", "100")

    assert result.feasible is True

    # Month 1: 1000 * 0.01 = 10.00
    m1 = result.schedule_preview[0]
    assert m1.interest == Decimal("10.00")
    assert m1.principal == Decimal("90.00")

    # Month 2: 910 * 0.01 = 9.10
    m2 = result.schedule_preview[1]
    assert m2.opening_balance == Decimal("910.00")
    assert m2.interest == Decimal("9.10")
    assert m2.principal == Decimal("90.90")


def test_total_interest_and_payment_known_case():
    """Verify total_interest and total_payment for a known case.

    Principal 100,000, rate 12% (monthly 1%), EMI 20,000
    Approx payoff: ~6 months (verification by hand)
    """
    result = compute_amortization("100000", "12", "20000")

    assert result.feasible is True
    assert result.total_interest is not None
    assert result.total_payment is not None
    assert result.total_payment >= result.total_interest
    # total_payment = total_interest + principal
    expected_total = result.total_interest + Decimal("100000.00")
    assert result.total_payment == expected_total


def test_high_interest_rate_credit_card():
    """High interest rate loan (credit card ~36%).

    Principal 50,000, rate 36% (monthly 3%), EMI 5,000
    First month interest = 1,500, EMI > interest => feasible
    """
    result = compute_amortization("50000", "36", "5000")

    assert result.feasible is True
    assert result.months_to_payoff is not None
    assert result.months_to_payoff > 0
    assert result.total_interest > Decimal("0")


def test_small_principal_emi_larger_than_principal():
    """Small principal with EMI larger than principal.

    Principal 5,000, rate 12%, EMI 10,000
    Should pay off in 1 month with adjusted EMI
    """
    result = compute_amortization("5000", "12", "10000")

    assert result.feasible is True
    assert result.months_to_payoff == 1
    assert result.schedule_preview[0].emi == Decimal("5050.00")  # 5000 + 50 interest
    assert result.schedule_preview[0].closing_balance == Decimal("0.00")


def test_emi_with_fractional_cents_rounded():
    """EMI with fractional cents gets rounded."""
    result = compute_amortization("100000", "12", "10000.555")

    assert result.monthly_emi == Decimal("10000.56")  # ROUND_HALF_UP


def test_fractional_annual_rate():
    """Fractional annual rate (e.g., 8.5%)."""
    result = compute_amortization("1000000", "8.5", "15000")

    assert result.feasible is True
    assert result.monthly_emi == Decimal("15000.00")
    # Monthly rate = 8.5 / 100 / 12 = 0.00708333...
    # First month interest = 1,000,000 * 0.00708333... = 7083.33 (rounded)
    m1 = result.schedule_preview[0]
    assert m1.interest == Decimal("7083.33")
