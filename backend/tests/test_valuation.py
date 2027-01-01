from __future__ import annotations

import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import select

from app.models.ledger import PositionSnapshot, Transaction
from app.models.market import FxRate, Price
from app.models.portfolio import Account, Instrument
from app.services.valuation import compute_valuation
from tests.conftest import login_headers


def sync_all(client, headers, **overrides):
    payload = {"provider_code": "fixture", "scope": "all"}
    payload.update(overrides)
    response = client.post("/api/v1/sync-runs", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def setup_manual_account(
    client, headers, *, label: str, currency: str, account_type: str = "cash"
) -> str:
    portfolio = client.get("/api/v1/portfolios").json()
    if portfolio:
        pid = portfolio[0]["id"]
    else:
        pid = client.post(
            "/api/v1/portfolios", json={"name": "Main"}, headers=headers
        ).json()["id"]
    response = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": pid,
            "account_type": account_type,
            "label": label,
            "currency": currency,
            "entry_mode": "manual",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_manual_valuation(
    client,
    headers,
    account_id: str,
    *,
    amount: str,
    currency: str,
    day: str = "2026-12-29",
):
    response = client.post(
        "/api/v1/manual-valuations",
        json={
            "account_id": account_id,
            "valuation_date": day,
            "value_amount": amount,
            "currency": currency,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_empty_valuation_returns_zero_total_and_no_positions(authed):
    client, headers = authed["client"], authed["headers"]
    response = client.get("/api/v1/valuation?valuation_date=2026-12-29")
    assert response.status_code == 200
    body = response.json()
    assert body["total_inr"] == "0.0000"
    assert body["total_is_partial"] is False
    assert body["positions"] == []
    assert body["warnings"] == []
    assert body["reporting_currency"] == "INR"
    assert body["valuation_date"] == "2026-12-29"


def test_fixture_golden_valuation_with_full_provenance(authed):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    assert sync_all(client, headers)["status"] == "succeeded"

    response = client.get("/api/v1/valuation?valuation_date=2026-12-29")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_is_partial"] is False
    assert body["unpriced_count"] == 0
    assert body["unconvertible_count"] == 0
    assert body["stale_count"] == 0
    assert body["warnings"] == []
    # 17,553.00 INR + 189,049.15 INR + 19,700.00 INR + 4,590.72945 INR ->
    # sum full precision then round once at the presentation boundary.
    assert body["total_inr"] == "230892.8795"

    positions = {p["account_label"]: p for p in body["positions"]}
    assert set(positions) == {
        "Indian broker",
        "US broker",
        "MF folio",
        "Other automatic",
    }

    # Indian broker: ALPHA 10+5-3=12 @ 1342.5; GOLD 20 @ 72.15.
    by_account: dict[str, list[dict]] = {}
    for p in body["positions"]:
        by_account.setdefault(p["account_label"], []).append(p)
    indian = {p["instrument_name"]: p for p in by_account["Indian broker"]}
    alpha = indian["Fixture Indian Equity Alpha (not real)"]
    assert alpha["quantity"] == "12.00000000"
    assert alpha["native_value"] == "16110.0000"
    assert alpha["value_inr"] == "16110.0000"
    assert alpha["status"] == "priced"
    assert alpha["is_manual"] is False
    assert alpha["holding_source"] == "ledger"
    assert alpha["holding_as_of"] == "2026-12-20"
    assert alpha["price"]["value"] == "1342.500000"
    assert alpha["price"]["price_kind"] == "eod_close"
    assert alpha["price"]["source"] == "fixture"
    assert alpha["price"]["freshness"] == "eod"
    assert alpha["price"]["as_of"].startswith("2026-12-29T10:00:00")
    assert alpha["fx"] is None

    gold = indian["Fixture Gold ETF (not real)"]
    assert gold["native_value"] == "1443.0000"
    assert gold["value_inr"] == "1443.0000"

    # US broker positions are converted with the fixture USD/INR rate and
    # carry both price and FX provenance.
    us = {p["instrument_name"]: p for p in by_account["US broker"]}
    beta = us["Fixture US Equity Beta (not real)"]
    assert beta["quantity"] == "8.00000000"
    assert beta["currency"] == "USD"
    assert beta["native_value"] == "1299.2000"
    assert beta["value_inr"] == "114654.4000"
    assert beta["fx"]["source"] == "fixture"
    assert beta["fx"]["rate"] == "88.2500000000"
    assert beta["fx"]["as_of"] == "2026-12-29"
    assert beta["fx"]["base_currency"] == "USD"
    assert beta["fx"]["quote_currency"] == "INR"
    assert beta["price"]["freshness"] == "eod"
    us_etf = us["Fixture US ETF (not real)"]
    assert us_etf["native_value"] == "843.0000"
    assert us_etf["value_inr"] == "74394.7500"

    # Mutual fund folio comes from the snapshot feed and uses NAV provenance.
    mf = by_account["MF folio"][0]
    assert mf["holding_source"] == "snapshot"
    assert mf["quantity"] == "100.50000000"
    assert mf["price"]["price_kind"] == "nav"
    assert mf["price"]["value"] == "45.678900"
    assert mf["native_value"] == "4590.7295"
    assert mf["value_inr"] == "4590.7295"

    sgb = by_account["Other automatic"][0]
    assert sgb["instrument_name"] == "Fixture Sovereign Gold Bond 2030 (not real)"
    assert sgb["native_value"] == "19700.0000"

    # Decimal fields are JSON strings, never JSON numbers.
    assert isinstance(body["total_inr"], str)
    assert isinstance(alpha["value_inr"], str)
    assert isinstance(alpha["price"]["value"], str)


def test_manual_valuations_and_fx_conversion(authed):
    client, headers = authed["client"], authed["headers"]
    inr_account = setup_manual_account(
        client, headers, label="Bank cash", currency="INR"
    )
    usd_account = setup_manual_account(
        client, headers, label="USD cash", currency="USD"
    )
    add_manual_valuation(
        client, headers, inr_account, amount="50000.50", currency="INR"
    )
    add_manual_valuation(
        client, headers, usd_account, amount="100.0000", currency="USD"
    )

    fx_only = client.post(
        "/api/v1/sync-runs",
        json={"provider_code": "fixture", "scope": "fx"},
        headers=headers,
    )
    assert fx_only.status_code == 201

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert body["total_is_partial"] is False
    positions = {p["account_label"]: p for p in body["positions"]}
    assert positions["Bank cash"]["value_inr"] == "50000.5000"
    assert positions["Bank cash"]["is_manual"] is True
    assert positions["Bank cash"]["is_stale"] is False
    assert positions["Bank cash"]["manual_valuation_date"] == "2026-12-29"
    assert positions["Bank cash"]["fx"] is None
    usd = positions["USD cash"]
    assert usd["native_value"] == "100.0000"
    assert usd["value_inr"] == "8825.0000"
    assert usd["currency"] == "USD"
    assert usd["fx"]["rate"] == "88.2500000000"
    assert usd["status"] == "priced"
    # 50,000.50 + 100.0000 * 88.25 = 58,825.50
    assert body["total_inr"] == "58825.5000"


def test_superseded_manual_valuation_is_not_used(authed):
    client, headers = authed["client"], authed["headers"]
    account_id = setup_manual_account(client, headers, label="Cash", currency="INR")
    original = add_manual_valuation(
        client, headers, account_id, amount="1000.00", currency="INR"
    )
    replaced = client.post(
        f"/api/v1/manual-valuations/{original['id']}/supersede",
        json={
            "valuation_date": "2026-12-29",
            "value_amount": "1250.25",
            "currency": "INR",
        },
        headers=headers,
    )
    assert replaced.status_code == 201
    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert body["total_inr"] == "1250.2500"
    assert len(body["positions"]) == 1
    assert body["positions"][0]["value_inr"] == "1250.2500"
    assert body["positions"][0]["manual_valuation_id"] == replaced.json()["id"]
    assert body["positions"][0]["is_manual"] is True

    # Before the valuation date there is no valuation for the account.
    before = client.get("/api/v1/valuation?valuation_date=2026-12-28").json()
    assert before["positions"] == []
    assert before["total_inr"] == "0.0000"


def test_missing_fx_yields_explicit_unconvertible_positions(authed):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    # Sync instruments, ledger, snapshots, prices and NAV but NOT FX.
    assert sync_all(client, headers, scope="transactions")["status"] == "succeeded"
    assert sync_all(client, headers, scope="holdings")["status"] == "succeeded"
    assert sync_all(client, headers, scope="prices")["status"] == "succeeded"
    assert sync_all(client, headers, scope="nav")["status"] == "succeeded"

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert body["total_is_partial"] is True
    assert body["unconvertible_count"] == 2
    assert body["unpriced_count"] == 0
    usd = [p for p in body["positions"] if p["currency"] == "USD"]
    assert len(usd) == 2
    for position in usd:
        assert position["status"] == "unconvertible"
        assert position["value_inr"] is None
        assert position["fx"] is None
        assert position["native_value"] is not None
        assert position["price"]["source"] == "fixture"
        assert "No USD/INR FX rate available" in position["warning"]
    # INR positions still contribute: 17,553 + 19,700 + 4,590.72945.
    assert body["total_inr"] == "41843.7295"


def test_missing_price_yields_explicit_unpriced_positions(authed):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    # Only ledger and FX, no prices/NAV.
    assert sync_all(client, headers, scope="transactions")["status"] == "succeeded"
    assert sync_all(client, headers, scope="fx")["status"] == "succeeded"

    body = client.get("/api/v1/valuation?valuation_date=2026-12-30").json()
    assert body["unpriced_count"] == 5
    assert body["unconvertible_count"] == 0
    assert body["total_inr"] == "0.0000"
    assert body["total_is_partial"] is True
    for position in body["positions"]:
        assert position["status"] == "unpriced"
        assert position["price"] is None
        assert position["value_inr"] is None
        assert position["native_value"] is None
        assert "No price available" in position["warning"]
        # Holdings are still visible with the derived quantity.
        assert position["quantity"] is not None
    assert any("No price available" in w for w in body["warnings"])


def test_stale_prices_are_flagged_not_relabelled_and_included(
    authed, settings, session_factory
):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    assert sync_all(client, headers)["status"] == "succeeded"

    # Fixture data is as of 2026-12-29; 11 days later exceeds the 7-day default.
    stale = client.get("/api/v1/valuation?valuation_date=2027-01-09").json()
    assert stale["stale_count"] == 6
    assert stale["total_is_partial"] is False
    # Value still included in total while the stale policy remains provisional.
    assert stale["total_inr"] == "230892.8795"
    for position in stale["positions"]:
        assert position["is_stale"] is True
        assert position["price"]["freshness"] == "eod"  # never relabelled live
        assert "stale" in position["warning"].lower()
    assert any("Price is stale" in w for w in stale["warnings"])
    usd = [p for p in stale["positions"] if p["currency"] == "USD"][0]
    assert "FX rate is stale" in usd["warning"]

    # Threshold is configurable; a 30-day window does not flag these as stale.
    db = session_factory()
    try:
        from app.models.identity import User

        user = db.scalar(select(User).where(User.email == "owner@example.com"))
        wide = compute_valuation(
            db,
            settings.model_copy(update={"stale_after_days": 30}),
            user,
            valuation_date=date(2027, 1, 9),
        )
        assert wide.stale_count == 0
        assert wide.total_inr == Decimal("230892.8795")
    finally:
        db.close()


def test_future_price_and_fx_not_used_for_earlier_valuation_date(authed):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    assert sync_all(client, headers)["status"] == "succeeded"
    # On 2026-12-28 fixture prices/rates (as of 12-29) must not be used.
    body = client.get("/api/v1/valuation?valuation_date=2026-12-28").json()
    # The snapshot (as_of 2026-12-29) is not yet effective on 2026-12-28, so
    # only the five ledger holdings are present, all without a price.
    assert body["unpriced_count"] == 5
    assert body["unconvertible_count"] == 0
    assert body["total_inr"] == "0.0000"
    assert body["total_is_partial"] is True
    assert len(body["positions"]) == 5
    for position in body["positions"]:
        assert position["price"] is None
        assert position["status"] == "unpriced"


def test_mixed_feed_account_is_flagged_and_excluded(authed, session_factory):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    accounts = setup_fixture_accounts(client, headers)
    assert sync_all(client, headers)["status"] == "succeeded"

    db = session_factory()
    try:
        account = db.get(Account, uuid.UUID(accounts["indian_broker"]))
        instrument = db.scalar(
            select(Instrument).where(Instrument.ticker == "FIXALPHA")
        )
        from app.models.ingestion import SyncRun

        run = SyncRun(
            user_id=authed["user"].id,
            provider_code="fixture",
            scope="holdings",
            trigger="manual",
            status="succeeded",
            stats={},
        )
        db.add(run)
        db.flush()
        db.add(
            PositionSnapshot(
                user_id=account.user_id,
                account_id=account.id,
                instrument_id=instrument.id,
                as_of=datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc),
                quantity=Decimal("1.00000000"),
                currency="INR",
                provider_code="fixture",
                sync_run_id=run.id,
                fetched_at=datetime(2026, 12, 30, 16, 0, tzinfo=timezone.utc),
            )
        )
        db.commit()
    finally:
        db.close()

    body = client.get("/api/v1/valuation?valuation_date=2026-12-30").json()
    assert body["total_is_partial"] is True
    labels = {p["account_label"] for p in body["positions"]}
    assert "Indian broker" not in labels
    assert any("mixed-feed" in w for w in body["warnings"])
    # 230,892.87945 - 17,553.00 = 213,339.87945 -> 213339.8795
    assert body["total_inr"] == "213339.8795"


def test_sum_then_round_once_across_positions(authed, session_factory):
    client, headers = authed["client"], authed["headers"]
    portfolio = client.post(
        "/api/v1/portfolios", json={"name": "Rounding"}, headers=headers
    ).json()
    account = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": portfolio["id"],
            "account_type": "other",
            "label": "Tiny ledger",
            "currency": "INR",
            "entry_mode": "automatic",
        },
        headers=headers,
    ).json()
    db = session_factory()
    try:
        for i in range(2):
            instrument = Instrument(
                asset_class="other",
                name=f"Tiny asset {i}",
                currency="INR",
                metadata_={"test": "true"},
            )
            db.add(instrument)
            db.flush()
            db.add(
                Price(
                    instrument_id=instrument.id,
                    price_kind="eod_close",
                    value=Decimal("5.000000"),
                    currency="INR",
                    as_of=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
                    fetched_at=datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc),
                    source="manual-test",
                    freshness="eod",
                )
            )
            db.add(
                Transaction(
                    user_id=authed["user"].id,
                    account_id=uuid.UUID(account["id"]),
                    instrument_id=instrument.id,
                    transaction_type="buy",
                    trade_date=date(2026, 12, 1),
                    quantity=Decimal("0.00001000"),
                    currency="INR",
                    status="posted",
                )
            )
        db.commit()
    finally:
        db.close()

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert len(body["positions"]) == 2
    # Each position is 0.00005 -> displayed at money scale as 0.0001 (half-up),
    # but the total sums full precision: 0.00010 -> 0.0001 (not 0.0002).
    assert [p["value_inr"] for p in body["positions"]] == ["0.0001", "0.0001"]
    assert body["total_inr"] == "0.0001"
    assert body["positions"][0]["native_value"] == "0.0001"


