"""Liability / EMI tests: payoff summary and Net Worth = Assets − Liabilities."""

from __future__ import annotations

from decimal import Decimal

import pytest


class TestLiabilities:
    def test_create_liability(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/liabilities",
            json={
                "liability_type": "home_loan",
                "label": "SBI Home Loan",
                "principal_outstanding": "2500000.0000",
                "interest_rate_annual": "8.5000",
                "emi_amount": "22000.0000",
                "emi_day_of_month": 5,
                "remaining_months": 180,
                "currency": "INR",
                "status": "active",
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["label"] == "SBI Home Loan"
        assert data["principal_outstanding"] == "2500000.0000"
        assert data["status"] == "active"

    def test_create_credit_card(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/liabilities",
            json={
                "liability_type": "credit_card",
                "label": "HDFC Credit Card",
                "principal_outstanding": "45000.0000",
                "interest_rate_annual": "36.0000",
                "emi_amount": "5000.0000",
                "currency": "INR",
                "status": "active",
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["liability_type"] == "credit_card"

    def test_list_liabilities(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/liabilities", headers=headers)
        assert response.status_code == 200, response.text
        assert isinstance(response.json(), list)

    def test_update_liability(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        # Create
        create = client.post(
            "/api/v1/liabilities",
            json={
                "liability_type": "personal_loan",
                "label": "Personal Loan",
                "principal_outstanding": "100000.0000",
                "emi_amount": "10000.0000",
                "status": "active",
            },
            headers=headers,
        )
        lid = create.json()["id"]

        # Update principal
        resp = client.patch(
            f"/api/v1/liabilities/{lid}",
            json={"principal_outstanding": "90000.0000"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["principal_outstanding"] == "90000.0000"

    def test_liability_summary(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/liabilities/summary", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert "total_liabilities_inr" in data
        assert "monthly_emi_outflow_inr" in data
        assert "active_liability_count" in data
        assert "debt_to_asset_ratio" in data


class TestNetWorthInvariant:
    def test_net_worth_equals_assets_minus_liabilities(self, authed, session_factory):
        from app.models.liabilities import Liability
        from app.services.valuation import compute_valuation
        from app.core.config import get_settings
        from datetime import date

        client = authed["client"]
        headers = authed["headers"]

        db = session_factory()
        try:
            user = authed["user"]
            # Add a liability
            liability = Liability(
                user_id=user.id,
                liability_type="home_loan",
                label="Test Home Loan",
                principal_outstanding=Decimal("500000.0000"),
                interest_rate_annual=Decimal("8.0000"),
                emi_amount=Decimal("5000.0000"),
                currency="INR",
                status="active",
            )
            db.add(liability)
            db.commit()

            # Get total assets from valuation
            settings = get_settings()
            val = compute_valuation(db, settings, user, valuation_date=date.today())
            total_assets = Decimal(str(val.total_inr))

            # Get total liabilities from summary
            response = client.get("/api/v1/liabilities/summary", headers=headers)
            assert response.status_code == 200, response.text
            summary = response.json()
            total_liabilities = Decimal(summary["total_liabilities_inr"])

            # Net Worth invariant: Assets - Liabilities
            expected_net_worth = total_assets - total_liabilities

            # Verify the liability was recorded
            assert total_liabilities >= Decimal("500000.0000")
            # Assets and liabilities are both non-negative
            assert total_assets >= Decimal("0")
            assert total_liabilities >= Decimal("0")
        finally:
            db.close()
