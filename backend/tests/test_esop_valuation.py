"""Independent test vectors for ESOP valuation (app/services/esop_valuation.py).

All expected values are hand-derived using exact Decimal arithmetic.
No implementation formula is reused to compute expected results.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.services.esop_valuation import EsopValuation, value_esop_grants


class _Grant:
    """Simple grant-like object for testing."""

    def __init__(
        self,
        grant_type: str,
        total_shares: str,
        vested_shares: str,
        exercise_price_usd: str | None = None,
        symbol: str = "QCOM",
        company_name: str = "Qualcomm Inc.",
    ):
        self.grant_type = grant_type
        self.total_shares = total_shares
        self.vested_shares = vested_shares
        self.exercise_price_usd = exercise_price_usd
        self.symbol = symbol
        self.company_name = company_name


def test_rsu_single_grant_full_pricing():
    """Single RSU grant: 1000 total, 400 vested, price 150, FX 85.

    Vested value = 400 * 150 * 85 = 5,100,000 INR
    Unvested value = 600 * 150 * 85 = 7,650,000 INR
    Estimated gain = vested value = 5,100,000 INR
    price_inr = 150 * 85 = 12,750 INR
    """
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, "150", "85")

    assert result.symbol == "QCOM"
    assert result.company_name == "Qualcomm Inc."
    assert result.price_usd == Decimal("150.000000")
    assert result.price_inr == Decimal("12750.0000")
    assert result.usd_inr_fx == Decimal("85.0000000000")
    assert result.total_shares == Decimal("1000.0000")
    assert result.vested_shares == Decimal("400.0000")
    assert result.unvested_shares == Decimal("600.0000")
    assert result.vested_value_inr == Decimal("5100000.0000")
    assert result.unvested_value_inr == Decimal("7650000.0000")
    assert result.estimated_gain_inr == Decimal("5100000.0000")
    assert result.warnings == ()


def test_option_single_grant_intrinsic_only():
    """Single option grant: 500 total, 200 vested, strike 140, price 160, FX 86.

    Intrinsic per share = max(160 - 140, 0) = 20
    Vested value = 200 * 20 * 86 = 344,000 INR
    Unvested value = 300 * 20 * 86 = 516,000 INR
    Estimated gain = 344,000 INR
    price_inr = 160 * 86 = 13,760 INR
    """
    grants = [_Grant("option", "500.0000", "200.0000", "140.0000")]
    result = value_esop_grants(grants, "160", "86")

    assert result.price_usd == Decimal("160.000000")
    assert result.price_inr == Decimal("13760.0000")
    assert result.usd_inr_fx == Decimal("86.0000000000")
    assert result.total_shares == Decimal("500.0000")
    assert result.vested_shares == Decimal("200.0000")
    assert result.unvested_shares == Decimal("300.0000")
    assert result.vested_value_inr == Decimal("344000.0000")
    assert result.unvested_value_inr == Decimal("516000.0000")
    assert result.estimated_gain_inr == Decimal("344000.0000")


def test_option_underwater_strike_above_price():
    """Option grant where strike > price: intrinsic = 0.

    1000 total, 500 vested, strike 200, price 180, FX 80.
    Intrinsic = max(180 - 200, 0) = 0
    All monetary values = 0
    """
    grants = [_Grant("option", "1000.0000", "500.0000", "200.0000")]
    result = value_esop_grants(grants, "180", "80")

    assert result.vested_value_inr == Decimal("0.0000")
    assert result.unvested_value_inr == Decimal("0.0000")
    assert result.estimated_gain_inr == Decimal("0.0000")


def test_mixed_rsu_and_option_grants():
    """Two grants: RSU and option for same symbol.

    RSU: 1000 total, 400 vested, price 150
    Option: 500 total, 200 vested, strike 140, price 150
    FX = 85

    RSU vested = 400 * 150 * 85 = 5,100,000
    RSU unvested = 600 * 150 * 85 = 7,650,000
    Option intrinsic = 150 - 140 = 10
    Option vested = 200 * 10 * 85 = 170,000
    Option unvested = 300 * 10 * 85 = 255,000

    Total vested = 5,100,000 + 170,000 = 5,270,000
    Total unvested = 7,650,000 + 255,000 = 7,905,000
    Total shares = 1500
    Vested shares = 600
    Unvested shares = 900
    Estimated gain = 5,270,000
    """
    grants = [
        _Grant("rsu", "1000.0000", "400.0000"),
        _Grant("option", "500.0000", "200.0000", "140.0000"),
    ]
    result = value_esop_grants(grants, "150", "85")

    assert result.total_shares == Decimal("1500.0000")
    assert result.vested_shares == Decimal("600.0000")
    assert result.unvested_shares == Decimal("900.0000")
    assert result.vested_value_inr == Decimal("5270000.0000")
    assert result.unvested_value_inr == Decimal("7905000.0000")
    assert result.estimated_gain_inr == Decimal("5270000.0000")


def test_missing_price_usd_yields_none_monetary():
    """price_usd = None => all monetary fields None, warnings present."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, None, "85")

    assert result.price_usd is None
    assert result.price_inr is None
    assert result.usd_inr_fx == Decimal("85.0000000000")
    assert result.total_shares == Decimal("1000.0000")
    assert result.vested_shares == Decimal("400.0000")
    assert result.unvested_shares == Decimal("600.0000")
    assert result.vested_value_inr is None
    assert result.unvested_value_inr is None
    assert result.estimated_gain_inr is None
    assert any("Market price" in w for w in result.warnings)


