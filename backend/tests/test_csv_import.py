"""Tests for CSV portfolio imports (Zerodha, Groww, INDmoney, Binance, Generic)."""

from __future__ import annotations


def test_csv_import_requires_auth(client):
    assert client.post("/api/v1/imports/preview", json={"csv_text": "symbol,qty,price"}).status_code == 401
    assert client.post("/api/v1/imports/commit", json={"csv_text": "symbol,qty,price"}).status_code == 401


def test_csv_import_zerodha_preview_commit_and_idempotency(authed):
    client, headers = authed["client"], authed["headers"]
    csv_text = "\n".join(
        [
            "tradingsymbol,exchange,trade_type,trade_date,quantity,price,fees",
            "ONGC,NSE,buy,2026-10-05,10,245.50,12.25",
            "INFY,NSE,buy,2026-11-01,5,1520.00,15.00",
        ]
    )
    prev = client.post(
        "/api/v1/imports/preview",
        json={"csv_text": csv_text, "source_format": "auto"},
        headers=headers,
    )
    assert prev.status_code == 200, prev.text
    p = prev.json()
    assert p["detected_format"] == "zerodha"
    assert p["ready_count"] == 2
    assert p["duplicate_count"] == 0
    assert p["error_count"] == 0
    assert p["rows"][0]["unit_price"] == "245.50"

    commit = client.post(
        "/api/v1/imports/commit",
        json={"csv_text": csv_text, "source_format": "auto"},
        headers=headers,
    )
    assert commit.status_code == 200, commit.text
    c = commit.json()
    assert c["imported_count"] == 2
    assert c["skipped_duplicates"] == 0

    # Re-importing the exact same file skips both rows as duplicates.
    rerun = client.post(
        "/api/v1/imports/commit",
        json={"csv_text": csv_text, "source_format": "auto"},
        headers=headers,
    )
    assert rerun.status_code == 200, rerun.text
    assert rerun.json()["imported_count"] == 0
    assert rerun.json()["skipped_duplicates"] == 2


def test_csv_import_binance_and_indmoney_and_groww_and_bad_rows(authed):
    client, headers = authed["client"], authed["headers"]

    binance_csv = "\n".join(
        [
            "Date(UTC),Pair,Side,Price,Executed,Fee",
            "2026-10-10 12:00:00,BTCUSDT,BUY,85000.50,0.01BTC,0.5",
            "2026-10-12 08:30:00,TRXINR,BUY,28.50,100TRX,0",
        ]
    )
    b = client.post(
        "/api/v1/imports/preview",
        json={"csv_text": binance_csv, "source_format": "auto"},
        headers=headers,
    ).json()
    assert b["detected_format"] == "binance"
    assert b["ready_count"] == 2
    assert b["rows"][0]["symbol"] == "BTC"
    assert b["rows"][0]["asset_class"] == "cryptocurrency"
    assert b["rows"][1]["currency"] == "INR"

    indmoney_csv = "\n".join(
        [
            "ticker,name,trade_date,quantity,avg_cost_usd",
            "AAPL,Apple Inc.,2026-09-15,2,230.25",
            ",Broken Row,2026-09-15,1,10.00",
        ]
    )
    im = client.post(
        "/api/v1/imports/preview",
        json={"csv_text": indmoney_csv, "source_format": "auto"},
        headers=headers,
    ).json()
    assert im["detected_format"] == "indmoney"
    assert im["ready_count"] == 1
    assert im["error_count"] == 1
    assert im["rows"][0]["currency"] == "USD"
    assert im["rows"][0]["asset_class"] == "us_equity"

    groww_csv = "\n".join(
        [
            "Stock Name,Symbol,Execution Date and Time,Type,Quantity,Price",
            "Reliance Industries,RELIANCE,15-10-2026,Buy,3,1280.00",
        ]
    )
    g = client.post(
        "/api/v1/imports/preview",
        json={"csv_text": groww_csv, "source_format": "auto"},
        headers=headers,
    ).json()
    assert g["detected_format"] == "groww"
    assert g["ready_count"] == 1
    assert g["rows"][0]["symbol"] == "RELIANCE"
    assert g["rows"][0]["trade_date"] == "2026-10-15"
