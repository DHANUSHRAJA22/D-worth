"""Independent test vectors for Net Worth computation (app/services/net_worth.py).

All expected values are hand-derived using exact Decimal arithmetic.
Tests use the full stack: models, valuation, ESOP, liabilities.
No implementation formula is reused to compute expected results.
"""

from __future__ import annotations

from decimal import Decimal
from datetime import date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.models.esop import EsopGrant
from app.models.ledger import Transaction
from app.models.liabilities import Liability
from app.models.market import FxRate, Price
from app.models.portfolio import Account, Portfolio, Instrument
from app.services.net_worth import NetWorthSummary, compute_net_worth
from app.services.valuation import compute_valuation


# Fixtures and helpers


@pytest.fixture
def setup_user_with_portfolio(session_factory, settings):
    """Create a user with basic portfolio setup for testing."""
    db = session_factory()
    try:
        from app.services.auth import create_user_by_operator
        from app.models.identity import User

        user = create_user_by_operator(
            db, settings, email="networth_test@example.com", password="TestPass123!"
        )

        # Create portfolio
        portfolio = Portfolio(
            user_id=user.id, name="Test Portfolio", base_currency="INR", is_default=True
        )
        db.add(portfolio)
        db.flush()

        # Create accounts
        broker_account = Account(
            user_id=user.id,
            portfolio_id=portfolio.id,
            account_type="indian_broker",
            label="Test Broker",
            entry_mode="automatic",
            currency="INR",
        )
        db.add(broker_account)
        db.flush()

        # Create instrument
        instrument = Instrument(
            ticker="RELIANCE",
            name="Reliance Industries Ltd",
            asset_class="indian_equity",
            exchange="NSE",
            currency="INR",
        )
        db.add(instrument)
        db.flush()

        # Add a buy transaction
        txn = Transaction(
            user_id=user.id,
            account_id=broker_account.id,
            instrument_id=instrument.id,
            transaction_type="buy",
            trade_date=date(2026, 1, 15),
            quantity=Decimal("100"),
            unit_price=Decimal("2500.00"),
            gross_amount=Decimal("250000.00"),
            fees_amount=Decimal("250.00"),
            taxes_amount=Decimal("100.00"),
            status="posted",
            unit_price_source="user",
            currency="INR",
        )
        db.add(txn)

        # Add price for valuation
        price = Price(
            instrument_id=instrument.id,
            as_of=date(2026, 12, 31),
            value=Decimal("2800.00"),
            currency="INR",
            source="provider_eod",
            price_kind="eod_close",
            fetched_at=datetime.now(),
            freshness="eod",
        )
        db.add(price)

        db.commit()
        return user, portfolio, broker_account, instrument
    finally:
        db.close()


