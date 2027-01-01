from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError
from app.services import portfolio as portfolio_service
from tests.conftest import login_headers


def create_portfolio(client, headers, name="Main") -> dict:
    response = client.post("/api/v1/portfolios", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def create_account(client, headers, portfolio_id, **overrides) -> dict:
    payload = {
        "portfolio_id": portfolio_id,
        "account_type": "cash",
        "label": "Cash",
        "currency": "INR",
        "entry_mode": "manual",
    }
    payload.update(overrides)
    return client.post("/api/v1/accounts", json=payload, headers=headers)


def test_portfolio_crud_and_default_invariant(authed):
    client, headers = authed["client"], authed["headers"]
    first = create_portfolio(client, headers, "Main")
    assert first["is_default"] is True
    assert first["base_currency"] == "INR"

    second = create_portfolio(client, headers, "Family")
    assert second["is_default"] is False

    # Duplicate name per user rejected.
    dup = client.post("/api/v1/portfolios", json={"name": "Main"}, headers=headers)
    assert dup.status_code == 409

    # Setting the second as default clears the first.
    patched = client.patch(
        f"/api/v1/portfolios/{second['id']}", json={"is_default": True}, headers=headers
    )
    assert patched.status_code == 200 and patched.json()["is_default"] is True
    listed = client.get("/api/v1/portfolios").json()
    defaults = [p for p in listed if p["is_default"]]
    assert [p["id"] for p in defaults] == [second["id"]]

    # The last default cannot be unset.
    unset = client.patch(
        f"/api/v1/portfolios/{second['id']}", json={"is_default": False}, headers=headers
    )
    assert unset.status_code == 422

    renamed = client.patch(
        f"/api/v1/portfolios/{first['id']}", json={"name": "Long term"}, headers=headers
    )
    assert renamed.status_code == 200 and renamed.json()["name"] == "Long term"
    assert client.get(f"/api/v1/portfolios/{first['id']}").json()["name"] == "Long term"


def test_account_type_and_entry_mode_invariant(authed):
    client, headers = authed["client"], authed["headers"]
    pid = create_portfolio(client, headers)["id"]

    # Market-security accounts must be automatic.
    bad = create_account(
        client, headers, pid, account_type="indian_broker", entry_mode="manual"
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_account_entry_mode"

    broker = create_account(
        client, headers, pid, account_type="indian_broker", label="Broker", entry_mode="automatic"
    )
    assert broker.status_code == 201
    assert broker.json()["entry_mode"] == "automatic"

    # Manual-only asset types accept manual entry.
    cash = create_account(client, headers, pid, account_type="cash", entry_mode="manual")
    assert cash.status_code == 201
    # ...and also automatic where the asset supports provider feeds (cash is allowed).
    auto_cash = create_account(
        client, headers, pid, account_type="cash", label="Auto cash", entry_mode="automatic"
    )
    assert auto_cash.status_code == 201

    # Invalid account type is rejected by schema validation.
    invalid = create_account(client, headers, pid, account_type="crypto", entry_mode="manual")
    assert invalid.status_code == 422

    # Update/deactivate account.
    updated = client.patch(
        f"/api/v1/accounts/{cash.json()['id']}",
        json={"label": "Cash wallet", "is_active": False},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["label"] == "Cash wallet"
    assert updated.json()["is_active"] is False

    listed = client.get(f"/api/v1/accounts?portfolio_id={pid}").json()
    assert len(listed) == 3


def test_instruments_and_provider_links(authed):
    client, headers = authed["client"], authed["headers"]
    providers = client.get("/api/v1/providers").json()
    codes = {p["code"]: p for p in providers}
    assert codes["fixture"]["status"] == "available"
    assert codes["amfi"]["status"] == "planned"
    assert codes["indmoney"]["status"] == "unsupported"

    # Manual instrument registration only for non-market classes.
    good = client.post(
        "/api/v1/instruments",
        json={"asset_class": "physical_gold", "name": "24K coins", "currency": "INR"},
        headers=headers,
    )
    assert good.status_code == 201, good.text
    assert good.json()["metadata"]["manual_registration"] is True
    assert good.json()["isin"] is None

    bad = client.post(
        "/api/v1/instruments",
        json={"asset_class": "indian_equity", "name": "Reliance", "currency": "INR"},
        headers=headers,
    )
    assert bad.status_code == 422

    pid = create_portfolio(client, headers)["id"]
    cash = create_account(client, headers, pid).json()
    broker = create_account(
        client, headers, pid, account_type="indian_broker", label="Broker", entry_mode="automatic"
    ).json()

    # Links require an automatic account.
    manual_link = client.post(
        "/api/v1/provider-account-links",
        json={"provider_code": "fixture", "account_id": cash["id"], "external_account_ref": "cash-1"},
        headers=headers,
    )
    assert manual_link.status_code == 422

    # Unavailable provider rejected.
    planned = client.post(
        "/api/v1/provider-account-links",
        json={"provider_code": "amfi", "account_id": broker["id"], "external_account_ref": "amfi-1"},
        headers=headers,
    )
    assert planned.status_code == 422
    unknown = client.post(
        "/api/v1/provider-account-links",
        json={"provider_code": "nope", "account_id": broker["id"], "external_account_ref": "x"},
        headers=headers,
    )
    assert unknown.status_code == 404

    link = client.post(
        "/api/v1/provider-account-links",
        json={"provider_code": "fixture", "account_id": broker["id"], "external_account_ref": "demo-in-1"},
        headers=headers,
    )
    assert link.status_code == 201
    link_id = link.json()["id"]

    dup = client.post(
        "/api/v1/provider-account-links",
        json={"provider_code": "fixture", "account_id": broker["id"], "external_account_ref": "demo-in-1"},
        headers=headers,
    )
    assert dup.status_code == 409

    disabled = client.post(f"/api/v1/provider-account-links/{link_id}/disable", headers=headers)
    assert disabled.status_code == 200 and disabled.json()["status"] == "disabled"
    listed = client.get("/api/v1/provider-account-links").json()
    assert [item["status"] for item in listed] == ["disabled"]


def test_cross_user_access_returns_404_everywhere(app, client, user_factory, session_factory):
    user_factory("first@example.com")
    second = user_factory("second@example.com")
    headers = login_headers(client, "first@example.com")
    pid = create_portfolio(client, headers)["id"]
    account = create_account(client, headers, pid).json()
    valuation = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account["id"],
            "valuation_date": "2026-12-29",
            "value_amount": "1000.00",
            "currency": "INR",
        },
        headers=headers,
    ).json()
    sync_run = client.post(
        "/api/v1/sync-runs", json={"provider_code": "fixture", "scope": "fx"}, headers=headers
    ).json()
    # fx sync run created by first user; second user's own trigger gets its own run.
    assert sync_run["user_id"]

    with TestClient(app) as second_client:
        second_headers = login_headers(second_client, "second@example.com")
        assert second_client.get(f"/api/v1/portfolios/{pid}").status_code == 404
        assert (
            second_client.patch(
                f"/api/v1/portfolios/{pid}", json={"name": "Hijack"}, headers=second_headers
            ).status_code
            == 404
        )
        assert second_client.get(f"/api/v1/accounts/{account['id']}").status_code == 404
        assert (
            second_client.patch(
                f"/api/v1/accounts/{account['id']}", json={"label": "Hijack"}, headers=second_headers
            ).status_code
            == 404
        )
        # Cannot create an account inside another user's portfolio.
        assert (
            create_account(second_client, second_headers, pid).status_code == 404
        )
        assert (
            second_client.get(f"/api/v1/manual-valuations/{valuation['id']}").status_code == 404
        )
        assert (
            second_client.post(
                f"/api/v1/manual-valuations/{valuation['id']}/supersede",
                json={
                    "valuation_date": "2026-12-30",
                    "value_amount": "1.00",
                    "currency": "INR",
                },
                headers=second_headers,
            ).status_code
            == 404
        )
        assert second_client.get(f"/api/v1/sync-runs/{sync_run['id']}").status_code == 404
        second_audit = second_client.get("/api/v1/audit-log").json()
        assert all(row["user_id"] == str(second.id) for row in second_audit)
        assert all(row["entity_id"] != pid for row in second_audit)
        assert second_client.get("/api/v1/valuation").json()["positions"] == []
        # Second user's sync list never includes first user's run.
        ids = [run["id"] for run in second_client.get("/api/v1/sync-runs").json()]
        assert sync_run["id"] not in ids
        # Empty list for second user portfolios.
        assert second_client.get("/api/v1/portfolios").json() == []

    # Service-layer ownership check (not only HTTP).
    db = session_factory()
    try:
        with pytest.raises(AppError) as exc:
            portfolio_service.get_portfolio(db, second, uuid.UUID(pid))
        assert exc.value.status_code == 404
        with pytest.raises(AppError) as exc2:
            portfolio_service.get_account(db, second, uuid.UUID(account["id"]))
        assert exc2.value.status_code == 404
    finally:
        db.close()