def test_valuation_portfolio_filter_and_ownership(
    authed, user_factory, session_factory
):
    client, headers = authed["client"], authed["headers"]
    p1 = client.post("/api/v1/portfolios", json={"name": "P1"}, headers=headers).json()
    p2 = client.post("/api/v1/portfolios", json={"name": "P2"}, headers=headers).json()
    for p in (p1, p2):
        account = client.post(
            "/api/v1/accounts",
            json={
                "portfolio_id": p["id"],
                "account_type": "cash",
                "label": f"Cash {p['name']}",
                "currency": "INR",
                "entry_mode": "manual",
            },
            headers=headers,
        ).json()
        add_manual_valuation(
            client,
            headers,
            account["id"],
            amount="100.0000" if p is p1 else "250.0000",
            currency="INR",
        )

    all_val = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert all_val["total_inr"] == "350.0000"
    p1_val = client.get(
        f"/api/v1/valuation?valuation_date=2026-12-29&portfolio_id={p1['id']}"
    ).json()
    assert p1_val["total_inr"] == "100.0000"
    assert len(p1_val["positions"]) == 1

    other = user_factory("other-valuation@example.com")
    assert other is not None
    assert (
        client.get(f"/api/v1/valuation?portfolio_id={uuid.uuid4()}").status_code == 404
    )
    assert client.get("/api/v1/valuation?valuation_date=not-a-date").status_code == 422


