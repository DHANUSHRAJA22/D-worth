"""Comprehensive tests for multi-broker .csv / .xlsx portfolio imports."""

from __future__ import annotations

import io
from datetime import date

import openpyxl
from sqlalchemy import select

from app.models.market import MarketInstrument
from app.models.portfolio import Instrument, InstrumentProviderRef


def _make_xlsx(rows: list[list[object]], *, sheet_name: str = "Sheet1") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_file_import_requires_auth(client):
    raw_csv = b"symbol,quantity,unit_price\nONGC,5,245\n"
    assert (
        client.post(
            "/api/v1/imports/preview-file",
            files={"file": ("trades.csv", raw_csv, "text/csv")},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/imports/commit-file",
            files={"file": ("trades.csv", raw_csv, "text/csv")},
        ).status_code
        == 401
    )


def test_file_import_validates_types_and_passwords(authed):
    c, headers = authed["client"], authed["headers"]
    # PDF rejected cleanly.
    r_pdf = c.post(
        "/api/v1/imports/preview-file",
        files={"file": ("cas.pdf", b"%PDF-1.7 fake", "application/pdf")},
        headers=headers,
    )
    assert r_pdf.status_code == 422
    assert "PDF" in r_pdf.json()["error"]["message"]

    # Disguised binary as CSV rejected cleanly.
    r_bin = c.post(
        "/api/v1/imports/preview-file",
        files={"file": ("bad.csv", b"col1,col2\x00\x00binary", "text/csv")},
        headers=headers,
    )
    assert r_bin.status_code == 422

    # OLE2 header without password returns password_required.
    ole2_stub = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 128
    r_pw = c.post(
        "/api/v1/imports/preview-file",
        files={
            "file": (
                "groww.xlsx",
                ole2_stub,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=headers,
    )
    assert r_pw.status_code == 422
    assert r_pw.json()["error"]["code"] == "password_required"

    # Password supplied for malformed/wrong OLE2 never echoes password.
    secret_pw = "ABCDE1234F"
    r_bad_pw = c.post(
        "/api/v1/imports/preview-file",
        files={
            "file": (
                "groww.xlsx",
                ole2_stub,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"password": secret_pw},
        headers=headers,
    )
    assert r_bad_pw.status_code == 422
    assert secret_pw not in r_bad_pw.text


def test_groww_order_history_xlsx_with_preamble_filter_and_isin(authed, session_factory):
    c, headers = authed["client"], authed["headers"]
    db = session_factory()
    try:
        db.add(
            MarketInstrument(
                provider_code="tejhq",
                market="IN",
                exchange="NSE",
                symbol="ONGC",
                isin="INE213A01029",
                name="Oil and Natural Gas Corporation Limited",
                asset_class="indian_equity",
                currency="INR",
                as_of=date(2026, 12, 29),
            )
        )
        db.commit()
    finally:
        db.close()

    xlsx = _make_xlsx(
        [
            ["Groww Stocks Order History"],
            ["Client ID: GRW-123456"],
            [],
            [
                "Stock Name",
                "ISIN",
                "Exchange",
                "Type",
                "Quantity",
                "Price",
                "Execution Date and Time",
                "Order Status",
            ],
            [
                "Oil & Natural Gas Corp",
                "INE213A01029",
                "NSE",
                "BUY",
                10,
                245.5,
                "15-10-2026 10:15:22",
                "Executed",
            ],
            [
                "Cancelled Stock",
                "INE000A00001",
                "NSE",
                "BUY",
                5,
                100.0,
                "16-10-2026 11:00:00",
                "Cancelled",
            ],
        ],
        sheet_name="Order History",
    )

    prev = c.post(
        "/api/v1/imports/preview-file",
        files={
            "file": (
                "groww_orders.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=headers,
    )
    assert prev.status_code == 200, prev.text
    p = prev.json()
    assert p["detected_format"] == "groww"
    assert p["statement_kind"] == "tradebook"
    assert p["file_kind"] == "xlsx"
    assert p["sheet_name"] == "Order History"
    assert p["ready_count"] == 1
    assert p["skipped_count"] == 1
    assert p["error_count"] == 0
    ready_row = next(r for r in p["rows"] if r["status"] == "ready")
    assert ready_row["symbol"] == "ONGC"
    assert ready_row["resolution"] == "ISIN matched (tejhq:ONGC)"
    assert isinstance(ready_row["unit_price"], str)
    assert ready_row["unit_price"] == "245.5"

    commit = c.post(
        "/api/v1/imports/commit-file",
        files={
            "file": (
                "groww_orders.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=headers,
    )
    assert commit.status_code == 200, commit.text
    cm = commit.json()
    assert cm["imported_count"] == 1
    assert cm["provider_refs_attached"] == 1

    # Confirm InstrumentProviderRef was attached for refresh_market().
    db = session_factory()
    try:
        inst = db.scalar(select(Instrument).where(Instrument.ticker == "ONGC"))
        assert inst is not None
        ref = db.scalar(
            select(InstrumentProviderRef).where(
                InstrumentProviderRef.instrument_id == inst.id,
                InstrumentProviderRef.provider_code == "tejhq",
            )
        )
        assert ref is not None
        assert ref.external_symbol == "NSE:ONGC"
    finally:
        db.close()

    # Re-importing the exact same xlsx produces zero duplicates.
    rerun = c.post(
        "/api/v1/imports/commit-file",
        files={
            "file": (
                "groww_orders.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=headers,
    )
    assert rerun.status_code == 200, rerun.text
    assert rerun.json()["imported_count"] == 0
    assert rerun.json()["skipped_duplicates"] == 1


def test_groww_mf_holdings_and_zerodha_holdings_snapshots(authed, session_factory):
    c, headers = authed["client"], authed["headers"]
    db = session_factory()
    try:
        db.add(
            MarketInstrument(
                provider_code="amfi",
                market="MF",
                exchange="AMFI",
                symbol="120503",
                isin="INF846K01EW2",
                name="Axis Bluechip Fund - Direct Plan - Growth",
                asset_class="indian_mutual_fund",
                currency="INR",
                as_of=date(2026, 12, 29),
            )
        )
        db.commit()
    finally:
        db.close()

    mf_xlsx = _make_xlsx(
        [
            ["Mutual Fund Holdings Statement"],
            ["Scheme Name", "Folio Number", "ISIN", "Units", "Average NAV", "Current NAV"],
            ["Axis Bluechip Direct", "12345", "INF846K01EW2", 25.5, 58.25, 65.4],
            ["TOTAL", "", "", "", "", ""],
        ]
    )
    res = c.post(
        "/api/v1/imports/preview-file",
        files={"file": ("mf_holdings.xlsx", mf_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    p = res.json()
    assert p["detected_format"] == "groww"
    assert p["statement_kind"] == "holdings_snapshot"
    assert p["ready_count"] == 1
    assert any("double-counted" in w for w in p["warnings"])
    row = p["rows"][0]
    assert row["symbol"] == "120503"
    assert row["asset_class"] == "indian_mutual_fund"
    assert row["exchange"] == "AMFI"

    z_xlsx = _make_xlsx(
        [
            ["Zerodha Console Holdings"],
            ["Symbol", "ISIN", "Quantity Available", "Average Price", "Previous Closing Price"],
            ["INFY", "INE009A01021", 5, 1450.25, 1520.0],
        ]
    )
    zp = c.post(
        "/api/v1/imports/preview-file",
        files={"file": ("zerodha_holdings.xlsx", z_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    ).json()
    assert zp["detected_format"] == "zerodha"
    assert zp["statement_kind"] == "holdings_snapshot"
    assert zp["ready_count"] == 1


def test_indmoney_xlsx_and_binance_csv_fees(authed):
    c, headers = authed["client"], authed["headers"]

    im_xlsx = _make_xlsx(
        [
            ["Date", "Ticker", "Company Name", "Action", "Quantity", "Price", "Exchange Rate"],
            ["2026-10-05", "AAPL", "Apple Inc.", "Buy", 2.5, 225.75, 84.10],
        ]
    )
    im = c.post(
        "/api/v1/imports/preview-file",
        files={"file": ("indmoney_us.xlsx", im_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    ).json()
    assert im["detected_format"] == "indmoney"
    assert im["ready_count"] == 1
    assert im["rows"][0]["symbol"] == "AAPL"
    assert im["rows"][0]["currency"] == "USD"
    assert im["rows"][0]["asset_class"] == "us_equity"

    binance_csv = "\n".join(
        [
            "Date(UTC),Pair,Side,Price,Executed,Fee",
            "2026-10-10 12:00:00,BTCUSDT,BUY,85000.50,0.01BTC,0.0001BNB",
            "2026-10-12 08:30:00,TRXINR,BUY,28.50,100TRX,1.50INR",
        ]
    ).encode("utf-8")
    bp = c.post(
        "/api/v1/imports/preview-file",
        files={"file": ("binance_trades.csv", binance_csv, "text/csv")},
        headers=headers,
    ).json()
    assert bp["detected_format"] == "binance"
    assert bp["ready_count"] == 2
    # BNB fee is ignored (different currency from USDT quote); INR fee is kept.
    assert bp["rows"][0]["fees_amount"] == "0"
    assert bp["rows"][1]["fees_amount"] == "1.50"
    assert bp["rows"][1]["currency"] == "INR"
