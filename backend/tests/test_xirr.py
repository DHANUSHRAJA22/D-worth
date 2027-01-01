"""Unit tests for the XIRR engine (Phase 2 analytics).

Expected values are independently verified: the simple case solves exactly by
algebra, and the irregular / partial-withdrawal rates were cross-checked with
an independent bisection solver (NPV at the returned rate is ~0 and the rate
matches to 1e-12).

All arithmetic is exact Decimal; no float is used.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.errors import AppError
from app.services.analytics import compute_xirr

ZERO = Decimal("0")
TOLERANCE = Decimal("1e-12")


def _assert_app_error(exc_info: pytest.ExceptionInfo[AppError], code: str) -> None:
    exc = exc_info.value
    assert exc.status_code == 422
    assert exc.code == code


def test_xirr_simple_exactly_ten_percent():
    # Invest -1000 on day 0, receive +1100 on day 365.
    # -1000 + 1100 / (1 + r) = 0  =>  1 + r = 1.1  =>  r = 0.1 exactly.
    rate = compute_xirr(
        [
            (date(2026, 1, 1), Decimal("-1000")),
            (date(2027, 1, 1), Decimal("1100")),
        ]
    )
    assert rate == Decimal("0.1")


def test_xirr_irregular_cash_flows():
    # Invest -1000 day 0, invest -500 day 100, receive +1700 day 400.
    # Independently verified by bisection: rate = 0.1325436208093689...,
    # NPV at that rate ~ 0.
    rate = compute_xirr(
        [
            (date(2026, 1, 1), Decimal("-1000")),
            (date(2026, 4, 11), Decimal("-500")),  # day 100
            (date(2027, 2, 5), Decimal("1700")),  # day 400
        ]
    )
    expected = Decimal("0.1325436208093689362973004989")
    assert abs(rate - expected) < TOLERANCE
    # Sanity: plugging the rate back into the NPV equation yields ~0.
    base = Decimal("1") + rate
    npv = (
        Decimal("-1000")
        + Decimal("-500") * (base ** (Decimal("-100") / Decimal("365")))
        + Decimal("1700") * (base ** (Decimal("-400") / Decimal("365")))
    )
    assert abs(npv) < Decimal("1e-9")


def test_xirr_all_same_sign_raises():
    # No sign change: two investments, no proceeds.
    with pytest.raises(AppError) as exc_info:
        compute_xirr(
            [
                (date(2026, 1, 1), Decimal("-1000")),
                (date(2026, 2, 1), Decimal("-500")),
            ]
        )
    _assert_app_error(exc_info, "xirr_no_sign_change")

    # All positive also cannot be solved.
    with pytest.raises(AppError) as exc_info:
        compute_xirr(
            [
                (date(2026, 1, 1), Decimal("1000")),
                (date(2026, 2, 1), Decimal("500")),
            ]
        )
    _assert_app_error(exc_info, "xirr_no_sign_change")


def test_xirr_single_cash_flow_raises():
    with pytest.raises(AppError) as exc_info:
        compute_xirr([(date(2026, 1, 1), Decimal("-1000"))])
    _assert_app_error(exc_info, "xirr_insufficient_data")


def test_xirr_all_cash_flows_same_date_raises():
    # Offsetting flows on the same date have no time dimension -> undefined.
    with pytest.raises(AppError) as exc_info:
        compute_xirr(
            [
                (date(2026, 1, 1), Decimal("-1000")),
                (date(2026, 1, 1), Decimal("1000")),
            ]
        )
    _assert_app_error(exc_info, "xirr_same_date")


def test_xirr_partial_withdrawal_mid_series():
    # Invest -1000 day 0, partial withdrawal +300 day 180, final value +900 day 365.
    rate = compute_xirr(
        [
            (date(2026, 1, 1), Decimal("-1000")),
            (date(2026, 6, 30), Decimal("300")),  # day 180 partial withdrawal
            (date(2027, 1, 1), Decimal("900")),
        ]
    )
    expected = Decimal("0.2336951501839797777583043386")
    assert abs(rate - expected) < TOLERANCE
    assert rate > ZERO

    # Converged rate prices the flows exactly.
    base = Decimal("1") + rate
    npv = (
        Decimal("-1000")
        + Decimal("300") * (base ** (Decimal("-180") / Decimal("365")))
        + Decimal("900") * (base ** (Decimal("-365") / Decimal("365")))
    )
    assert abs(npv) < Decimal("1e-9")


def test_xirr_rejects_float_amounts():
    # Financial paths forbid floats; ensure_decimal raises TypeError.
    with pytest.raises(TypeError):
        compute_xirr(
            [
                (date(2026, 1, 1), Decimal("-1000")),
                (date(2027, 1, 1), 1100.0),  # type: ignore[arg-type]
            ]
        )