def test_inactive_accounts_are_excluded(authed):
    client, headers = authed["client"], authed["headers"]
    account_id = setup_manual_account(client, headers, label="Cash", currency="INR")
    add_manual_valuation(client, headers, account_id, amount="100.0000", currency="INR")
    assert (
        client.get("/api/v1/valuation?valuation_date=2026-12-29").json()["total_inr"]
        == "100.0000"
    )
    client.patch(
        f"/api/v1/accounts/{account_id}", json={"is_active": False}, headers=headers
    )
    after = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert after["positions"] == []
    assert after["total_inr"] == "0.0000"


def test_valuation_never_contains_float_json_numbers(authed):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    sync_all(client, headers)
    raw = client.get("/api/v1/valuation?valuation_date=2026-12-29").text
    # Numeric values are serialized as quoted strings; no unquoted decimals.
    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert isinstance(body["total_inr"], str)
    for position in body["positions"]:
        for field in ("quantity", "native_value", "value_inr"):
            if position[field] is not None:
                assert isinstance(position[field], str)
        if position["price"] is not None:
            assert isinstance(position["price"]["value"], str)
        if position["fx"] is not None:
            assert isinstance(position["fx"]["rate"], str)


def test_breakdowns_by_asset_class_and_account_preserve_precision(
    authed, session_factory
):
    from tests.test_ingestion import setup_fixture_accounts

    client, headers = authed["client"], authed["headers"]
    setup_fixture_accounts(client, headers)
    sync_all(client, headers)
    cash_account_id = setup_manual_account(
        client, headers, label="Emergency Cash", currency="INR"
    )
    add_manual_valuation(
        client, headers, cash_account_id, amount="10000.0000", currency="INR"
    )

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    by_asset = {row["asset_class"]: row for row in body["by_asset_class"]}
    by_account = {row["account_label"]: row for row in body["by_account"]}

    assert by_asset["indian_equity"]["total_inr"] == "16110.0000"
    assert by_asset["gold_etf"]["total_inr"] == "1443.0000"
    assert by_asset["indian_mutual_fund"]["total_inr"] == "4590.7295"
    assert by_asset["cash"]["total_inr"] == "10000.0000"
    assert by_asset["cash"]["manual_count"] == 1
    assert by_asset["cash"]["total_is_partial"] is False
    # US equity (8 * 162.40 * 88.25 = 114654.4000) + US ETF (4 * 210.75 * 88.25 = 74394.7500)
    assert by_asset["us_equity"]["total_inr"] == "114654.4000"
    assert by_asset["etf"]["total_inr"] == "74394.7500"
    assert by_asset["sgb"]["total_inr"] == "19700.0000"

    assert by_account["Indian broker"]["total_inr"] == "17553.0000"
    assert by_account["Indian broker"]["position_count"] == 2
    assert by_account["US broker"]["total_inr"] == "189049.1500"
    assert by_account["Emergency Cash"]["total_inr"] == "10000.0000"
    assert by_account["Emergency Cash"]["manual_count"] == 1
    assert isinstance(by_account["Emergency Cash"]["total_inr"], str)

    # Full-precision rounding check: two 0.00005 positions in same bucket sum to 0.0001 (not 0.0002).
    portfolio = client.post(
        "/api/v1/portfolios", json={"name": "Tiny"}, headers=headers
    ).json()
    tiny_acc = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": portfolio["id"],
            "account_type": "other",
            "label": "Tiny Bucket",
            "currency": "INR",
            "entry_mode": "automatic",
        },
        headers=headers,
    ).json()
    db = session_factory()
    try:
        for i in range(2):
            inst = Instrument(
                asset_class="other", name=f"Tiny B{i}", currency="INR", metadata_={}
            )
            db.add(inst)
            db.flush()
            db.add(
                Price(
                    instrument_id=inst.id,
                    price_kind="eod_close",
                    value=Decimal("5.000000"),
                    currency="INR",
                    as_of=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
                    fetched_at=datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc),
                    source="manual-test",
                    freshness="eod",
                )
            )
            db.add(
                Transaction(
                    user_id=authed["user"].id,
                    account_id=uuid.UUID(tiny_acc["id"]),
                    instrument_id=inst.id,
                    transaction_type="buy",
                    trade_date=date(2026, 12, 1),
                    quantity=Decimal("0.00001000"),
                    currency="INR",
                    status="posted",
                )
            )
        db.commit()
    finally:
        db.close()

    after = client.get(
        f"/api/v1/valuation?valuation_date=2026-12-29&portfolio_id={portfolio['id']}"
    ).json()
    assert after["by_asset_class"][0]["total_inr"] == "0.0001"
    assert after["by_account"][0]["total_inr"] == "0.0001"


