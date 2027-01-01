from __future__ import annotations

from decimal import Decimal

from app.models.portfolio import Instrument
from tests.conftest import login_headers


def setup_cash_account(client, headers) -> tuple[str, str]:
    portfolio = client.post("/api/v1/portfolios", json={"name": "Main"}, headers=headers).json()
    account = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": portfolio["id"],
            "account_type": "cash",
            "label": "Cash",
            "currency": "INR",
            "entry_mode": "manual",
        },
        headers=headers,
    ).json()
    return portfolio["id"], account["id"]


def test_create_and_list_manual_valuation(authed):
    client, headers = authed["client"], authed["headers"]
    _pid, account_id = setup_cash_account(client, headers)
    response = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": "50000.50",
            "currency": "INR",
            "quantity": "100",
            "quantity_unit": "unit",
            "note": "Bank balance",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["value_amount"] == "50000.50"
    assert body["quantity"] == "100"
    assert body["source_kind"] == "MANUAL"
    assert body["freshness"] == "manual"
    assert body["status"] == "active"
    assert body["entered_by"] == str(authed["user"].id)
    assert body["supersedes_id"] is None

    # Values are returned as decimal strings, not JSON numbers.
    assert isinstance(body["value_amount"], str)
    listed = client.get("/api/v1/manual-valuations").json()
    assert len(listed) == 1
    assert listed[0]["id"] == body["id"]
    assert client.get(f"/api/v1/manual-valuations/{body['id']}").json()["id"] == body["id"]


def test_manual_valuation_input_validation(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    pid, account_id = setup_cash_account(client, headers)

    # Quantity requires a unit and vice versa.
    no_unit = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": "100.00",
            "currency": "INR",
            "quantity": "5",
        },
        headers=headers,
    )
    assert no_unit.status_code == 422
    no_qty = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": "100.00",
            "currency": "INR",
            "quantity_unit": "gram",
        },
        headers=headers,
    )
    assert no_qty.status_code == 422

    # Over-scale and overflow are rejected without silent rounding/truncation.
    for bad_value in ("10.12345", "10000000000000000", "-1", "NaN", "abc"):
        bad = client.post(
            "/api/v1/manual-valuations",
            json={
                "account_id": account_id,
                "valuation_date": "2026-12-29",
                "value_amount": bad_value,
                "currency": "INR",
            },
            headers=headers,
        )
        assert bad.status_code == 422, (bad_value, bad.text)

    # JSON floats are rejected in financial fields.
    as_float = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": 10.5,
            "currency": "INR",
        },
        headers=headers,
    )
    assert as_float.status_code == 422
    assert as_float.json()["error"]["code"] == "validation_error"

    # Unknown/other user's account -> 404.
    import uuid

    missing = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": str(uuid.uuid4()),
            "valuation_date": "2026-12-29",
            "value_amount": "1.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert missing.status_code == 404

    # Market-security accounts cannot receive manual valuations.
    broker = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": pid,
            "account_type": "indian_broker",
            "label": "Broker",
            "currency": "INR",
            "entry_mode": "automatic",
        },
        headers=headers,
    ).json()
    broker_attempt = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": broker["id"],
            "valuation_date": "2026-12-29",
            "value_amount": "100.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert broker_attempt.status_code == 422
    assert broker_attempt.json()["error"]["code"] == "invalid_account_entry_mode"

    # Market-security instruments cannot be referenced by manual valuations.
    db = session_factory()
    try:
        instrument = Instrument(
            asset_class="indian_equity", name="Market security", currency="INR"
        )
        db.add(instrument)
        db.commit()
        market_instrument_id = str(instrument.id)
    finally:
        db.close()
    market_instrument = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "instrument_id": market_instrument_id,
            "valuation_date": "2026-12-29",
            "value_amount": "100.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert market_instrument.status_code == 422

    # Inactive accounts cannot receive valuations.
    client.patch(f"/api/v1/accounts/{account_id}", json={"is_active": False}, headers=headers)
    inactive = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": "100.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert inactive.status_code == 422


