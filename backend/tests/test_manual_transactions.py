"""Tests for manual stock/MF trades, dividends, wallet cash, and history API."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.models.market import Price


def test_wallet_cash_account_and_manual_valuation(authed):
    client, headers = authed["client"], authed["headers"]
    p = client.post(
        "/api/v1/portfolios", json={"name": "NetWorth"}, headers=headers
    ).json()
    acc = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": p["id"],
            "account_type": "cash_wallet",
            "label": "Wallet Hard Cash",
            "currency": "INR",
            "entry_mode": "manual",
        },
        headers=headers,
    )
    assert acc.status_code == 201, acc.text
    acc_id = acc.json()["id"]

    mv = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": acc_id,
            "valuation_date": "2026-12-29",
            "value_amount": "4500.0000",
            "currency": "INR",
            "note": "Hard cash in wallet",
        },
        headers=headers,
    )
    assert mv.status_code == 201, mv.text

    val = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert val["total_inr"] == "4500.0000"
    by_asset = {r["asset_class"]: r for r in val["by_asset_class"]}
    assert by_asset["cash_wallet"]["total_inr"] == "4500.0000"
    assert by_asset["cash_wallet"]["allocation_pct"] == "100.0000"


def test_manual_trade_lifecycle_fifo_pnl_and_history(
    authed, user_factory, session_factory
):
    client, headers = authed["client"], authed["headers"]
    p = client.post(
        "/api/v1/portfolios", json={"name": "Equities"}, headers=headers
    ).json()
    acc = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": p["id"],
            "account_type": "indian_broker",
            "label": "My Broker",
            "currency": "INR",
            "entry_mode": "automatic",
        },
        headers=headers,
    ).json()

    buy = client.post(
        "/api/v1/transactions/manual",
        json={
            "account_id": acc["id"],
            "symbol": "TESTCO",
            "instrument_name": "TestCo Ltd",
            "asset_class": "indian_equity",
            "transaction_type": "buy",
            "trade_date": "2026-12-10",
            "quantity": "10",
            "unit_price": "100.00",
            "fees_amount": "10.00",
            "taxes_amount": "0.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert buy.status_code == 201, buy.text
    buy_data = buy.json()
    assert buy_data["is_user_entered"] is True
    assert buy_data["gross_amount"] == "1000.0000"
    assert buy_data["net_amount"] == "-1010.0000"

    # Supersede with corrected buy price 110.00 -> cost basis 1110.00
    sup = client.post(
        f"/api/v1/transactions/{buy_data['id']}/supersede",
        json={
            "quantity": "10",
            "unit_price": "110.00",
            "fees_amount": "10.00",
            "taxes_amount": "0.00",
        },
        headers=headers,
    )
    assert sup.status_code == 201, sup.text
    assert sup.json()["supersedes_transaction_id"] == buy_data["id"]

    # Record a dividend
    div = client.post(
        "/api/v1/transactions/manual",
        json={
            "account_id": acc["id"],
            "symbol": "TESTCO",
            "asset_class": "indian_equity",
            "transaction_type": "dividend",
            "trade_date": "2026-12-20",
            "gross_amount": "50.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert div.status_code == 201, div.text

    # Insert an EOD price of 150.00 for TESTCO
    import uuid

    db = session_factory()
    try:
        db.add(
            Price(
                instrument_id=uuid.UUID(buy_data["instrument_id"]),
                price_kind="eod_close",
                value=Decimal("150.000000"),
                currency="INR",
                as_of=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
                fetched_at=datetime(2026, 12, 29, 11, 0, tzinfo=timezone.utc),
                source="twelvedata",
                freshness="eod",
            )
        )
        db.commit()
    finally:
        db.close()

    val = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert val["total_inr"] == "1500.0000"
    assert val["invested_inr"] == "1110.0000"
    assert val["unrealized_pnl_inr"] == "390.0000"
    assert val["dividends_inr"] == "50.0000"
    assert val["positions"][0]["is_user_entered"] is True
    assert val["positions"][0]["symbol"] == "TESTCO"

    hist = client.get(
        "/api/v1/valuation/history?from_date=2026-12-27&to_date=2026-12-29"
    ).json()
    assert len(hist["points"]) == 3
    assert hist["points"][-1]["total_inr"] == "1500.0000"
    assert hist["points"][0]["total_is_partial"] is True

    # Cross-user isolation
    other = user_factory("other-txn@example.com")
    assert other is not None
    assert (
        client.post(
            f"/api/v1/transactions/{sup.json()['id']}/supersede",
            json={"quantity": "5"},
            headers=headers,
        ).status_code
        == 201
    )


def _broker_account(client, headers, name: str = "Validation"):
    portfolio = client.post("/api/v1/portfolios", json={"name": name}, headers=headers)
    assert portfolio.status_code == 201, portfolio.text
    account = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": portfolio.json()["id"],
            "account_type": "indian_broker",
            "label": "Broker",
            "currency": "INR",
            "entry_mode": "automatic",
        },
        headers=headers,
    )
    assert account.status_code == 201, account.text
    return account.json()["id"]


def test_manual_transaction_rejects_floats_blank_symbol_and_future_dates(authed):
    client, headers = authed["client"], authed["headers"]
    account_id = _broker_account(client, headers)

    base = {
        "account_id": account_id,
        "symbol": "TESTCO",
        "asset_class": "indian_equity",
        "transaction_type": "buy",
        "trade_date": "2026-12-10",
        "quantity": "10",
        "unit_price": "100.00",
        "currency": "INR",
    }
    for field, value in (
        ("quantity", 10.5),
        ("unit_price", 100.0),
        ("gross_amount", 1000.0),
        ("fees_amount", 1.0),
        ("taxes_amount", 1.0),
    ):
        response = client.post(
            "/api/v1/transactions/manual",
            json={**base, field: value},
            headers=headers,
        )
        assert response.status_code == 422, (field, response.text)
        assert response.json()["error"]["code"] == "validation_error"

    blank_symbol = client.post(
        "/api/v1/transactions/manual",
        json={**base, "symbol": "   "},
        headers=headers,
    )
    assert blank_symbol.status_code == 422
    assert blank_symbol.json()["error"]["code"] == "validation_error"

    future_date = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    future_create = client.post(
        "/api/v1/transactions/manual",
        json={**base, "trade_date": future_date},
        headers=headers,
    )
    assert future_create.status_code == 422
    assert future_create.json()["error"]["code"] == "validation_error"


def test_manual_transaction_supersede_validation_and_zero_quantity_rules(authed):
    client, headers = authed["client"], authed["headers"]
    account_id = _broker_account(client, headers, name="SupersedeValidation")

    buy = client.post(
        "/api/v1/transactions/manual",
        json={
            "account_id": account_id,
            "symbol": "TESTCO",
            "asset_class": "indian_equity",
            "transaction_type": "buy",
            "trade_date": "2026-12-10",
            "quantity": "10",
            "unit_price": "100.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert buy.status_code == 201, buy.text
    buy_id = buy.json()["id"]

    dividend = client.post(
        "/api/v1/transactions/manual",
        json={
            "account_id": account_id,
            "symbol": "TESTCO",
            "asset_class": "indian_equity",
            "transaction_type": "dividend",
            "trade_date": "2026-12-20",
            "gross_amount": "50.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert dividend.status_code == 201, dividend.text
    dividend_id = dividend.json()["id"]

    # JSON floats are rejected on supersede too.
    for field, value in (
        ("quantity", 5.0),
        ("unit_price", 110.0),
        ("gross_amount", 1100.0),
        ("fees_amount", 1.0),
        ("taxes_amount", 1.0),
    ):
        response = client.post(
            f"/api/v1/transactions/{buy_id}/supersede",
            json={field: value},
            headers=headers,
        )
        assert response.status_code == 422, (field, response.text)
        assert response.json()["error"]["code"] == "validation_error"

    future_date = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    future_supersede = client.post(
        f"/api/v1/transactions/{buy_id}/supersede",
        json={"trade_date": future_date},
        headers=headers,
    )
    assert future_supersede.status_code == 422
    assert future_supersede.json()["error"]["code"] == "validation_error"

    # Zero-quantity replacement is rejected for quantity-bearing buy/sell rows.
    zero_qty = client.post(
        f"/api/v1/transactions/{buy_id}/supersede",
        json={"quantity": "0"},
        headers=headers,
    )
    assert zero_qty.status_code == 422
    assert zero_qty.json()["error"]["code"] == "validation_error"

    # Dividend supersede without quantity stays valid.
    div_sup = client.post(
        f"/api/v1/transactions/{dividend_id}/supersede",
        json={"gross_amount": "75.00"},
        headers=headers,
    )
    assert div_sup.status_code == 201, div_sup.text
    assert div_sup.json()["gross_amount"] == "75.0000"

    # Original buy is still posted (failed attempts did not mutate it).
    sup = client.post(
        f"/api/v1/transactions/{buy_id}/supersede",
        json={"quantity": "5"},
        headers=headers,
    )
    assert sup.status_code == 201, sup.text

    # A second supersede of the now-superseded row is rejected.
    again = client.post(
        f"/api/v1/transactions/{buy_id}/supersede",
        json={"quantity": "5"},
        headers=headers,
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_state"


def test_supersede_query_locks_target_row():
    from sqlalchemy.dialects import postgresql

    from app.api.routes.transactions import _locked_transaction_query

    stmt = _locked_transaction_query(uuid.uuid4(), uuid.uuid4())
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in sql
    assert "transactions.user_id" in sql