# ---------------------------------------------------------------------------
# total_return_inr golden tests.
#
# Definition (financial-engineer, this task):
#   total_return_inr = ROUND_HALF_UP_money(
#       unrealized_pnl_full + realized_pnl_full + dividends_full )
# summed at full working precision and quantized exactly once (money class,
# D-017) at the presentation boundary. Manual-account values never contribute.
# No total_return_pct: percentage-return conventions are OPEN (O-17).
#
# Every expected value below is hand-derived (arithmetic shown in comments);
# nothing is computed via the production helpers.
# ---------------------------------------------------------------------------


def create_account(
    client,
    headers,
    portfolio_name,
    label,
    *,
    currency="INR",
    account_type="other",
    entry_mode="automatic",
):
    portfolios = client.get("/api/v1/portfolios").json()
    pid = next((p["id"] for p in portfolios if p["name"] == portfolio_name), None)
    if pid is None:
        pid = client.post(
            "/api/v1/portfolios", json={"name": portfolio_name}, headers=headers
        ).json()["id"]
    response = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": pid,
            "account_type": account_type,
            "label": label,
            "currency": currency,
            "entry_mode": entry_mode,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def insert_instrument(db, *, name, currency, asset_class="other"):
    instrument = Instrument(
        asset_class=asset_class, name=name, currency=currency, metadata_={}
    )
    db.add(instrument)
    db.flush()
    return instrument