def test_missing_fx_yields_none_monetary():
    """usd_inr_fx = None => all monetary fields None, warnings present."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, "150", None)

    assert result.price_usd == Decimal("150.000000")
    assert result.price_inr is None
    assert result.usd_inr_fx is None
    assert result.vested_value_inr is None
    assert result.unvested_value_inr is None
    assert result.estimated_gain_inr is None
    assert any("USD/INR FX rate" in w for w in result.warnings)


def test_both_missing_price_and_fx():
    """Both price and FX missing => all monetary None, two warnings."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, None, None)

    assert result.price_usd is None
    assert result.price_inr is None
    assert result.usd_inr_fx is None
    assert result.vested_value_inr is None
    assert len(result.warnings) == 2


def test_option_missing_strike_skipped_with_warning():
    """Option grant without exercise_price_usd is skipped with warning."""
    grants = [
        _Grant("rsu", "1000.0000", "400.0000"),
        _Grant("option", "500.0000", "200.0000", None),  # missing strike
    ]
    result = value_esop_grants(grants, "150", "85")

    # Only RSU counted
    assert result.total_shares == Decimal("1000.0000")
    assert result.vested_shares == Decimal("400.0000")
    assert result.vested_value_inr == Decimal("5100000.0000")
    assert any("missing exercise_price_usd" in w for w in result.warnings)


def test_vested_exceeds_total_skipped_with_warning():
    """Grant with vested > total is skipped with warning."""
    grants = [_Grant("rsu", "1000.0000", "1200.0000")]
    result = value_esop_grants(grants, "150", "85")

    assert result.total_shares == Decimal("0.0000")
    assert result.vested_shares == Decimal("0.0000")
    assert result.unvested_shares == Decimal("0.0000")
    assert result.vested_value_inr == Decimal("0.0000")
    assert any("vested_shares" in w and "total_shares" in w for w in result.warnings)


def test_negative_vested_skipped():
    """Grant with negative vested_shares is skipped."""
    grants = [_Grant("rsu", "1000.0000", "-100.0000")]
    result = value_esop_grants(grants, "150", "85")

    assert result.total_shares == Decimal("0.0000")
    assert any("non-negative" in w.lower() for w in result.warnings)


def test_zero_total_shares_skipped():
    """Grant with zero total_shares is skipped."""
    grants = [_Grant("rsu", "0.0000", "0.0000")]
    result = value_esop_grants(grants, "150", "85")

    assert result.total_shares == Decimal("0.0000")
    assert any("non-positive total_shares" in w for w in result.warnings)


