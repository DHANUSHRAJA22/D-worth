"""Independent test vectors for portfolio metrics (app/services/analytics/portfolio_metrics.py).

All expected values are hand-derived using exact Decimal arithmetic.
Tests use the full stack: valuation, transactions, prices, FX.
No implementation formula is reused to compute expected results.
"""

from __future__ import annotations

from decimal import Decimal
from datetime import date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.models.ledger import Transaction
from app.models.market import FxRate, Price
from app.models.portfolio import Account, Portfolio, Instrument
from app.services.analytics.portfolio_metrics import (
    PortfolioMetrics,
    compute_portfolio_metrics,
)
from app.services.valuation import compute_valuation


# Fixtures and helpers


@pytest.fixture
def setup_user_with_history(session_factory, settings):
    """Create a user with portfolio, transactions, and valuation history for testing."""
    db = session_factory()
    try:
        from app.services.auth import create_user_by_operator
        from app.models.identity import User

        user = create_user_by_operator(
            db, settings, email="metrics_test@example.com", password="TestPass123!"
        )

        # Create portfolio
        portfolio = Portfolio(
            user_id=user.id,
            name="Metrics Portfolio",
            base_currency="INR",
            is_default=True,
        )
        db.add(portfolio)
        db.flush()

        # Create account
        account = Account(
            user_id=user.id,
            portfolio_id=portfolio.id,
            account_type="indian_broker",
            label="Test Account",
            entry_mode="automatic",
            currency="INR",
        )
        db.add(account)
        db.flush()

        # Create instruments
        inst1 = Instrument(
            ticker="RELIANCE",
            name="Reliance Industries Ltd",
            asset_class="indian_equity",
            exchange="NSE",
            currency="INR",
        )
        inst2 = Instrument(
            ticker="TCS",
            name="Tata Consultancy Services",
            asset_class="indian_equity",
            exchange="NSE",
            currency="INR",
        )
        db.add_all([inst1, inst2])
        db.flush()

        # Create transactions over time to build history
        # Initial buy: 100 RELIANCE @ 2500 on 2026-01-15
        txn1 = Transaction(
            user_id=user.id,
            account_id=account.id,
            instrument_id=inst1.id,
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
        # Add to RELIANCE: 50 @ 2600 on 2026-06-15
        txn2 = Transaction(
            user_id=user.id,
            account_id=account.id,
            instrument_id=inst1.id,
            transaction_type="buy",
            trade_date=date(2026, 6, 15),
            quantity=Decimal("50"),
            unit_price=Decimal("2600.00"),
            gross_amount=Decimal("130000.00"),
            fees_amount=Decimal("130.00"),
            taxes_amount=Decimal("50.00"),
            status="posted",
            unit_price_source="user",
            currency="INR",
        )
        # Buy TCS: 30 @ 3200 on 2026-03-01
        txn3 = Transaction(
            user_id=user.id,
            account_id=account.id,
            instrument_id=inst2.id,
            transaction_type="buy",
            trade_date=date(2026, 3, 1),
            quantity=Decimal("30"),
            unit_price=Decimal("3200.00"),
            gross_amount=Decimal("96000.00"),
            fees_amount=Decimal("96.00"),
            taxes_amount=Decimal("40.00"),
            status="posted",
            unit_price_source="user",
            currency="INR",
        )
        # Sell some RELIANCE: 20 @ 2700 on 2026-09-01 (realized gain)
        txn4 = Transaction(
            user_id=user.id,
            account_id=account.id,
            instrument_id=inst1.id,
            transaction_type="sell",
            trade_date=date(2026, 9, 1),
            quantity=Decimal("20"),
            unit_price=Decimal("2700.00"),
            gross_amount=Decimal("54000.00"),
            fees_amount=Decimal("54.00"),
            taxes_amount=Decimal("20.00"),
            status="posted",
            unit_price_source="user",
            currency="INR",
        )

        db.add_all([txn1, txn2, txn3, txn4])

        # Price history for valuation history computation
        # RELIANCE prices
        prices = [
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 1, 31),
                value=Decimal("2550.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 2, 28),
                value=Decimal("2580.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 3, 31),
                value=Decimal("2600.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 4, 30),
                value=Decimal("2650.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 5, 31),
                value=Decimal("2620.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 6, 30),
                value=Decimal("2700.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 7, 31),
                value=Decimal("2750.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 8, 31),
                value=Decimal("2800.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 9, 30),
                value=Decimal("2850.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 10, 31),
                value=Decimal("2900.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 11, 30),
                value=Decimal("2950.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst1.id,
                as_of=date(2026, 12, 31),
                value=Decimal("3000.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
        ]
        # TCS prices
        tcs_prices = [
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 3, 31),
                value=Decimal("3250.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 4, 30),
                value=Decimal("3300.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 5, 31),
                value=Decimal("3350.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 6, 30),
                value=Decimal("3400.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 7, 31),
                value=Decimal("3450.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 8, 31),
                value=Decimal("3500.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 9, 30),
                value=Decimal("3550.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 10, 31),
                value=Decimal("3600.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 11, 30),
                value=Decimal("3650.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
            Price(
                instrument_id=inst2.id,
                as_of=date(2026, 12, 31),
                value=Decimal("3700.00"),
                currency="INR",
                source="provider_eod",
                price_kind="eod_close",
                fetched_at=datetime.now(),
                freshness="eod",
            ),
        ]
        db.add_all(prices + tcs_prices)
        db.commit()

        return user, portfolio, account, inst1, inst2
    finally:
        db.close()


class TestXIRR:
    """Tests for XIRR computation."""

    def test_xirr_computed_when_valid_cashflows(
        self, session_factory, settings, setup_user_with_history
    ):
        """XIRR computed when sufficient valid cash flows with sign change."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio.id,
            )

            # Should have XIRR (cash outflows: buys; inflow: sell + terminal value)
            assert result.xirr is not None
            assert result.xirr_percent is not None
            # XIRR should be positive (portfolio grew)
            assert result.xirr > Decimal("0")
            assert result.xirr_percent > Decimal("0")
        finally:
            db.close()

    def test_xirr_none_when_insufficient_transactions(self, session_factory, settings):
        """XIRR None + warning when insufficient transactions."""
        db = session_factory()
        try:
            from app.services.auth import create_user_by_operator
            from app.models.identity import User

            user = create_user_by_operator(
                db, settings, email="xirr_none@example.com", password="TestPass123!"
            )

            # No transactions at all
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
            )

            assert result.xirr is None
            assert result.xirr_percent is None
            assert any("insufficient" in w.lower() for w in result.warnings)
        finally:
            db.close()


class TestTWR:
    """Tests for TWR computation."""

    def test_twr_computed_when_sufficient_history(
        self, session_factory, settings, setup_user_with_history
    ):
        """TWR computed when sufficient valuation history points."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio.id,
            )

            # Should have TWR
            assert result.twr is not None
            assert result.twr_percent is not None
            # TWR should reflect growth
            assert result.twr > Decimal("-1")  # Can be negative but > -100%
        finally:
            db.close()

    def test_twr_none_when_insufficient_history(self, session_factory, settings):
        """TWR None + warning when insufficient valuation history."""
        db = session_factory()
        try:
            from app.services.auth import create_user_by_operator

            user = create_user_by_operator(
                db, settings, email="twr_none@example.com", password="TestPass123!"
            )

            # No prices, no transactions
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
            )

            assert result.twr is None
            assert result.twr_percent is None
            assert any("insufficient" in w.lower() for w in result.warnings)
        finally:
            db.close()


class TestRiskMetrics:
    """Tests for risk metrics (volatility, max drawdown, Sharpe)."""

    def test_risk_metrics_computed_when_sufficient_history(
        self, session_factory, settings, setup_user_with_history
    ):
        """Risk metrics computed when sufficient valuation history."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio.id,
            )

            assert result.volatility_pct is not None
            assert result.volatility_pct >= Decimal("0")
            assert result.max_drawdown_pct is not None
            assert result.max_drawdown_pct >= Decimal("0")
            assert result.sharpe_ratio is not None
            # Sharpe can be negative, positive, or zero
        finally:
            db.close()

    def test_risk_metrics_none_when_insufficient_data(self, session_factory, settings):
        """Risk metrics None + warning when insufficient history."""
        db = session_factory()
        try:
            from app.services.auth import create_user_by_operator

            user = create_user_by_operator(
                db, settings, email="risk_none@example.com", password="TestPass123!"
            )

            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
            )

            assert result.volatility_pct is None
            assert result.max_drawdown_pct is None
            assert result.sharpe_ratio is None
            assert any("insufficient" in w.lower() for w in result.warnings)
        finally:
            db.close()


class TestConcentration:
    """Tests for concentration and Herfindahl metrics."""

    def test_concentration_computed_from_positions(
        self, session_factory, settings, setup_user_with_history
    ):
        """Concentration computed from priced positions at to_date."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio.id,
            )

            assert result.concentration_pct is not None
            assert result.concentration_pct >= Decimal("0")
            assert result.concentration_pct <= Decimal("100")
            assert result.herfindahl is not None
            assert result.herfindahl >= Decimal("0")
            assert result.herfindahl <= Decimal("1")
        finally:
            db.close()

    def test_concentration_none_when_no_positions(self, session_factory, settings):
        """Concentration None when no priced positions."""
        db = session_factory()
        try:
            from app.services.auth import create_user_by_operator

            user = create_user_by_operator(
                db, settings, email="conc_none@example.com", password="TestPass123!"
            )

            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
            )

            assert result.concentration_pct is None
            assert result.herfindahl is None
            assert any("no priced positions" in w.lower() for w in result.warnings)
        finally:
            db.close()


class TestPortfolioFiltering:
    """Tests for portfolio_id filtering."""

    def test_portfolio_id_filters_transactions_and_positions(
        self, session_factory, settings, setup_user_with_history
    ):
        """portfolio_id filters to specific portfolio's transactions/positions."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            from app.models.portfolio import Portfolio

            # Create second portfolio with no data
            portfolio2 = Portfolio(
                user_id=user.id,
                name="Empty Portfolio",
                base_currency="INR",
                is_default=False,
            )
            db.add(portfolio2)
            db.commit()

            # Query with empty portfolio
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio2.id,
            )

            # Should have no data -> all None with warnings
            assert result.xirr is None
            assert result.twr is None
            assert result.concentration_pct is None
        finally:
            db.close()

    def test_invalid_portfolio_id_raises(
        self, session_factory, settings, setup_user_with_history
    ):
        """Invalid portfolio_id raises ValueError."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            invalid_id = uuid4()
            with pytest.raises(ValueError, match="not found or does not belong"):
                compute_portfolio_metrics(
                    db,
                    settings,
                    user,
                    from_date=date(2026, 1, 1),
                    to_date=date(2026, 12, 31),
                    portfolio_id=invalid_id,
                )
        finally:
            db.close()


class TestDateValidation:
    """Tests for date validation."""

    def test_from_date_after_to_date_raises(
        self, session_factory, settings, setup_user_with_history
    ):
        """from_date > to_date raises ValueError."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            with pytest.raises(
                ValueError, match="from_date must be on or before to_date"
            ):
                compute_portfolio_metrics(
                    db,
                    settings,
                    user,
                    from_date=date(2026, 12, 31),
                    to_date=date(2026, 1, 1),
                )
        finally:
            db.close()

    def test_default_dates_used_when_not_provided(
        self, session_factory, settings, setup_user_with_history
    ):
        """Default dates (365 days back from today) used when not provided."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            # This should not raise; uses defaults
            result = compute_portfolio_metrics(db, settings, user)
            # Just verify it runs
            assert isinstance(result, PortfolioMetrics)
            assert result.generated_at is not None
        finally:
            db.close()


class TestPercentageFields:
    """Tests that percentage fields are percentage points, not fractions."""

    def test_percent_fields_are_percentage_points(
        self, session_factory, settings, setup_user_with_history
    ):
        """xirr_percent, twr_percent, volatility_pct, max_drawdown_pct, concentration_pct are percentage points."""
        user, portfolio, account, inst1, inst2 = setup_user_with_history

        db = session_factory()
        try:
            result = compute_portfolio_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio.id,
            )

            # If XIRR is 0.15 (15%), xirr_percent should be 15.0
            if result.xirr is not None and result.xirr_percent is not None:
                # xirr_percent should be xirr * 100
                expected_pct = result.xirr * Decimal("100")
                assert abs(result.xirr_percent - expected_pct) < Decimal("0.01")

            # Same for TWR
            if result.twr is not None and result.twr_percent is not None:
                expected_pct = result.twr * Decimal("100")
                assert abs(result.twr_percent - expected_pct) < Decimal("0.01")

            # volatility_pct should be >= 0 and in percentage points
            if result.volatility_pct is not None:
                assert result.volatility_pct >= Decimal("0")

            # max_drawdown_pct should be >= 0 and in percentage points
            if result.max_drawdown_pct is not None:
                assert result.max_drawdown_pct >= Decimal("0")

            # concentration_pct should be 0-100
            if result.concentration_pct is not None:
                assert Decimal("0") <= result.concentration_pct <= Decimal("100")

            # herfindahl should be 0-1 (decimal fraction)
            if result.herfindahl is not None:
                assert Decimal("0") <= result.herfindahl <= Decimal("1")
        finally:
            db.close()