def insert_price(db, instrument_id, value, currency, *, day=date(2026, 12, 29)):
    db.add(
        Price(
            instrument_id=instrument_id,
            price_kind="eod_close",
            value=Decimal(value),
            currency=currency,
            as_of=datetime.combine(day, time(10, 0), tzinfo=timezone.utc),
            fetched_at=datetime.combine(day, time(16, 0), tzinfo=timezone.utc),
            source="manual-test",
            freshness="eod",
        )
    )


def insert_fx(db, base, quote, rate, *, day=date(2026, 12, 29)):
    db.add(
        FxRate(
            base_currency=base,
            quote_currency=quote,
            rate=Decimal(rate),
            as_of=day,
            fetched_at=datetime.combine(day, time(16, 0), tzinfo=timezone.utc),
            source="manual-test",
            freshness="eod",
        )
    )


def insert_txn(
    db,
    user_id,
    account_id,
    instrument_id,
    *,
    txn_type,
    trade_date,
    currency="INR",
    quantity=None,
    unit_price=None,
    fees="0",
    taxes="0",
    gross=None,
):
    db.add(
        Transaction(
            user_id=user_id,
            account_id=account_id,
            instrument_id=instrument_id,
            transaction_type=txn_type,
            trade_date=trade_date,
            quantity=Decimal(quantity) if quantity is not None else None,
            unit_price=Decimal(unit_price) if unit_price is not None else None,
            gross_amount=Decimal(gross) if gross is not None else None,
            fees_amount=Decimal(fees),
            taxes_amount=Decimal(taxes),
            currency=currency,
            status="posted",
        )
    )


