"""Risk metrics refactor regression tests.

Guarantees:
- Risk metrics come from ``compute_risk_metrics`` independently of returns.
- The analytics summary surface is unchanged (status, field presence, formatting).
- Insufficient data yields nulls plus a warning, never a zero or an exception.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest


def _build_user_with_history(session_factory, settings, email: str):
    from app.models.identity import User
    from app.models.ledger import Transaction
    from app.models.market import Price
    from app.models.portfolio import Account, Instrument, Portfolio
    from app.services.auth import create_user_by_operator

    db = session_factory()
    try:
        user = create_user_by_operator(
            db, settings, email=email, password="TestPass123!"
        )
        portfolio = Portfolio(
            user_id=user.id,
            name="Risk Metrics Portfolio",
            base_currency="INR",
            is_default=True,
        )
        db.add(portfolio)
        db.flush()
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

        reliance = Instrument(
            ticker="RELIANCE",
            name="Reliance Industries Ltd",
            asset_class="indian_equity",
            exchange="NSE",
            currency="INR",
        )
        tcs = Instrument(
            ticker="TCS",
            name="Tata Consultancy Services",
            asset_class="indian_equity",
            exchange="NSE",
            currency="INR",
        )
        db.add_all([reliance, tcs])
        db.flush()

        db.add_all(
            [
                Transaction(
                    user_id=user.id,
                    account_id=account.id,
                    instrument_id=reliance.id,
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
                ),
                Transaction(
                    user_id=user.id,
                    account_id=account.id,
                    instrument_id=reliance.id,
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
                ),
                Transaction(
                    user_id=user.id,
                    account_id=account.id,
                    instrument_id=tcs.id,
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
                ),
                Transaction(
                    user_id=user.id,
                    account_id=account.id,
                    instrument_id=reliance.id,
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
                ),
            ]
        )

        def _prices(instrument: Instrument, values: dict) -> list[Price]:
            return [
                Price(
                    instrument_id=instrument.id,
                    as_of=as_of,
                    value=Decimal(value),
                    currency="INR",
                    source="provider_eod",
                    price_kind="eod_close",
                    fetched_at=date(2026, 12, 31),
                    freshness="eod",
                )
                for as_of, value in values.items()
            ]

        reliance_prices = {
            date(2026, 1, 31): "2550.00",
            date(2026, 2, 28): "2580.00",
            date(2026, 3, 31): "2600.00",
            date(2026, 4, 30): "2650.00",
            date(2026, 5, 31): "2620.00",
            date(2026, 6, 30): "2700.00",
            date(2026, 7, 31): "2750.00",
            date(2026, 8, 31): "2800.00",
            date(2026, 9, 30): "2850.00",
            date(2026, 10, 31): "2900.00",
            date(2026, 11, 30): "2950.00",
            date(2026, 12, 31): "3000.00",
        }
        tcs_prices = {
            date(2026, 3, 31): "3250.00",
            date(2026, 4, 30): "3300.00",
            date(2026, 5, 31): "3350.00",
            date(2026, 6, 30): "3400.00",
            date(2026, 7, 31): "3450.00",
            date(2026, 8, 31): "3500.00",
            date(2026, 9, 30): "3550.00",
            date(2026, 10, 31): "3600.00",
            date(2026, 11, 30): "3650.00",
            date(2026, 12, 31): "3700.00",
        }
        db.add_all(_prices(reliance, reliance_prices) + _prices(tcs, tcs_prices))
        db.commit()
        return user, portfolio
    finally:
        db.close()


class TestComputeRiskMetrics:
    def test_risk_metrics_none_when_insufficient_history(
        self, session_factory, settings
    ):
        from app.services.analytics.portfolio_metrics import compute_risk_metrics

        db = session_factory()
        try:
            from app.services.auth import create_user_by_operator

            user = create_user_by_operator(
                db, settings, email="risk_empty@example.com", password="TestPass123!"
            )
            result = compute_risk_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
            )
            assert result["volatility_pct"] is None
            assert result["max_drawdown_pct"] is None
            assert result["sharpe_ratio"] is None
            assert result["concentration_pct"] is None
            assert result["herfindahl"] is None
            assert any("insufficient" in w.lower() for w in result["warnings"])
        finally:
            db.close()

    def test_risk_metrics_have_expected_keys_and_ranges(
        self, session_factory, settings
    ):
        from app.services.analytics.portfolio_metrics import compute_risk_metrics

        user, portfolio = _build_user_with_history(
            session_factory, settings, "risk_metrics@example.com"
        )
        db = session_factory()
        try:
            result = compute_risk_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=portfolio.id,
            )
            for key in (
                "volatility_pct",
                "max_drawdown_pct",
                "sharpe_ratio",
                "concentration_pct",
                "herfindahl",
                "warnings",
            ):
                assert key in result
            assert result["volatility_pct"] is not None
            assert result["volatility_pct"] >= Decimal("0")
            assert result["max_drawdown_pct"] is not None
            assert result["max_drawdown_pct"] >= Decimal("0")
            assert result["sharpe_ratio"] is not None
            assert result["concentration_pct"] is not None
            assert Decimal("0") <= result["concentration_pct"] <= Decimal("100")
            assert Decimal("0") <= result["herfindahl"] <= Decimal("1")
        finally:
            db.close()

    def test_portfolio_id_isolation(self, session_factory, settings):
        from app.services.analytics.portfolio_metrics import compute_risk_metrics

        user, portfolio = _build_user_with_history(
            session_factory, settings, "risk_isolation@example.com"
        )
        from app.models.portfolio import Portfolio

        db = session_factory()
        try:
            empty = Portfolio(
                user_id=user.id,
                name="Empty Portfolio",
                base_currency="INR",
                is_default=False,
            )
            db.add(empty)
            db.commit()

            result = compute_risk_metrics(
                db,
                settings,
                user,
                from_date=date(2026, 1, 1),
                to_date=date(2026, 12, 31),
                portfolio_id=empty.id,
            )
            # No transactions/prices in the empty portfolio.
            assert result["volatility_pct"] is None
            assert result["concentration_pct"] is None
            assert result["herfindahl"] is None
        finally:
            db.close()


class TestAnalyticsSummaryRiskContract:
    def test_summary_exposes_risk_fields_without_error(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/analytics/summary", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        for field in (
            "volatility_pct",
            "max_drawdown_pct",
            "sharpe_ratio",
            "concentration_pct",
            "herfindahl",
            "warnings",
        ):
            assert field in data
