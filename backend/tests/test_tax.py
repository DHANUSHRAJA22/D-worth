"""Unit tests for the Phase 5 tax calculation engine.

Expected STCG figures are hand-derived from the FY 2025-26 rules
(STCG 20%, LTCG 12.5% above ₹1,25,000 exemption, 4% cess). All arithmetic is
exact Decimal. LTCG classification and exemption are unit-tested separately;
an LTCG sale cannot occur within a single financial year for equity (365-day
threshold), so the full tax report exercises STCG within a year.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.errors import AppError
from app.models.tax_rules import TaxRuleVersion
from app.services.tax import (
    compute_capital_gains_tax,
    compute_dividend_tax,
    compute_stcg_ltcg,
    compute_tax_report,
)

ZERO = Decimal("0")

FY = "2025-26"


def _seed_rule(db, financial_year, asset_class, rule_type, rule_value, rule_type_enum):
    rule = TaxRuleVersion(
        financial_year=financial_year,
        effective_from=date(2025, 4, 1),
        effective_to=date(2026, 3, 31),
        asset_class=asset_class,
        rule_type=rule_type,
        rule_value=rule_value,
        rule_type_enum=rule_type_enum,
        is_active=True,
    )
    db.add(rule)
    db.flush()


def _seed_equity_rules(db):
    _seed_rule(db, FY, "indian_equity", "stcg_ltcg_threshold", "365", "threshold")
    _seed_rule(db, FY, "indian_equity", "stcg_rate", "0.20", "rate")
    _seed_rule(db, FY, "indian_equity", "ltcg_rate", "0.125", "rate")
    _seed_rule(db, FY, "indian_equity", "ltcg_exemption", "125000", "exemption_amount")
    _seed_rule(db, FY, "all", "cess_rate", "0.04", "rate")


class _FakeTxn:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


# ---------------------------------------------------------------------------
# STCG / LTCG classification
# ---------------------------------------------------------------------------


def test_stcg_ltcg_classification_threshold(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        result = compute_stcg_ltcg(Decimal("1000"), "indian_equity", 100, FY, db)
        assert result.classification == "stcg"
        assert result.threshold_days == 365
        assert result.holding_period_days == 100
        result = compute_stcg_ltcg(Decimal("1000"), "indian_equity", 365, FY, db)
        assert result.classification == "ltcg"
        result = compute_stcg_ltcg(Decimal("1000"), "indian_equity", 400, FY, db)
        assert result.classification == "ltcg"
    finally:
        db.close()


def test_stcg_ltcg_unclassified_when_no_rule(session_factory):
    db = session_factory()
    try:
        # physical_gold has no seeded threshold rule
        result = compute_stcg_ltcg(Decimal("1000"), "physical_gold", 400, FY, db)
        assert result.classification == "unclassified"
        assert result.threshold_days is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Capital gains tax
# ---------------------------------------------------------------------------


def test_stcg_tax(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        # STCG: gain 100000 * 20% = 20000; cess 4% = 800; total 20800
        result = compute_capital_gains_tax(
            Decimal("100000"), "indian_equity", 100, FY, db
        )
        assert result.classification == "stcg"
        assert result.taxable_gain == Decimal("100000")
        assert result.rate == Decimal("0.20")
        assert result.tax_before_cess == Decimal("20000")
        assert result.surcharge == ZERO
        assert result.cess == Decimal("800")
        assert result.tax_payable == Decimal("20800")
    finally:
        db.close()


def test_ltcg_tax_with_exemption(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        # LTCG: gain 200000, exemption 125000 => taxable 75000 * 12.5% = 9375;
        # cess 4% = 375; total 9750
        result = compute_capital_gains_tax(
            Decimal("200000"), "indian_equity", 400, FY, db
        )
        assert result.classification == "ltcg"
        assert result.taxable_gain == Decimal("75000")
        assert result.rate == Decimal("0.125")
        assert result.tax_before_cess == Decimal("9375")
        assert result.cess == Decimal("375")
        assert result.tax_payable == Decimal("9750")
    finally:
        db.close()


def test_ltcg_below_exemption_no_tax(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        result = compute_capital_gains_tax(
            Decimal("100000"), "indian_equity", 400, FY, db
        )
        assert result.taxable_gain == ZERO
        assert result.tax_payable == ZERO
    finally:
        db.close()


def test_capital_gains_tax_no_rule_raises(session_factory):
    db = session_factory()
    try:
        with pytest.raises(AppError) as exc_info:
            compute_capital_gains_tax(Decimal("100000"), "physical_gold", 100, FY, db)
        assert exc_info.value.code == "tax_rule_not_configured"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Dividend tax
# ---------------------------------------------------------------------------


def test_dividend_tax_zero_when_no_rate(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        result = compute_dividend_tax(Decimal("10000"), FY, db)
        assert result.rate == ZERO
        assert result.tax_payable == ZERO
    finally:
        db.close()


def test_dividend_tax_with_rate(session_factory):
    db = session_factory()
    try:
        _seed_rule(db, FY, "all", "dividend_tax_rate", "0.10", "rate")
        result = compute_dividend_tax(Decimal("10000"), FY, db)
        assert result.rate == Decimal("0.10")
        assert result.tax_payable == Decimal("1000")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Full tax report
# ---------------------------------------------------------------------------


def test_tax_report_stcg(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        buy = _FakeTxn(
            instrument_id="inst-1",
            transaction_type="buy",
            trade_date=date(2025, 4, 10),
            quantity=Decimal("10"),
            unit_price=Decimal("100"),
            gross_amount=Decimal("1000"),
            fees_amount=Decimal("0"),
            taxes_amount=Decimal("0"),
            net_amount=Decimal("-1000"),
            asset_class="indian_equity",
        )
        sell = _FakeTxn(
            instrument_id="inst-1",
            transaction_type="sell",
            trade_date=date(2025, 6, 1),
            quantity=Decimal("4"),
            unit_price=Decimal("150"),
            gross_amount=Decimal("600"),
            fees_amount=Decimal("0"),
            taxes_amount=Decimal("0"),
            net_amount=Decimal("600"),
            asset_class="indian_equity",
        )
        report = compute_tax_report(
            [buy, sell],
            from_date=date(2025, 4, 1),
            to_date=date(2026, 3, 31),
            financial_year=FY,
            db=db,
        )
        assert report["is_estimate"] is True
        assert "not professional tax advice" in report["disclaimer"]
        # 4 units @150 net=600, cost 4*100=400 => gain 200.
        # STCG tax 200*20%=40 + cess 4% = 1.6 => 41.6
        assert report["total_stcg_gain"] == Decimal("200")
        assert report["total_ltcg_gain"] == ZERO
        assert report["total_stcg_tax"] == Decimal("41.60")
        assert report["total_ltcg_tax"] == ZERO
        assert report["total_tax_payable"] == Decimal("41.60")
        assert len(report["line_items"]) == 1
    finally:
        db.close()


def test_tax_report_dividend(session_factory):
    db = session_factory()
    try:
        _seed_rule(db, FY, "all", "dividend_tax_rate", "0.10", "rate")
        _seed_rule(db, FY, "all", "cess_rate", "0.04", "rate")
        div = _FakeTxn(
            instrument_id="inst-1",
            transaction_type="dividend",
            trade_date=date(2025, 8, 15),
            quantity=Decimal("0"),
            unit_price=Decimal("0"),
            gross_amount=Decimal("5000"),
            fees_amount=Decimal("0"),
            taxes_amount=Decimal("0"),
            net_amount=Decimal("5000"),
            asset_class="indian_equity",
        )
        report = compute_tax_report(
            [div],
            from_date=date(2025, 4, 1),
            to_date=date(2026, 3, 31),
            financial_year=FY,
            db=db,
        )
        assert report["total_dividend"] == Decimal("5000")
        assert report["total_dividend_tax"] == Decimal("500")
    finally:
        db.close()


def test_tax_report_out_of_range_excluded(session_factory):
    db = session_factory()
    try:
        _seed_equity_rules(db)
        sell = _FakeTxn(
            instrument_id="inst-1",
            transaction_type="sell",
            trade_date=date(2027, 1, 1),
            quantity=Decimal("1"),
            unit_price=Decimal("200"),
            gross_amount=Decimal("200"),
            fees_amount=Decimal("0"),
            taxes_amount=Decimal("0"),
            net_amount=Decimal("200"),
            asset_class="indian_equity",
        )
        report = compute_tax_report(
            [sell],
            from_date=date(2025, 4, 1),
            to_date=date(2026, 3, 31),
            financial_year=FY,
            db=db,
        )
        assert report["total_stcg_gain"] == ZERO
        assert report["total_tax_payable"] == ZERO
        assert report["line_items"] == []
    finally:
        db.close()


def test_tax_report_from_date_after_to_date_raises(session_factory):
    db = session_factory()
    try:
        with pytest.raises(AppError) as exc_info:
            compute_tax_report(
                [],
                from_date=date(2026, 4, 1),
                to_date=date(2025, 4, 1),
                financial_year=FY,
                db=db,
            )
        assert exc_info.value.code == "validation_error"
    finally:
        db.close()


__all__ = [
    "test_stcg_ltcg_classification_threshold",
    "test_stcg_ltcg_unclassified_when_no_rule",
    "test_stcg_tax",
    "test_ltcg_tax_with_exemption",
    "test_ltcg_below_exemption_no_tax",
    "test_capital_gains_tax_no_rule_raises",
    "test_dividend_tax_zero_when_no_rate",
    "test_dividend_tax_with_rate",
    "test_tax_report_stcg",
    "test_tax_report_dividend",
    "test_tax_report_out_of_range_excluded",
    "test_tax_report_from_date_after_to_date_raises",
]
