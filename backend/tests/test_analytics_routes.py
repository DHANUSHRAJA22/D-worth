"""Analytics route tests: XIRR, TWR, cash-flow, risk summary.

Verifies no 404/422/500 errors on /dashboard/analytics endpoints.
"""

from __future__ import annotations

from decimal import Decimal

import pytest


class TestXirrRoute:
    def test_xirr_ok(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        flows = [
            {"flow_date": "2025-01-01", "amount": "-1000.00"},
            {"flow_date": "2025-07-01", "amount": "-1000.00"},
            {"flow_date": "2026-01-01", "amount": "2200.00"},
        ]
        response = client.post(
            "/api/v1/analytics/xirr", json={"flows": flows}, headers=headers
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["xirr"] is not None
        assert data["xirr_percent"] is not None
        assert data["flows_count"] == 3

    def test_xirr_insufficient_data(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        # Only one flow — insufficient
        response = client.post(
            "/api/v1/analytics/xirr",
            json={"flows": [{"flow_date": "2025-01-01", "amount": "-100.00"}]},
            headers=headers,
        )
        assert response.status_code == 422, response.text

    def test_xirr_no_sign_change(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        # All negative — no sign change
        response = client.post(
            "/api/v1/analytics/xirr",
            json={
                "flows": [
                    {"flow_date": "2025-01-01", "amount": "-100.00"},
                    {"flow_date": "2025-07-01", "amount": "-200.00"},
                ]
            },
            headers=headers,
        )
        assert response.status_code == 422, response.text


class TestTwrRoute:
    def test_twr_ok(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/analytics/twr",
            json={"sub_period_returns": ["0.10", "-0.05", "0.03"]},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["twr"] is not None
        assert data["twr_percent"] is not None
        assert data["sub_period_count"] == 3

    def test_twr_insufficient_data(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/analytics/twr",
            json={"sub_period_returns": []},
            headers=headers,
        )
        assert response.status_code == 422, response.text


class TestCashFlowRoute:
    def test_cash_flow_ok(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/analytics/cash-flow", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert "group_by" in data
        assert "points" in data
        assert "totals" in data


class TestRiskSummaryRoute:
    def test_summary_no_500(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/analytics/summary", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert "total_inr" in data
        assert "warnings" in data
        # Risk metrics may be null when insufficient data — that's OK
        assert "volatility_pct" in data
        assert "max_drawdown_pct" in data
        assert "sharpe_ratio" in data
