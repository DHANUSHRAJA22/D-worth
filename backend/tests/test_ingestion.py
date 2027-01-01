from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.errors import AppError
from app.models.ingestion import IngestionRecord, SyncRun
from app.models.ledger import PositionSnapshot, Transaction
from app.models.market import FxRate, Price
from app.models.portfolio import Account, Instrument, ProviderAccountLink
from app.providers.fixture import FIXTURE_INSTRUMENTS
from app.services.ingestion import IngestionService
from app.main import create_app
from tests.conftest import login_headers


def setup_fixture_accounts(client, headers) -> dict[str, str]:
    portfolio = client.post("/api/v1/portfolios", json={"name": "Main"}, headers=headers).json()
    pid = portfolio["id"]
    specs = [
        ("indian_broker", "Indian broker", "INR", "demo-in-1"),
        ("us_broker", "US broker", "USD", "demo-us-1"),
        ("mutual_fund_folio", "MF folio", "INR", "demo-mf-1"),
        ("other", "Other automatic", "INR", "demo-other-1"),
    ]
    accounts: dict[str, str] = {}
    for account_type, label, currency, ref in specs:
        account = client.post(
            "/api/v1/accounts",
            json={
                "portfolio_id": pid,
                "account_type": account_type,
                "label": label,
                "currency": currency,
                "entry_mode": "automatic",
            },
            headers=headers,
        )
        assert account.status_code == 201, account.text
        link = client.post(
            "/api/v1/provider-account-links",
            json={
                "provider_code": "fixture",
                "account_id": account.json()["id"],
                "external_account_ref": ref,
            },
            headers=headers,
        )
        assert link.status_code == 201, link.text
        accounts[account_type] = account.json()["id"]
    return accounts


def test_fixture_sync_all_ingests_with_provenance(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    accounts = setup_fixture_accounts(client, headers)
    response = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "all"}, headers=headers
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "succeeded"
    assert run["trigger"] == "manual"
    assert run["scope"] == "all"
    assert run["stats"]["failed"] == 0
    assert run["stats"]["conflicts"] == 0
    assert run["stats"]["created"] > 0
    assert run["finished_at"] is not None
    assert run["error_summary"] is None

    db = session_factory()
    try:
        # Instruments: 6 fixture instruments with fixture provenance.
        instruments = list(db.scalars(select(Instrument)).all())
        assert len(instruments) == len(FIXTURE_INSTRUMENTS) == 6
        assert all("(not real)" in i.name for i in instruments)
        assert all(i.metadata_.get("fixture") == "true" for i in instruments)

        # Transactions for ledger accounts only.
        txns = list(db.scalars(select(Transaction).order_by(Transaction.trade_date)).all())
        assert len(txns) == 4 + 2 + 1
        assert all(t.provider_code == "fixture" and t.status == "posted" for t in txns)
        assert all(t.external_id.startswith("fixture:fixture:demo-") for t in txns)
        assert all(t.currency in ("INR", "USD") for t in txns)
        txn_accounts = {t.account_id for t in txns}
        assert uuid.UUID(accounts["mutual_fund_folio"]) not in txn_accounts
        assert uuid.UUID(accounts["indian_broker"]) in txn_accounts
        assert uuid.UUID(accounts["us_broker"]) in txn_accounts
        assert uuid.UUID(accounts["other"]) in txn_accounts

        # Snapshot feed for the mutual fund folio only.
        snapshots = list(db.scalars(select(PositionSnapshot)).all())
        assert len(snapshots) == 1
        snapshot = snapshots[0]
        assert snapshot.account_id == uuid.UUID(accounts["mutual_fund_folio"])
        assert snapshot.provider_code == "fixture"
        assert snapshot.quantity == Decimal("100.50000000")
        assert snapshot.as_of == datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)

        # Prices: five EOD closes and one NAV, all fixture / eod.
        prices = list(db.scalars(select(Price)).all())
        assert len(prices) == 6
        assert sum(1 for p in prices if p.price_kind == "nav") == 1
        assert sum(1 for p in prices if p.price_kind == "eod_close") == 5
        assert all(p.source == "fixture" and p.freshness == "eod" for p in prices)

        # FX: one USD/INR fixture rate.
        fx = list(db.scalars(select(FxRate)).all())
        assert len(fx) == 1
        assert fx[0].base_currency == "USD" and fx[0].quote_currency == "INR"
        assert fx[0].rate == Decimal("88.2500000000")
        assert fx[0].source == "fixture" and fx[0].freshness == "eod"

        # O-08 Phase 1: raw_hash only, never raw payloads.
        records = list(db.scalars(select(IngestionRecord)).all())
        assert len(records) > 0
        assert all(r.raw_payload is None for r in records)
        assert all(len(r.raw_hash) == 64 for r in records)
        assert all(
            set(r.raw_hash) <= set("0123456789abcdef") for r in records
        )

        # Imported data is audited with the sync run reference.
        from app.models.audit import AuditLog

        actions = {row.action for row in db.scalars(select(AuditLog)).all()}
        assert {
            "transaction.imported",
            "position_snapshot.imported",
            "price.recorded",
            "fx_rate.recorded",
            "instrument.discovered",
            "sync_run.completed",
        } <= actions
    finally:
        db.close()