def test_total_return_golden_fifo_fees_dividend_fx(authed, session_factory):
    """Hand-derived end-to-end golden case: buys + fees + partial sell +
    dividend + price + FX, plus a manual cash account that must be ignored
    by every return component.

    Ledger (USD), FIFO per D-022:
      buy  2026-11-01: 10 @ 100 + 10 fees  -> lot cost 1010
      buy  2026-11-15: 10 @ 120 + 10 fees  -> lot cost 1210
      sell 2026-12-01: 12 @ 150, 15 fees, 5 taxes
        net proceeds = 12*150 - 15 - 5 = 1780
        consumed cost = 1010 + 2*121 = 1252   (lot 2 unit cost = 1210/10)
        realized = 1780 - 1252 = 528 USD
        remaining = 8 units, cost basis 968 USD, average 121 USD
      dividend 2026-12-10: gross 250 - 25 taxes = 225 USD
    Price 2026-12-29: 162.401235 USD; FX USD/INR 88.25 as of 2026-12-29.

    INR conversions (full precision, then one ROUND_HALF_UP at money scale):
      invested  = 968 * 88.25                          =  85,426.0000
      realized  = 528 * 88.25                          =  46,596.0000
      dividends = 225 * 88.25                          =  19,856.2500
      current   = 8 * 162.401235 * 88.25
                = 1,299.209880 * 88.25                 = 114,655.271910
      unrealized= 114,655.271910 - 85,426.0000         =  29,229.271910
      total_return = 29,229.271910 + 46,596.0000 + 19,856.2500
                   = 95,681.521910 -> quantized once   =  95,681.5219
      total_inr    = 114,655.271910 + 100,000 (manual) = 214,655.271910
    unrealized_pnl_pct = 29,229.271910 / 85,426 * 100 = 34.21589670...% -> 34.2159
    """
    client, headers = authed["client"], authed["headers"]
    usd_account = create_account(
        client,
        headers,
        "Golden",
        "Golden USD broker",
        currency="USD",
        account_type="us_broker",
    )
    cash_account = setup_manual_account(
        client, headers, label="Golden cash", currency="INR"
    )
    add_manual_valuation(
        client, headers, cash_account, amount="100000.0000", currency="INR"
    )

    db = session_factory()
    try:
        inst = insert_instrument(
            db, name="GoldenCo", currency="USD", asset_class="us_equity"
        )
        insert_fx(db, "USD", "INR", "88.2500000000")
        insert_price(db, inst.id, "162.401235", "USD")
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(usd_account),
            inst.id,
            txn_type="buy",
            trade_date=date(2026, 11, 1),
            currency="USD",
            quantity="10",
            unit_price="100",
            fees="10",
        )
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(usd_account),
            inst.id,
            txn_type="buy",
            trade_date=date(2026, 11, 15),
            currency="USD",
            quantity="10",
            unit_price="120",
            fees="10",
        )
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(usd_account),
            inst.id,
            txn_type="sell",
            trade_date=date(2026, 12, 1),
            currency="USD",
            quantity="12",
            unit_price="150",
            fees="15",
            taxes="5",
        )
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(usd_account),
            inst.id,
            txn_type="dividend",
            trade_date=date(2026, 12, 10),
            currency="USD",
            gross="250.0000",
            taxes="25.0000",
        )
        db.commit()
    finally:
        db.close()

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert body["total_is_partial"] is False
    assert body["stale_count"] == 0
    assert body["unpriced_count"] == 0
    assert body["warnings"] == []

    # Hand-derived aggregates (see docstring). Manual INR cash contributes to
    # total_inr only — every return component ignores it.
    assert body["invested_inr"] == "85426.0000"
    assert body["realized_pnl_inr"] == "46596.0000"
    assert body["dividends_inr"] == "19856.2500"
    assert body["unrealized_pnl_inr"] == "29229.2719"
    assert body["unrealized_pnl_pct"] == "34.2159"
    assert body["total_return_inr"] == "95681.5219"
    assert isinstance(body["total_return_inr"], str)
    assert body["total_inr"] == "214655.2719"

    golden = next(p for p in body["positions"] if p["instrument_name"] == "GoldenCo")
    assert golden["quantity"] == "8.00000000"
    # 1,299.209880 half-up at money scale
    assert golden["native_value"] == "1299.2099"
    assert golden["value_inr"] == "114655.2719"
    assert golden["cost_basis_inr"] == "85426.0000"
    assert golden["average_buy_price"] == "121.000000"
    assert golden["realized_pnl_inr"] == "46596.0000"
    assert golden["dividends_inr"] == "19856.2500"
    assert golden["unrealized_pnl_inr"] == "29229.2719"
    assert golden["is_user_entered"] is True
    assert golden["fx"]["rate"] == "88.2500000000"


