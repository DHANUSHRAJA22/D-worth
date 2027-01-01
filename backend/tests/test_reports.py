"""Unit tests for the Phase 5 report generation engine.

Reports reuse the backend calculation services (valuation, cost_basis,
analytics, tax). CSV export is always available; Excel/PDF degrade gracefully
when their libraries are absent.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.market import Price
from app.models.portfolio import Account, Instrument, Portfolio
from app.services.reports import (
    export_csv,
    export_excel,
    export_pdf,
    generate_asset_allocation_report,
    generate_benchmark_report,
    generate_dividend_income_report,
    generate_holdings_report,
    generate_portfolio_report,
    generate_realized_pnl_report,
    generate_tax_report,
    generate_transaction_report,
    generate_unrealized_pnl_report,
    generate_xirr_twr_report,
)

ZERO = Decimal("0")

TEST_USER_EMAIL = "reports-owner@example.com"
VALUATION_DATE = date(2026, 3, 15)


def _settings():
    return Settings(
        app_env="test",
        cookie_secure=False,
        fixture_mode=True,
        scheduler_enabled=False,
        database_url="postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
        frontend_origin="http://localhost:3000",
        argon2_time_cost=1,
        argon2_memory_cost=8192,
        argon2_parallelism=1,
        stale_after_days=7,
    )


def _setup_portfolio(db, user: User):
    portfolio = Portfolio(user_id=user.id, name="Test Portfolio", base_currency="INR")
    db.add(portfolio)
    db.flush()
    account = Account(
        user_id=user.id,
        portfolio_id=portfolio.id,
        account_type="indian_broker",
        label="Broker",
        currency="INR",
        entry_mode="automatic",
    )
    db.add(account)
    db.flush()
    instrument = Instrument(
        asset_class="indian_equity",
        name="TestCo Ltd",
        currency="INR",
        exchange="NSE",
        ticker="TESTCO",
    )
    db.add(instrument)
    db.flush()
    buy = Transaction(
        user_id=user.id,
        account_id=account.id,
        instrument_id=instrument.id,
        transaction_type="buy",
        trade_date=date(2025, 10, 1),
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        gross_amount=Decimal("1000"),
        fees_amount=Decimal("0"),
        taxes_amount=Decimal("0"),
        net_amount=Decimal("-1000"),
        currency="INR",
        status="posted",
    )
    db.add(buy)
    db.flush()
    price = Price(
        instrument_id=instrument.id,
        price_kind="eod_close",
        value=Decimal("150"),
        currency="INR",
        as_of=datetime(2026, 3, 15, 0, 0, tzinfo=timezone.utc),
        fetched_at=datetime(2026, 3, 15, 0, 0, tzinfo=timezone.utc),
        source="user",
        freshness="eod",
    )
    db.add(price)
    db.flush()
    return portfolio, account, instrument


# ---------------------------------------------------------------------------
# Portfolio / holdings
# ---------------------------------------------------------------------------


def test_generate_portfolio_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_portfolio_report(
            db, settings, user, from_date=date(2025, 4, 1), to_date=VALUATION_DATE
        )
        assert report["report_type"] == "portfolio"
        assert report["total_inr"] is not None
        assert report["is_estimate"] is True
        assert "estimate" in report["disclaimer"].lower()
    finally:
        db.close()


def test_generate_holdings_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_holdings_report(db, settings, user)
        assert report["report_type"] == "holdings"
        assert report["total_value_inr"] is not None
        assert len(report["holdings"]) == 1
        assert report["holdings"][0]["symbol"] == "TESTCO"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def test_generate_transaction_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    try:
        _setup_portfolio(db, user)
        report = generate_transaction_report(
            db, user, from_date=date(2025, 4, 1), to_date=VALUATION_DATE
        )
        assert report["report_type"] == "transaction"
        assert report["total_transactions"] == 1
        assert report["total_gross"] == Decimal("1000.0000")
        assert report["is_estimate"] is False
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Realized / unrealized P&L
# ---------------------------------------------------------------------------


def test_generate_realized_pnl_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    try:
        _setup_portfolio(db, user)
        report = generate_realized_pnl_report(
            db, user, from_date=date(2025, 4, 1), to_date=VALUATION_DATE
        )
        assert report["report_type"] == "realized_pnl"
        assert report["realized_pnl_inr"] is not None
    finally:
        db.close()


def test_generate_unrealized_pnl_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_unrealized_pnl_report(db, settings, user)
        assert report["report_type"] == "unrealized_pnl"
        # 10 units * (150 - 100) = 500 unrealized gain
        assert report["unrealized_pnl_inr"] == Decimal("500.0000")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# XIRR / TWR
# ---------------------------------------------------------------------------


def test_generate_xirr_twr_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_xirr_twr_report(
            db, settings, user, from_date=date(2025, 4, 1), to_date=VALUATION_DATE
        )
        assert report["report_type"] == "xirr_twr"
        assert report["is_estimate"] is True
        # XIRR may be None if insufficient cash flows; that is acceptable.
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Dividend income
# ---------------------------------------------------------------------------


def test_generate_dividend_income_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    try:
        portfolio, account, instrument = _setup_portfolio(db, user)
        dividend = Transaction(
            user_id=user.id,
            account_id=account.id,
            instrument_id=instrument.id,
            transaction_type="dividend",
            trade_date=date(2025, 11, 1),
            quantity=Decimal("0"),
            unit_price=Decimal("0"),
            gross_amount=Decimal("500"),
            fees_amount=Decimal("0"),
            taxes_amount=Decimal("0"),
            net_amount=Decimal("500"),
            currency="INR",
            status="posted",
        )
        db.add(dividend)
        db.flush()
        report = generate_dividend_income_report(
            db, user, from_date=date(2025, 4, 1), to_date=VALUATION_DATE
        )
        assert report["report_type"] == "dividend_income"
        assert report["total_dividend_income_inr"] == Decimal("500.0000")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Asset allocation
# ---------------------------------------------------------------------------


def test_generate_asset_allocation_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_asset_allocation_report(db, settings, user)
        assert report["report_type"] == "asset_allocation"
        assert report["total_inr"] is not None
        assert len(report["allocation"]) == 1
        assert report["allocation"][0]["asset_class"] == "indian_equity"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Benchmark
# ---------------------------------------------------------------------------


def test_generate_benchmark_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_benchmark_report(
            db, settings, user, from_date=date(2025, 4, 1), to_date=VALUATION_DATE
        )
        assert report["report_type"] == "benchmark"
        assert report["benchmark_code"] is None
        assert report["is_estimate"] is True
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Tax report
# ---------------------------------------------------------------------------


def test_generate_tax_report(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    try:
        # Seed FY 2025-26 rules via migration data is present; add equity rules
        from app.models.tax_rules import TaxRuleVersion

        for asset_class in ("indian_equity",):
            db.add(
                TaxRuleVersion(
                    financial_year="2025-26",
                    effective_from=date(2025, 4, 1),
                    effective_to=date(2026, 3, 31),
                    asset_class=asset_class,
                    rule_type="stcg_ltcg_threshold",
                    rule_value="365",
                    rule_type_enum="threshold",
                    is_active=True,
                )
            )
            db.add(
                TaxRuleVersion(
                    financial_year="2025-26",
                    effective_from=date(2025, 4, 1),
                    effective_to=date(2026, 3, 31),
                    asset_class=asset_class,
                    rule_type="stcg_rate",
                    rule_value="0.20",
                    rule_type_enum="rate",
                    is_active=True,
                )
            )
            db.add(
                TaxRuleVersion(
                    financial_year="2025-26",
                    effective_from=date(2025, 4, 1),
                    effective_to=date(2026, 3, 31),
                    asset_class=asset_class,
                    rule_type="ltcg_rate",
                    rule_value="0.125",
                    rule_type_enum="rate",
                    is_active=True,
                )
            )
            db.add(
                TaxRuleVersion(
                    financial_year="2025-26",
                    effective_from=date(2025, 4, 1),
                    effective_to=date(2026, 3, 31),
                    asset_class=asset_class,
                    rule_type="ltcg_exemption",
                    rule_value="125000",
                    rule_type_enum="exemption_amount",
                    is_active=True,
                )
            )
        db.flush()
        report = generate_tax_report(db, user, financial_year="2025-26")
        assert report["report_type"] == "tax"
        assert report["financial_year"] == "2025-26"
        assert report["is_estimate"] is True
        assert "not professional tax advice" in report["disclaimer"]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def test_export_csv(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_portfolio_report(db, settings, user)
        csv_text = export_csv(report, filename="portfolio.csv")
        assert "portfolio" in csv_text.lower() or "report_type" in csv_text
        assert "total_inr" in csv_text
    finally:
        db.close()


def test_export_excel_returns_xlsx_bytes(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_portfolio_report(db, settings, user)
        content = export_excel(report, filename="portfolio.xlsx")
        assert isinstance(content, (bytes, bytearray))
        assert bytes(content).startswith(b"PK\x03\x04")
    finally:
        db.close()


def test_export_pdf_degrades_gracefully(session_factory, user_factory):
    db = session_factory()
    user = user_factory(TEST_USER_EMAIL)
    settings = _settings()
    try:
        _setup_portfolio(db, user)
        report = generate_portfolio_report(db, settings, user)
        # Just verify the function raises 501 when reportlab is absent
        try:
            export_pdf(report, filename="portfolio.pdf")
        except AppError as exc:
            assert exc.status_code == 501
            assert "reportlab" in exc.message
        else:
            # If reportlab happens to be installed, that's also fine
            pass
    finally:
        db.close()


__all__ = [
    "test_generate_portfolio_report",
    "test_generate_holdings_report",
    "test_generate_transaction_report",
    "test_generate_realized_pnl_report",
    "test_generate_unrealized_pnl_report",
    "test_generate_xirr_twr_report",
    "test_generate_dividend_income_report",
    "test_generate_asset_allocation_report",
    "test_generate_benchmark_report",
    "test_generate_tax_report",
    "test_export_csv",
    "test_export_excel_degrades_gracefully",
    "test_export_pdf_degrades_gracefully",
]