class TestNetWorthInvariants:
    """Tests for Net Worth invariants."""

    def test_assets_equals_portfolio_plus_esop_vested(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """total_assets_inr == portfolio_assets_inr + esop_vested_value_inr."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            # 100 shares * 2800 = 280,000 portfolio assets
            assert result.portfolio_assets_inr == Decimal("280000.0000")
            assert result.esop_vested_value_inr == Decimal("0.0000")
            assert result.total_assets_inr == Decimal("280000.0000")
        finally:
            db.close()

    def test_net_worth_equals_assets_minus_liabilities(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Net worth = assets - liabilities with active liability."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add active liability in INR
            liability = Liability(
                user_id=user.id,
                liability_type="home_loan",
                label="Home Loan",
                principal_outstanding=Decimal("500000.0000"),
                interest_rate_annual=Decimal("8.5000"),
                emi_amount=Decimal("20000.0000"),
                emi_day_of_month=5,
                remaining_months=240,
                currency="INR",
                status="active",
            )
            db.add(liability)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            assert result.portfolio_assets_inr == Decimal("280000.0000")
            assert result.total_liabilities_inr == Decimal("500000.0000")
            assert result.total_assets_inr == Decimal("280000.0000")
            assert result.net_worth_inr == Decimal("-220000.0000")
        finally:
            db.close()

    def test_only_vested_esop_counts_toward_net_worth(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Only vested ESOP value counts toward net worth."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add ESOP grant: 1000 total, 400 vested, QCOM at $150, FX 85
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="rsu",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("400.0000"),
                exercise_price_usd=None,
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            # Add QCOM instrument and price
            qcom_inst = Instrument(
                ticker="QCOM",
                name="Qualcomm Inc.",
                asset_class="us_equity",
                exchange="NASDAQ",
                currency="USD",
            )
            db.add(qcom_inst)
            db.flush()

            qcom_price = Price(
                instrument_id=qcom_inst.id,
                as_of=date(2026, 12, 31),
                value=Decimal("150.00"),
                currency="USD",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(qcom_price)

            # Add USD/INR FX rate
            fx = FxRate(
                base_currency="USD",
                quote_currency="INR",
                as_of=date(2026, 12, 31),
                rate=Decimal("85.0000000000"),
                source="frankfurter",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(fx)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            # Portfolio: 280,000
            # ESOP vested: 400 * 150 * 85 = 5,100,000
            # Total assets = 5,380,000
            assert result.portfolio_assets_inr == Decimal("280000.0000")
            assert result.esop_vested_value_inr == Decimal("5100000.0000")
            assert result.total_assets_inr == Decimal("5380000.0000")
            assert result.esop_unvested_shares == Decimal("600.0000")
            assert result.esop_unvested_value_inr == Decimal("7650000.0000")
            assert result.esop_grant_count == 1
        finally:
            db.close()


class TestPartialDataHandling:
    """Tests for partial data handling (missing FX/price)."""

    def test_missing_esop_price_zero_vested_partial_true(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Missing ESOP price => esop_vested_value_inr = 0, is_partial = True."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add ESOP grant but NO price/FX
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="rsu",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("400.0000"),
                exercise_price_usd=None,
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            # NO QCOM price, NO USD/INR FX
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            assert result.portfolio_assets_inr == Decimal("280000.0000")
            assert result.esop_vested_value_inr == Decimal("0.0000")
            assert result.total_assets_inr == Decimal("280000.0000")
            assert result.is_partial is True
            assert any(
                "no instrument found" in w.lower()
                or "price" in w.lower()
                and "not available" in w.lower()
                for w in result.warnings
            )
            assert result.esop_unvested_shares == Decimal("600.0000")
            assert result.esop_unvested_value_inr is None
        finally:
            db.close()

    def test_missing_esop_fx_zero_vested_partial_true(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Missing ESOP FX => esop_vested_value_inr = 0, is_partial = True."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add ESOP grant with price but NO FX
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="rsu",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("400.0000"),
                exercise_price_usd=None,
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            # Add QCOM instrument and price
            qcom_inst = Instrument(
                ticker="QCOM",
                name="Qualcomm Inc.",
                asset_class="us_equity",
                exchange="NASDAQ",
                currency="USD",
            )
            db.add(qcom_inst)
            db.flush()

            qcom_price = Price(
                instrument_id=qcom_inst.id,
                as_of=date(2026, 12, 31),
                value=Decimal("150.00"),
                currency="USD",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(qcom_price)

            # NO USD/INR FX
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            assert result.esop_vested_value_inr == Decimal("0.0000")
            assert result.is_partial is True
            assert any("fx rate" in w.lower() for w in result.warnings)
        finally:
            db.close()

    def test_missing_liability_fx_excluded_partial_true(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Missing liability FX => liability excluded, is_partial = True."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add liability in USD but NO USD/INR FX
            liability = Liability(
                user_id=user.id,
                liability_type="personal_loan",
                label="USD Loan",
                principal_outstanding=Decimal("10000.0000"),  # $10,000
                interest_rate_annual=Decimal("10.0000"),
                emi_amount=Decimal("500.0000"),
                emi_day_of_month=1,
                remaining_months=24,
                currency="USD",
                status="active",
            )
            db.add(liability)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            # Liability in USD but no FX -> excluded
            assert result.total_liabilities_inr == Decimal("0.0000")
            assert result.is_partial is True
            assert any(
                "fx rate" in w.lower() and "usd" in w.lower() for w in result.warnings
            )
            assert result.net_worth_inr == result.total_assets_inr  # 280,000
        finally:
            db.close()

    def test_clean_handling_no_esop_no_liabilities(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Clean handling when user has no ESOP grants or liabilities."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            assert result.esop_grant_count == 0
            assert result.liability_count == 0
            assert result.esop_vested_value_inr == Decimal("0.0000")
            assert result.esop_unvested_shares == Decimal("0.0000")
            assert result.esop_unvested_value_inr is None
            assert result.total_liabilities_inr == Decimal("0.0000")
            assert result.is_partial is False
            assert len(result.warnings) == 0
            assert result.net_worth_inr == Decimal("280000.0000")
        finally:
            db.close()

    def test_closed_liabilities_not_counted(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Closed liabilities are not counted in total_liabilities_inr."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add closed liability
            liability = Liability(
                user_id=user.id,
                liability_type="car_loan",
                label="Paid Off Car Loan",
                principal_outstanding=Decimal("100000.0000"),
                interest_rate_annual=Decimal("9.0000"),
                emi_amount=Decimal("10000.0000"),
                emi_day_of_month=10,
                remaining_months=None,
                currency="INR",
                status="closed",
            )
            db.add(liability)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            assert result.liability_count == 0  # Only active counted
            assert result.total_liabilities_inr == Decimal("0.0000")
        finally:
            db.close()


class TestQcomOverlapWarning:
    """Tests for QCOM overlap warning."""

    def test_qcom_overlap_warning_when_both_exist(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """User with QCOM ESOP grant AND QCOM ledger position => warning."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # The instrument is RELIANCE, not QCOM. We need a QCOM ledger position.
            # Create QCOM instrument
            qcom_inst = Instrument(
                ticker="QCOM",
                name="Qualcomm Inc.",
                asset_class="us_equity",
                exchange="NASDAQ",
                currency="USD",
            )
            db.add(qcom_inst)
            db.flush()

            # Add QCOM ledger transaction
            qcom_txn = Transaction(
                user_id=user.id,
                account_id=broker_account.id,
                instrument_id=qcom_inst.id,
                transaction_type="buy",
                trade_date=date(2026, 6, 1),
                quantity=Decimal("50"),
                unit_price=Decimal("140.00"),
                gross_amount=Decimal("7000.00"),
                fees_amount=Decimal("10.00"),
                taxes_amount=Decimal("5.00"),
                status="posted",
                unit_price_source="user",
                currency="USD",
            )
            db.add(qcom_txn)

            # Add QCOM ESOP grant
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="rsu",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("400.0000"),
                exercise_price_usd=None,
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            # Add price and FX
            qcom_price = Price(
                instrument_id=qcom_inst.id,
                as_of=date(2026, 12, 31),
                value=Decimal("150.00"),
                currency="USD",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(qcom_price)

            fx = FxRate(
                base_currency="USD",
                quote_currency="INR",
                as_of=date(2026, 12, 31),
                rate=Decimal("85.0000000000"),
                source="frankfurter",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(fx)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            assert any(
                "overlap" in w.lower() and "qcom" in w.lower() for w in result.warnings
            )
        finally:
            db.close()

    def test_no_overlap_warning_if_only_esop_no_ledger(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """No overlap warning if only ESOP grant, no ledger position."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Add QCOM ESOP grant
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="rsu",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("400.0000"),
                exercise_price_usd=None,
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            # Add QCOM instrument and price
            qcom_inst = Instrument(
                ticker="QCOM",
                name="Qualcomm Inc.",
                asset_class="us_equity",
                exchange="NASDAQ",
                currency="USD",
            )
            db.add(qcom_inst)
            db.flush()

            qcom_price = Price(
                instrument_id=qcom_inst.id,
                as_of=date(2026, 12, 31),
                value=Decimal("150.00"),
                currency="USD",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(qcom_price)

            fx = FxRate(
                base_currency="USD",
                quote_currency="INR",
                as_of=date(2026, 12, 31),
                rate=Decimal("85.0000000000"),
                source="frankfurter",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(fx)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            # No ledger position in QCOM, so no overlap warning
            assert not any("overlap" in w.lower() for w in result.warnings)
        finally:
            db.close()


class TestOptionGrantValuation:
    """Tests for option grant valuation in net worth."""

    def test_option_grant_vested_intrinsic(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Option grant vested value uses intrinsic (price - strike)."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Option grant: 500 total, 200 vested, strike $140, price $160, FX 85
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="option",
                total_shares=Decimal("500.0000"),
                vested_shares=Decimal("200.0000"),
                exercise_price_usd=Decimal("140.0000"),
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            qcom_inst = Instrument(
                ticker="QCOM",
                name="Qualcomm Inc.",
                asset_class="us_equity",
                exchange="NASDAQ",
                currency="USD",
            )
            db.add(qcom_inst)
            db.flush()

            qcom_price = Price(
                instrument_id=qcom_inst.id,
                as_of=date(2026, 12, 31),
                value=Decimal("160.00"),
                currency="USD",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(qcom_price)

            fx = FxRate(
                base_currency="USD",
                quote_currency="INR",
                as_of=date(2026, 12, 31),
                rate=Decimal("85.0000000000"),
                source="frankfurter",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(fx)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            # Intrinsic = 160 - 140 = 20
            # Vested value = 200 * 20 * 85 = 340,000
            assert result.esop_vested_value_inr == Decimal("340000.0000")
            assert result.total_assets_inr == Decimal(
                "620000.0000"
            )  # 280,000 + 340,000
        finally:
            db.close()

    def test_underwater_option_vested_zero(
        self, session_factory, settings, setup_user_with_portfolio
    ):
        """Underwater option (strike > price) => vested value = 0."""
        user, portfolio, broker_account, instrument = setup_user_with_portfolio

        db = session_factory()
        try:
            # Option grant: 1000 total, 500 vested, strike $200, price $180, FX 80
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="option",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("500.0000"),
                exercise_price_usd=Decimal("200.0000"),
                grant_date=date(2024, 1, 15),
            )
            db.add(grant)

            qcom_inst = Instrument(
                ticker="QCOM",
                name="Qualcomm Inc.",
                asset_class="us_equity",
                exchange="NASDAQ",
                currency="USD",
            )
            db.add(qcom_inst)
            db.flush()

            qcom_price = Price(
                instrument_id=qcom_inst.id,
                as_of=date(2026, 12, 31),
                value=Decimal("180.00"),
                currency="USD",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(qcom_price)

            fx = FxRate(
                base_currency="USD",
                quote_currency="INR",
                as_of=date(2026, 12, 31),
                rate=Decimal("80.0000000000"),
                source="frankfurter",
                fetched_at=datetime.now(),
                freshness="eod",
            )
            db.add(fx)
            db.commit()

            result = compute_net_worth(db, settings, user, as_of=date(2026, 12, 31))

            # Intrinsic = max(180 - 200, 0) = 0
            assert result.esop_vested_value_inr == Decimal("0.0000")
            assert result.total_assets_inr == Decimal("280000.0000")  # Only portfolio
        finally:
            db.close()
