"""Recurring engine tests: catch-up, idempotency, pause/resume."""

from __future__ import annotations

from decimal import Decimal

import pytest


class TestRecurringRules:
    def test_create_rule(self, authed, session_factory):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post(
            "/api/v1/recurring",
            json={
                "kind": "sip",
                "frequency": "monthly",
                "amount": "5000.00",
                "currency": "INR",
                "start_date": "2026-01-01",
                "next_run_date": "2026-01-01",
                "label": "Monthly SIP",
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["label"] == "Monthly SIP"
        assert data["amount"] == "5000.0000"
        assert data["status"] == "active"
        assert "id" in data

    def test_list_rules(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.get("/api/v1/recurring", headers=headers)
        assert response.status_code == 200, response.text
        assert isinstance(response.json(), list)

    def test_pause_resume(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        # Create
        create = client.post(
            "/api/v1/recurring",
            json={
                "kind": "subscription",
                "frequency": "monthly",
                "amount": "999.00",
                "start_date": "2026-01-01",
                "next_run_date": "2026-01-01",
                "label": "Sub",
            },
            headers=headers,
        )
        rule_id = create.json()["id"]

        # Pause
        resp = client.patch(
            f"/api/v1/recurring/{rule_id}",
            json={"status": "paused"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "paused"

        # Resume
        resp = client.patch(
            f"/api/v1/recurring/{rule_id}",
            json={"status": "active"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "active"


class TestRunDue:
    def test_run_due_creates_executions(self, authed, session_factory):
        from app.services.auth import create_user_by_operator
        from app.models.recurring import RecurringRule

        client = authed["client"]
        headers = authed["headers"]

        # Create a rule directly in DB for deterministic test
        db = session_factory()
        try:
            user = authed["user"]
            rule = RecurringRule(
                user_id=user.id,
                kind="sip",
                frequency="monthly",
                amount=Decimal("5000.00"),
                currency="INR",
                start_date="2026-01-01",
                next_run_date="2026-01-01",
                label="Test SIP",
            )
            db.add(rule)
            db.commit()
            db.refresh(rule)
            rule_id = str(rule.id)
        finally:
            db.close()

        # Run due — should create executions for missed months
        response = client.post("/api/v1/recurring/run-due", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["executed"] >= 1

        # Run again — should produce zero new executions (idempotent, no duplicates)
        response2 = client.post("/api/v1/recurring/run-due", headers=headers)
        assert response2.status_code == 200, response2.text
        data2 = response2.json()
        assert data2["executed"] == 0

    def test_run_due_empty(self, authed):
        client = authed["client"]
        headers = authed["headers"]
        response = client.post("/api/v1/recurring/run-due", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["executed"] == 0
        assert data["skipped_duplicates"] == 0
