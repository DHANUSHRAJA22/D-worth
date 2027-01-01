"""Independent risk analytics test vectors (Phase 3).

Hand-derived expected values — never derived from the implementation.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.services.analytics.risk import (
    concentration_ratio,
    herfindahl_index,
    max_drawdown,
    risk_summary,
    sharpe_ratio,
    volatility,
)


def _prices(dates_and_values: list[tuple[date, Decimal]]) -> list[Decimal]:
    return [v for _, v in dates_and_values]


# ---------------------------------------------------------------------------
# Volatility
# ---------------------------------------------------------------------------


def test_volatility_two_points():
    """Two prices: 100 -> 110 = 10% return, vol = 0 (single return, std=0)."""
    prices = [Decimal("100"), Decimal("110")]
    result = volatility(prices, annualize=False)
    # Single return of 0.10, std of single value = 0
    assert result == Decimal("0"), result


def test_volatility_three_points():
    """Three prices: 100 -> 110 -> 90.
    Returns: 0.10, -0.1818...
    Mean = -0.0409...
    Variance = ((0.10 - (-0.0409))^2 + (-0.1818 - (-0.0409))^2) / 2
    """
    prices = [Decimal("100"), Decimal("110"), Decimal("90")]
    result = volatility(prices, annualize=False)
    # Should be positive
    assert result > Decimal("0"), result
    assert result < Decimal("1"), result  # sanity: vol < 100%


def test_volatility_insufficient_data():
    """Single price -> insufficient data."""
    with pytest.raises(Exception):
        volatility([Decimal("100")], annualize=False)


# ---------------------------------------------------------------------------
# Max Drawdown
# ---------------------------------------------------------------------------


def test_max_drawdown_simple():
    """100 -> 150 -> 80 -> 120.
    Peak 150 at idx 1, trough 80 at idx 2.
    DD = (80 - 150) / 150 = -0.4666..."""
    prices = [Decimal("100"), Decimal("150"), Decimal("80"), Decimal("120")]
    dd, peak_idx, trough_idx = max_drawdown(prices)
    expected = Decimal("-0.4666666666666666666666666667")
    assert abs(dd - expected) < Decimal("1e-10"), f"Expected {expected}, got {dd}"
    assert peak_idx == 1
    assert trough_idx == 2


def test_max_drawdown_no_drawdown():
    """100 -> 110 -> 120 -> 130. Always rising, max DD = 0."""
    prices = [Decimal("100"), Decimal("110"), Decimal("120"), Decimal("130")]
    dd, peak_idx, trough_idx = max_drawdown(prices)
    assert dd == Decimal("0"), dd


def test_max_drawdown_insufficient_data():
    """Single price -> insufficient data."""
    with pytest.raises(Exception):
        max_drawdown([Decimal("100")])


# ---------------------------------------------------------------------------
# Sharpe Ratio
# ---------------------------------------------------------------------------


def test_sharpe_ratio_simple():
    """Returns: 0.05, 0.03, 0.07, 0.02, 0.06.
    Mean = 0.046, std = ?, Sharpe = (0.046 - 0) / std"""
    returns = [
        Decimal("0.05"),
        Decimal("0.03"),
        Decimal("0.07"),
        Decimal("0.02"),
        Decimal("0.06"),
    ]
    result = sharpe_ratio(returns, risk_free_rate=Decimal("0"), annualize=False)
    assert result > Decimal("0"), result


def test_sharpe_ratio_zero_volatility():
    """All same returns -> zero vol -> error."""
    returns = [Decimal("0.05"), Decimal("0.05"), Decimal("0.05")]
    with pytest.raises(Exception):
        sharpe_ratio(returns, risk_free_rate=Decimal("0"), annualize=False)


# ---------------------------------------------------------------------------
# Concentration Ratio
# ---------------------------------------------------------------------------


def test_concentration_ratio():
    """Values: 100, 50, 30, 20. Top 2 = 150/200 = 0.75."""
    values = [Decimal("100"), Decimal("50"), Decimal("30"), Decimal("20")]
    ratio, top_positions = concentration_ratio(values, top_n=2)
    assert ratio == Decimal("0.75"), ratio
    assert len(top_positions) == 2


def test_concentration_ratio_single_position():
    """Single position = 100% concentration."""
    values = [Decimal("1000")]
    ratio, _ = concentration_ratio(values, top_n=1)
    assert ratio == Decimal("1"), ratio


# ---------------------------------------------------------------------------
# Herfindahl Index
# ---------------------------------------------------------------------------


def test_herfindahl_index_equal():
    """Four equal positions: 4 * (0.25^2) = 0.25."""
    values = [Decimal("100"), Decimal("100"), Decimal("100"), Decimal("100")]
    result = herfindahl_index(values)
    assert result == Decimal("0.25"), result


def test_herfindahl_index_single():
    """Single position: 1^2 = 1."""
    values = [Decimal("1000")]
    result = herfindahl_index(values)
    assert result == Decimal("1"), result


# ---------------------------------------------------------------------------
# Risk Summary
# ---------------------------------------------------------------------------


def test_risk_summary():
    prices = [
        Decimal("100"),
        Decimal("110"),
        Decimal("90"),
        Decimal("120"),
        Decimal("95"),
    ]
    positions = [Decimal("500"), Decimal("300"), Decimal("200")]
    result = risk_summary(prices, positions)
    assert "volatility" in result
    assert "max_drawdown" in result
    assert "sharpe_ratio" in result
    assert "top_5_concentration" in result
    assert "herfindahl_index" in result


def test_risk_summary_insufficient_data():
    """Single price -> all metrics should have errors."""
    result = risk_summary([Decimal("100")], [Decimal("100")])
    assert "volatility_error" in result
    assert "max_drawdown_error" in result
    assert "sharpe_ratio_error" in result


if __name__ == "__main__":
    test_volatility_two_points()
    test_volatility_three_points()
    test_volatility_insufficient_data()
    test_max_drawdown_simple()
    test_max_drawdown_no_drawdown()
    test_max_drawdown_insufficient_data()
    test_sharpe_ratio_simple()
    test_sharpe_ratio_zero_volatility()
    test_concentration_ratio()
    test_concentration_ratio_single_position()
    test_herfindahl_index_equal()
    test_herfindahl_index_single()
    test_risk_summary()
    test_risk_summary_insufficient_data()
    print("All risk analytics tests passed!")
