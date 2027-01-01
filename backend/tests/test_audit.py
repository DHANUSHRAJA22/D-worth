from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models.audit import AuditLog
from app.models.portfolio import Portfolio
from app.services.audit import sanitize_state, write_audit


def test_audit_writer_is_transactional(session_factory, user_factory):
    user = user_factory("audit@example.com")
    # Rollback path: audit row and business row disappear together.
    db = session_factory()
    try:
        portfolio = Portfolio(user_id=user.id, name="Rolled back", base_currency="INR")
        db.add(portfolio)
        db.flush()
        write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="portfolio",
            entity_id=portfolio.id,
            action="portfolio.created",
            after_state={"name": "Rolled back"},
        )
        db.rollback()
    finally:
        db.close()

    db = session_factory()
    try:
        assert db.scalar(select(Portfolio).where(Portfolio.name == "Rolled back")) is None
        assert (
            db.scalar(select(AuditLog).where(AuditLog.entity_id == portfolio.id)) is None
        )
        # Commit path: both persist.
        portfolio2 = Portfolio(user_id=user.id, name="Committed", base_currency="INR")
        db.add(portfolio2)
        db.flush()
        write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="portfolio",
            entity_id=portfolio2.id,
            action="portfolio.created",
            after_state={"name": "Committed"},
        )
        db.commit()
        row = db.scalar(select(AuditLog).where(AuditLog.entity_id == portfolio2.id))
        assert row is not None and row.action == "portfolio.created"
        assert row.occurred_at is not None
    finally:
        db.close()


def test_audit_sanitizes_sensitive_fields():
    state = {
        "name": "ok",
        "password": "secret",
        "password_hash": "$argon2id$...",
        "session_token": "abc",
        "nested": {"api_key": "k", "Authorization": "Bearer x", "keep": 1, "csrf": "t"},
        "list": [{"token": "x", "value": 2}],
    }
    cleaned = sanitize_state(state)
    assert cleaned == {
        "name": "ok",
        "nested": {"keep": 1},
        "list": [{"value": 2}],
    }


def test_audit_write_sanitizes_even_if_caller_passes_secrets(session_factory, user_factory):
    user = user_factory("audit2@example.com")
    db = session_factory()
    try:
        entry = write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="user",
            entity_id=user.id,
            action="test.event",
            before_state={"password": "hunter2hunter2", "status": "active"},
            after_state={"session_token": "raw-token", "status": "changed"},
        )
        db.commit()
        assert entry.before_state == {"status": "active"}
        assert entry.after_state == {"status": "changed"}
        raw = db.scalar(select(AuditLog).where(AuditLog.id == entry.id))
        assert "hunter" not in str(raw.before_state)
        assert "raw-token" not in str(raw.after_state)
    finally:
        db.close()


def test_audit_endpoint_is_read_only(authed):
    client, headers = authed["client"], authed["headers"]
    client.post("/api/v1/portfolios", json={"name": "Main"}, headers=headers)
    listed = client.get("/api/v1/audit-log")
    assert listed.status_code == 200
    assert any(row["action"] == "portfolio.created" for row in listed.json())

    # No mutation routes exist on the audit resource.
    assert client.post("/api/v1/audit-log", json={}, headers=headers).status_code == 405
    some_id = listed.json()[0]["id"]
    assert client.put(f"/api/v1/audit-log/{some_id}", json={}, headers=headers).status_code in (404, 405)
    assert client.delete(f"/api/v1/audit-log/{some_id}", headers=headers).status_code in (404, 405)


def test_audit_is_user_scoped(authed, user_factory, session_factory):
    client, headers = authed["client"], authed["headers"]
    client.post("/api/v1/portfolios", json={"name": "Main"}, headers=headers)
    rows = client.get("/api/v1/audit-log").json()
    assert rows and all(row["user_id"] == str(authed["user"].id) for row in rows)

    # Rows for another user are not returned even when filtering by entity id.
    other = user_factory("other-audit@example.com")
    db = session_factory()
    try:
        write_audit(
            db,
            user_id=other.id,
            actor="user",
            entity_type="portfolio",
            entity_id=uuid.uuid4(),
            action="portfolio.created",
            after_state={"name": "Other"},
        )
        db.commit()
    finally:
        db.close()
    rows_after = client.get("/api/v1/audit-log").json()
    assert all(row["user_id"] == str(authed["user"].id) for row in rows_after)
    assert all(row["after_state"].get("name") != "Other" for row in rows_after)