def test_fixture_sync_rerun_is_idempotent(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    first = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "all"}, headers=headers
    ).json()
    assert first["status"] == "succeeded"

    db = session_factory()
    try:
        from app.models.audit import AuditLog

        counts_before = {
            "transactions": db.scalar(select(func.count()).select_from(Transaction)),
            "snapshots": db.scalar(select(func.count()).select_from(PositionSnapshot)),
            "prices": db.scalar(select(func.count()).select_from(Price)),
            "fx": db.scalar(select(func.count()).select_from(FxRate)),
            "audit": db.scalar(select(func.count()).select_from(AuditLog)),
        }
    finally:
        db.close()

    second_response = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "all"}, headers=headers
    )
    assert second_response.status_code == 201
    second = second_response.json()
    assert second["id"] != first["id"]
    assert second["status"] == "succeeded"
    assert second["stats"]["created"] == 0
    assert second["stats"]["failed"] == 0
    assert second["stats"]["conflicts"] == 0
    assert second["stats"]["skipped"] == first["stats"]["created"]

    db = session_factory()
    try:
        counts_after = {
            "transactions": db.scalar(select(func.count()).select_from(Transaction)),
            "snapshots": db.scalar(select(func.count()).select_from(PositionSnapshot)),
            "prices": db.scalar(select(func.count()).select_from(Price)),
            "fx": db.scalar(select(func.count()).select_from(FxRate)),
            "audit": db.scalar(select(func.count()).select_from(AuditLog)),
        }
    finally:
        db.close()
    # Data rows are unchanged; the only new audit row is the run completion.
    assert counts_after["transactions"] == counts_before["transactions"]
    assert counts_after["snapshots"] == counts_before["snapshots"]
    assert counts_after["prices"] == counts_before["prices"]
    assert counts_after["fx"] == counts_before["fx"]
    assert counts_after["audit"] == counts_before["audit"] + 1

    history = client.get("/api/v1/sync-runs").json()
    assert [h["id"] for h in history][:2] == [second["id"], first["id"]]


def test_existing_provider_record_is_never_silently_overwritten(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    assert (
        client.post(
            "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "all"}, headers=headers
        ).json()["status"]
        == "succeeded"
    )

    db = session_factory()
    try:
        txn = db.scalar(
            select(Transaction).where(Transaction.external_id.like("%:txn:1")).limit(1)
        )
        local_fees = txn.fees_amount + Decimal("1.0000")
        # Simulate local divergence (e.g. manual correction) AND a provider
        # payload hash that differs from the originally ingested record.
        txn.fees_amount = local_fees
        record = db.scalar(
            select(IngestionRecord).where(
                IngestionRecord.entity_type == "transaction",
                IngestionRecord.external_id == txn.external_id,
            )
        )
        record.raw_hash = "0" * 64
        db.commit()
        txn_external_id = txn.external_id
        original_fees = None
    finally:
        db.close()

    rerun = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "all"}, headers=headers
    ).json()
    assert rerun["status"] == "partial"
    assert rerun["stats"]["conflicts"] == 1
    assert rerun["stats"]["failed"] == 0
    assert "conflicting provider payload" in rerun["error_summary"]

    db = session_factory()
    try:
        again = db.scalar(select(Transaction).where(Transaction.external_id == txn_external_id))
        # The local value is never silently overwritten by the provider replay.
        assert again.fees_amount == local_fees
        assert db.scalar(select(func.count()).select_from(Transaction)) == 7
        assert original_fees is None
    finally:
        db.close()


def test_partial_item_failure_is_sanitized_and_isolated(settings, session_factory, user_factory):
    user_factory("partial@example.com")
    failing_settings = settings.model_copy(
        update={
            "fixture_fail_external_id": "fixture:fixture:price:eod:FIXTURE:INEQ:ALPHA"
        }
    )
    application = create_app(failing_settings)
    application.state.session_factory = session_factory
    with TestClient(application, raise_server_exceptions=False) as client:
        headers = login_headers(client, "partial@example.com")
        setup_fixture_accounts(client, headers)
        response = client.post(
            "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "all"}, headers=headers
        )
        assert response.status_code == 201, response.text
        run = response.json()
        assert run["status"] == "partial"
        assert run["stats"]["failed"] == 1
        assert run["stats"]["created"] > 0
        assert run["error_summary"] is not None
        assert "Injected fixture item failure" in run["error_summary"]
        assert "Traceback" not in run["error_summary"]
        assert "FIXTURE:INEQ:ALPHA" in run["error_summary"] or "price" in run["error_summary"]

        # Other items were still imported; valuation makes the missing price explicit.
        valuation = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
        assert valuation["total_is_partial"] is True
        assert valuation["unpriced_count"] == 1
        unpriced = [p for p in valuation["positions"] if p["status"] == "unpriced"]
        assert len(unpriced) == 1
        assert unpriced[0]["instrument_name"] == "Fixture Indian Equity Alpha (not real)"
        assert unpriced[0]["value_inr"] is None
        assert "No price available" in unpriced[0]["warning"]