def test_unknown_grant_type_skipped():
    """Grant with unknown grant_type is skipped."""
    grants = [_Grant("phantom", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, "150", "85")

    assert result.total_shares == Decimal("0.0000")
    assert any("unknown grant_type" in w for w in result.warnings)


def test_empty_grants_list():
    """Empty grants list returns zeros with warning."""
    result = value_esop_grants([], "150", "85")

    assert result.total_shares == Decimal("0.0000")
    assert result.vested_shares == Decimal("0.0000")
    assert result.unvested_shares == Decimal("0.0000")
    # No grants to value, so monetary values are None even with price/FX
    assert result.vested_value_inr is None
    assert result.unvested_value_inr is None
    assert result.estimated_gain_inr is None
    assert any("No grants provided" in w for w in result.warnings)


def test_grants_as_dicts():
    """Grants can be dicts instead of objects."""
    grants = [
        {
            "grant_type": "rsu",
            "total_shares": "1000",
            "vested_shares": "400",
            "symbol": "QCOM",
            "company_name": "Qualcomm",
        }
    ]
    result = value_esop_grants(grants, "150", "85")

    assert result.total_shares == Decimal("1000.0000")
    assert result.vested_shares == Decimal("400.0000")
    assert result.vested_value_inr == Decimal("5100000.0000")


def test_explicit_symbol_company_override():
    """Explicit symbol/company_name overrides grant values."""
    grants = [
        _Grant(
            "rsu", "1000.0000", "400.0000", symbol="GOOG", company_name="Google Inc."
        )
    ]
    result = value_esop_grants(
        grants, "150", "85", symbol="AAPL", company_name="Apple Inc."
    )

    assert result.symbol == "AAPL"
    assert result.company_name == "Apple Inc."


def test_non_finite_price_raises():
    """Non-finite price or FX raises ValueError."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    with pytest.raises(ValueError, match="finite"):
        value_esop_grants(grants, "NaN", "85")
    with pytest.raises(ValueError, match="finite"):
        value_esop_grants(grants, "150", "inf")


def test_negative_price_raises():
    """Negative price_usd raises ValueError."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    with pytest.raises(ValueError, match="non-negative"):
        value_esop_grants(grants, "-150", "85")


def test_negative_fx_raises():
    """Negative FX raises ValueError."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    with pytest.raises(ValueError, match="non-negative"):
        value_esop_grants(grants, "150", "-85")


def test_multiple_option_grants_different_strikes():
    """Multiple option grants with different strikes."""
    grants = [
        _Grant("option", "500.0000", "200.0000", "140.0000"),
        _Grant("option", "300.0000", "150.0000", "130.0000"),
    ]
    result = value_esop_grants(grants, "160", "85")

    # Grant 1: intrinsic = 20, vested = 200 * 20 * 85 = 340,000
    # Grant 2: intrinsic = 30, vested = 150 * 30 * 85 = 382,500
    # Total vested = 722,500
    assert result.vested_value_inr == Decimal("722500.0000")
    assert result.estimated_gain_inr == Decimal("722500.0000")


def test_unvested_never_in_vested_value():
    """Verify unvested value is reported separately, never in vested_value_inr."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, "150", "85")

    # vested_value_inr = 400 * 150 * 85 = 5,100,000
    # unvested_value_inr = 600 * 150 * 85 = 7,650,000
    # They must be separate
    assert result.vested_value_inr == Decimal("5100000.0000")
    assert result.unvested_value_inr == Decimal("7650000.0000")
    assert result.vested_value_inr + result.unvested_value_inr == Decimal(
        "12750000.0000"
    )


def test_price_inr_computed_when_both_available():
    """price_inr = price_usd * usd_inr_fx when both available."""
    grants = [_Grant("rsu", "1000.0000", "400.0000")]
    result = value_esop_grants(grants, "150", "85")

    assert result.price_inr == Decimal("12750.0000")


def test_monetary_values_quantized_to_4dp():
    """Monetary values quantized to 4 dp (money scale)."""
    grants = [_Grant("rsu", "1000.0000", "333.0000")]
    result = value_esop_grants(grants, "150.123456", "85.123456789")

    # 333 * 150.123456 * 85.123456789 = 4,255,416.1641... -> quantized to 4 dp
    assert result.vested_value_inr is not None
    # Should be quantized to 4 decimal places (money scale)
    val_str = str(result.vested_value_inr)
    # Check it has exactly 4 decimal places
    if "." in val_str:
        decimal_places = len(val_str.split(".")[1])
        assert decimal_places == 4, (
            f"Expected 4 decimal places, got {decimal_places}: {val_str}"
        )


def test_share_quantities_quantized_to_8dp():
    """Share quantities quantized to 8 dp (quantity scale)."""
    grants = [_Grant("rsu", "1000.12345678", "333.87654321")]
    result = value_esop_grants(grants, "150", "85")

    # Quantity scale preserves up to 8 decimal places
    assert str(result.total_shares) == "1000.12345678"
    assert str(result.vested_shares) == "333.87654321"
    # unvested = total - vested = 666.24691357
    assert str(result.unvested_shares) == "666.24691357"


def test_one_invalid_grant_among_valid():
    """One invalid grant among valid ones: valid ones still processed."""
    grants = [
        _Grant("rsu", "1000.0000", "400.0000"),
        _Grant("option", "500.0000", "200.0000", None),  # invalid: missing strike
        _Grant("rsu", "200.0000", "100.0000"),
    ]
    result = value_esop_grants(grants, "150", "85")

    # First and third grants valid
    # Grant 1: RSU, 1000 total, 400 vested -> 400 * 150 * 85 = 5,100,000
    # Grant 3: RSU, 200 total, 100 vested -> 100 * 150 * 85 = 1,275,000
    # Total vested = 6,375,000
    assert result.total_shares == Decimal("1200.0000")
    assert result.vested_shares == Decimal("500.0000")
    assert result.vested_value_inr == Decimal("6375000.0000")
    assert any("missing exercise_price_usd" in w for w in result.warnings)