def test_total_return_sums_full_precision_then_rounds_once(authed, session_factory):
    """Distinguishes sum-then-round-once from rounding each component first.

    Instrument RA: buy 1 @ 10.000000 (cost 10), price 10.000050
      unrealized_full = 10.000050 - 10.000000 = 0.000050
      position unrealized_pnl_inr = ROUND_HALF_UP(0.000050) = 0.0001
    Instrument RB: buy 1 @ 5.000000 (cost 5), price 5.000000
      unrealized_full = 0
      dividend qty 1 @ 0.000050 (gross = qty*price) -> dividends_full = 0.000050
      position dividends_inr = ROUND_HALF_UP(0.000050) = 0.0001

    Rounded components sum: 0.0001 + 0.0000 + 0.0001 = 0.0002   (WRONG method)
    Sum-then-round-once:   0.000050 + 0 + 0.000050 = 0.000100
      -> ROUND_HALF_UP(0.000100) = 0.0001                        (correct)
    """
    client, headers = authed["client"], authed["headers"]
    account = create_account(client, headers, "RoundOnce", "Round account")

    db = session_factory()
    try:
        ra = insert_instrument(db, name="RoundA", currency="INR")
        rb = insert_instrument(db, name="RoundB", currency="INR")
        insert_price(db, ra.id, "10.000050", "INR")
        insert_price(db, rb.id, "5.000000", "INR")
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(account),
            ra.id,
            txn_type="buy",
            trade_date=date(2026, 12, 1),
            quantity="1",
            unit_price="10.000000",
        )
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(account),
            rb.id,
            txn_type="buy",
            trade_date=date(2026, 12, 1),
            quantity="1",
            unit_price="5.000000",
        )
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(account),
            rb.id,
            txn_type="dividend",
            trade_date=date(2026, 12, 15),
            quantity="1",
            unit_price="0.000050",
        )
        db.commit()
    finally:
        db.close()

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    # Components are individually rounded half-up:
    assert body["unrealized_pnl_inr"] == "0.0001"
    assert body["realized_pnl_inr"] == "0.0000"
    assert body["dividends_inr"] == "0.0001"
    # The aggregate must NOT equal the sum of the rounded components (0.0002);
    # it sums full precision first and rounds once: 0.000100 -> 0.0001.
    rounded_component_sum = (
        Decimal(body["unrealized_pnl_inr"])
        + Decimal(body["realized_pnl_inr"])
        + Decimal(body["dividends_inr"])
    )
    assert rounded_component_sum == Decimal("0.0002")
    assert body["total_return_inr"] == "0.0001"
    assert Decimal(body["total_return_inr"]) != rounded_component_sum
    # invested = 10 + 5 = 15; total = 10.000050 + 5.000000 = 15.000050 -> 15.0001.
    assert body["invested_inr"] == "15.0000"
    assert body["total_inr"] == "15.0001"