def test_mixed_feed_is_rejected_by_ingestion(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    accounts = setup_fixture_accounts(client, headers)
    # First sync only the mutual fund snapshot.
    client.post("/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "holdings"}, headers=headers)
    db = session_factory()
    try:
        # Point the mutual fund account at an indian-broker feed by creating a
        # ledger transaction directly, then rerun holdings: ingestion must
        # reject mixing ledger and snapshot data.
        account = db.get(Account, uuid.UUID(accounts["mutual_fund_folio"]))
        instrument = db.scalar(select(Instrument).limit(1))
        db.add(
            Transaction(
                user_id=account.user_id,
                account_id=account.id,
                instrument_id=instrument.id,
                transaction_type="buy",
                trade_date=date(2026, 12, 1),
                quantity=Decimal("1.00000000"),
                currency="INR",
                status="posted",
            )
        )
        db.commit()
    finally:
        db.close()

    rerun = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "holdings"}, headers=headers
    ).json()
    assert rerun["status"] == "failed"
    assert rerun["stats"]["failed"] == 1
    assert "mixed feed not supported" in rerun["error_summary"]


def test_single_flight_guard_returns_409(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    user_id = authed["user"].id
    db = session_factory()
    try:
        running = SyncRun(
            user_id=user_id,
            provider_code="fixture",
            scope="prices",
            trigger="scheduled",
            status="running",
            stats={},
        )
        db.add(running)
        db.commit()
        running_id = str(running.id)
    finally:
        db.close()

    response = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "prices"}, headers=headers
    )
    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == "sync_in_flight"
    assert body["error"]["details"][0]["message"] == running_id
    assert response.headers.get("Retry-After")

    # A different scope can still start.
    other = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "fx"}, headers=headers
    )
    assert other.status_code == 201


def test_sync_provider_gating_and_validation(authed, settings, session_factory, user_factory):
    client, headers = authed["client"], authed["headers"]
    # Unknown/unavailable provider rejected.
    unknown = client.post(
        "/api/v1/sync-runs", json={"provider_code": "groww", "scope": "all"}, headers=headers
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "provider_unavailable"
    # Invalid scope is rejected by schema validation.
    bad_scope = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "everything"}, headers=headers
    )
    assert bad_scope.status_code == 422
    # Another user's account cannot be targeted.
    other = user_factory("other-sync@example.com")
    db = session_factory()
    try:
        # Create an account for the other user directly to test account ownership.
        from app.models.portfolio import Portfolio

        portfolio = Portfolio(user_id=other.id, name="Other", base_currency="INR")
        db.add(portfolio)
        db.flush()
        account = Account(
            user_id=other.id,
            portfolio_id=portfolio.id,
            account_type="indian_broker",
            label="Other broker",
            currency="INR",
            entry_mode="automatic",
        )
        db.add(account)
        db.commit()
        other_account_id = str(account.id)
    finally:
        db.close()
    target = client.post(
        "/api/v1/sync-runs",
        json={"provider_code": "fixture", "scope": "all", "account_id": other_account_id},
        headers=headers,
    )
    assert target.status_code == 404

    # Fixture mode disabled -> explicit provider_unavailable.
    disabled_settings = settings.model_copy(update={"fixture_mode": False})
    db = session_factory()
    try:
        with __import__("pytest").raises(AppError) as exc:
            IngestionService(db, disabled_settings).run_sync(
                provider_code="fixture", scope="all", trigger="manual", user_id=authed["user"].id
            )
        assert exc.value.code == "provider_unavailable"
    finally:
        db.close()


def test_sync_run_history_is_user_scoped_and_paginated(authed, user_factory, session_factory):
    client, headers = authed["client"], authed["headers"]
    for scope in ("fx", "prices", "nav"):
        r = client.post(
            "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": scope}, headers=headers
        )
        assert r.status_code == 201
    listed = client.get("/api/v1/sync-runs?limit=2").json()
    assert len(listed) == 2
    assert client.get("/api/v1/sync-runs?limit=0").status_code == 422
    assert client.get("/api/v1/sync-runs?offset=-1").status_code == 422
    first_run = client.get("/api/v1/sync-runs?limit=1").json()[0]
    assert client.get(f"/api/v1/sync-runs/{first_run['id']}").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200  # still signed in

    other = user_factory("other-history@example.com")
    assert other is not None
    other_ids = [row["id"] for row in listed]
    # All listed runs belong to the authenticated user.
    assert all(row["user_id"] == str(authed["user"].id) for row in listed)
    assert len(set(other_ids)) == len(other_ids)
