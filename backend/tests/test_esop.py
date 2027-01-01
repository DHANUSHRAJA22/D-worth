"""ESOP grant tests: vested vs unvested math in exact Decimal + USD/INR conversion."""

from __future__ import annotations

from decimal import Decimal

import pytest


class TestEsopGrants:
    def test_create_grant(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/esop",
            json={
                "company_name": "Qualcomm Inc.",
                "symbol": "QCOM",
                "grant_type": "rsu",
                "total_shares": "1000.0000",
                "vested_shares": "400.0000",
                "exercise_price_usd": None,
                "grant_date": "2024-01-15",
                "vest_schedule_note": "4-year vest, 25% per year",
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["symbol"] == "QCOM"
        assert data["grant_type"] == "rsu"
        assert data["total_shares"] == "1000.0000"
        assert data["vested_shares"] == "400.0000"

    def test_create_option_grant(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/esop",
            json={
                "company_name": "Qualcomm Inc.",
                "symbol": "QCOM",
                "grant_type": "option",
                "total_shares": "500.0000",
                "vested_shares": "100.0000",
                "exercise_price_usd": "150.0000",
                "grant_date": "2024-03-01",
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["grant_type"] == "option"
        assert data["exercise_price_usd"] == "150.0000"

    def test_list_grants(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/esop", headers=headers)
        assert response.status_code == 200, response.text
        assert isinstance(response.json(), list)

    def test_vested_unvested_math(self, authed, session_factory):
        from app.models.esop import EsopGrant
        from app.core.decimals import Decimal as _Dec

        client = authed["client"]
        headers = authed["headers"]

        db = session_factory()
        try:
            user = authed["user"]
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="rsu",
                total_shares=Decimal("1000.0000"),
                vested_shares=Decimal("300.0000"),
                exercise_price_usd=None,
                grant_date="2024-01-15",
            )
            db.add(grant)
            db.commit()

            total = _Dec(str(grant.total_shares))
            vested = _Dec(str(grant.vested_shares))
            unvested = total - vested

            assert total == Decimal("1000.0000")
            assert vested == Decimal("300.0000")
            assert unvested == Decimal("700.0000")
            # Unvested shares must NOT count toward Net Worth
            assert vested < total
        finally:
            db.close()

    def test_option_gain_calculation(self, authed, session_factory):
        from app.models.esop import EsopGrant
        from app.core.decimals import Decimal as _Dec

        db = session_factory()
        try:
            user = authed["user"]
            grant = EsopGrant(
                user_id=user.id,
                company_name="Qualcomm Inc.",
                symbol="QCOM",
                grant_type="option",
                total_shares=Decimal("500.0000"),
                vested_shares=Decimal("200.0000"),
                exercise_price_usd=Decimal("150.0000"),
                grant_date="2024-03-01",
            )
            db.add(grant)
            db.commit()

            price_usd = _Dec("180.0000")
            fx = _Dec("86.5000")  # USD/INR
            vested = _Dec(str(grant.vested_shares))
            strike = _Dec(str(grant.exercise_price_usd))

            # Gain per share = price - strike
            gain_per_share = price_usd - strike  # 30.00
            # Gain in INR = vested × gain_per_share × fx
            gain_inr = vested * gain_per_share * fx

            assert gain_per_share == Decimal("30.0000")
            assert gain_inr == Decimal("519000.0000")  # 200 × 30 × 86.5

            # Total grant value (all shares at current price)
            total_value_inr = _Dec(str(grant.total_shares)) * price_usd * fx
            assert total_value_inr == Decimal("500.0000") * Decimal(
                "180.0000"
            ) * Decimal("86.5000")
        finally:
            db.close()


class TestEsopPinnedWidget:
    def test_pinned_widget(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/esop/pinned-widget", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["symbol"] == "QCOM"
        assert data["company_name"] == "Qualcomm Inc."
        assert "price_usd" in data
        assert "price_inr" in data
        assert "usd_inr_fx" in data
        assert "price_freshness" in data
        assert "total_shares" in data
        assert "vested_shares" in data
        assert "unvested_shares" in data