def test_total_return_is_zero_for_manual_only_portfolio(authed):
    """Manual-account values never contribute to invested/P&L/return."""
    client, headers = authed["client"], authed["headers"]
    account = create_account(
        client,
        headers,
        "ManualOnly",
        "Manual cash",
        currency="INR",
        account_type="cash",
        entry_mode="manual",
    )
    add_manual_valuation(client, headers, account, amount="50000.0000", currency="INR")

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    assert body["total_inr"] == "50000.0000"
    assert body["invested_inr"] == "0.0000"
    assert body["unrealized_pnl_inr"] == "0.0000"
    assert body["realized_pnl_inr"] == "0.0000"
    assert body["dividends_inr"] == "0.0000"
    assert body["total_return_inr"] == "0.0000"


def test_total_return_bonus_units_carry_zero_cost(authed, session_factory):
    """Bonus shares add quantity without cost basis (FIFO semantics, D-022).

    buy 10 @ 100 -> lot cost 1000; bonus 5 -> lot cost 0.
    Price 120: current = 15 * 120 = 1800.
      invested   = 1000.0000
      unrealized = 1800 - 1000 = 800.0000
      total_return = 800.0000 (no realized, no dividends)
      average_buy_price = 1000/15 = 66.666666... -> 66.666667 (price scale 6)
    """
    client, headers = authed["client"], authed["headers"]
    account = create_account(client, headers, "BonusCase", "Bonus account")

    db = session_factory()
    try:
        inst = insert_instrument(db, name="BonusCo", currency="INR")
        insert_price(db, inst.id, "120.000000", "INR")
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(account),
            inst.id,
            txn_type="buy",
            trade_date=date(2026, 11, 1),
            quantity="10",
            unit_price="100",
        )
        insert_txn(
            db,
            authed["user"].id,
            uuid.UUID(account),
            inst.id,
            txn_type="bonus",
            trade_date=date(2026, 12, 1),
            quantity="5",
            unit_price="0",
        )
        db.commit()
    finally:
        db.close()

    body = client.get("/api/v1/valuation?valuation_date=2026-12-29").json()
    pos = body["positions"][0]
    assert pos["quantity"] == "15.00000000"
    assert pos["average_buy_price"] == "66.666667"
    assert body["invested_inr"] == "1000.0000"
    assert body["unrealized_pnl_inr"] == "800.0000"
    assert body["realized_pnl_inr"] == "0.0000"
    assert body["dividends_inr"] == "0.0000"
    assert body["total_return_inr"] == "800.0000"
    assert body["total_inr"] == "1800.0000"