def test_duplicate_active_valuation_rejected(authed):
    client, headers = authed["client"], authed["headers"]
    _pid, account_id = setup_cash_account(client, headers)
    payload = {
        "account_id": account_id,
        "valuation_date": "2026-12-29",
        "value_amount": "100.00",
        "currency": "INR",
    }
    assert client.post("/api/v1/manual-valuations", json=payload, headers=headers).status_code == 201
    dup = client.post("/api/v1/manual-valuations", json=payload, headers=headers)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_valuation"


def test_supersede_preserves_history_and_audits_atomically(authed):
    client, headers = authed["client"], authed["headers"]
    _pid, account_id = setup_cash_account(client, headers)
    original = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": "1000.00",
            "currency": "INR",
        },
        headers=headers,
    ).json()

    replacement = client.post(
        f"/api/v1/manual-valuations/{original['id']}/supersede",
        json={
            "valuation_date": "2026-12-29",
            "value_amount": "1250.00",
            "currency": "INR",
            "note": "Corrected balance",
        },
        headers=headers,
    )
    assert replacement.status_code == 201, replacement.text
    new = replacement.json()
    assert new["id"] != original["id"]
    assert new["supersedes_id"] == original["id"]
    assert new["value_amount"] == "1250.00"
    assert new["status"] == "active"

    # Original row is retained and marked superseded; amount is unchanged.
    old_after = client.get(f"/api/v1/manual-valuations/{original['id']}").json()
    assert old_after["status"] == "superseded"
    assert Decimal(old_after["value_amount"]) == Decimal("1000.00")

    active = client.get("/api/v1/manual-valuations?status=active").json()
    assert [row["id"] for row in active] == [new["id"]]
    history = client.get("/api/v1/manual-valuations?status=superseded").json()
    assert [row["id"] for row in history] == [original["id"]]
    everything = client.get("/api/v1/manual-valuations?status=all").json()
    assert {row["id"] for row in everything} == {original["id"], new["id"]}

    # Superseding a superseded row is rejected.
    again = client.post(
        f"/api/v1/manual-valuations/{original['id']}/supersede",
        json={"valuation_date": "2026-12-30", "value_amount": "1.00", "currency": "INR"},
        headers=headers,
    )
    assert again.status_code == 409

    # Audit trail: created, superseded, created — all same user, no secrets.
    audit = client.get("/api/v1/audit-log?entity_type=manual_valuation").json()
    actions = sorted(row["action"] for row in audit)
    assert actions == [
        "manual_valuation.created",
        "manual_valuation.created",
        "manual_valuation.superseded",
    ]
    superseded_audit = next(row for row in audit if row["action"] == "manual_valuation.superseded")
    assert superseded_audit["before_state"]["status"] == "active"
    assert superseded_audit["after_state"]["status"] == "superseded"
    assert Decimal(superseded_audit["after_state"]["value_amount"]) == Decimal("1000.00")


def test_supersede_conflicting_date_is_rejected_atomically(authed):
    client, headers = authed["client"], authed["headers"]
    _pid, account_id = setup_cash_account(client, headers)
    day1 = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-28",
            "value_amount": "100.00",
            "currency": "INR",
        },
        headers=headers,
    ).json()
    day2 = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": "2026-12-29",
            "value_amount": "200.00",
            "currency": "INR",
        },
        headers=headers,
    ).json()
    # Moving day1's replacement onto day2's date conflicts with an active valuation.
    conflict = client.post(
        f"/api/v1/manual-valuations/{day1['id']}/supersede",
        json={"valuation_date": "2026-12-29", "value_amount": "300.00", "currency": "INR"},
        headers=headers,
    )
    assert conflict.status_code == 409
    # Rolled back: day1 is still active and unchanged.
    assert client.get(f"/api/v1/manual-valuations/{day1['id']}").json()["status"] == "active"
    assert client.get(f"/api/v1/manual-valuations/{day2['id']}").json()["status"] == "active"


def test_pagination_bounds(authed):
    client, headers = authed["client"], authed["headers"]
    assert client.get("/api/v1/manual-valuations?limit=500").status_code == 422
    assert client.get("/api/v1/manual-valuations?limit=0").status_code == 422
    assert client.get("/api/v1/manual-valuations?offset=-1").status_code == 422
    assert client.get("/api/v1/manual-valuations?status=bogus").status_code == 422
