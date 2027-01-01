"""Focused API tests for the D-023/D-024 market-data stack.

All provider interactions are mocked; no test performs live network I/O.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.core.errors import AppError
from app.core.security import SlidingWindowThrottle
from app.models.ledger import Transaction
from app.models.market import MarketInstrument
from app.models.portfolio import (
    Account,
    Instrument,
    InstrumentProviderRef,
    Portfolio,
)
from app.providers.amfi import AMFI_PROVIDER, AmfiNavAdapter, AmfiSchemeRow
from app.providers.base import ProviderError, PriceDTO
from app.providers.finnhub import FINNHUB_PROVIDER, FinnhubAdapter
from app.providers.frankfurter import FRANKFURTER_PROVIDER, FrankfurterFxAdapter
from app.providers.tejhq import (
    TEJHQ_PROVIDER,
    TejHQAdapter,
    TejHQOhlcvRow,
    TejHQStatus,
    TejHQSymbol,
    tejhq_eod_as_of,
)
from app.providers.twelvedata import (
    TWELVEDATA_PROVIDER,
    TwelveDataAdapter,
    TwelveDataDailyRow,
    TwelveDataSymbolHit,
)
from app.services import market as market_service
from tests.conftest import login_headers

TODAY = datetime.now(timezone.utc).date()
# Most recent Sunday <= today and the Friday before it.
_SUNDAY = TODAY - timedelta(days=(TODAY.weekday() + 1) % 7)
SUNDAY = _SUNDAY
FRIDAY = SUNDAY - timedelta(days=2)
THURSDAY = FRIDAY - timedelta(days=1)
MONDAY_AFTER = SUNDAY + timedelta(days=1)
TRADING_DATE = FRIDAY
MF_NAV_DATE = TODAY - timedelta(days=1)


class FakeProviders:
    """Mutable holder so each test can override individual provider calls."""

    def __init__(self, settings) -> None:
        self.settings = settings
        self.tejhq = TejHQAdapter(settings)
        self.amfi = AmfiNavAdapter()
        self.twelvedata = object.__new__(TwelveDataAdapter)
        self.finnhub = object.__new__(FinnhubAdapter)
        self.frankfurter = object.__new__(FrankfurterFxAdapter)

        self.tejhq.fetch_status = lambda: TejHQStatus(
            trading_date=TRADING_DATE,
            stage="closed",
            prices_published_at=datetime.combine(
                TRADING_DATE, datetime.min.time(), tzinfo=timezone.utc
            ),
            generated_at=datetime.now(timezone.utc),
        )
        snapshots = {
            "NSE": [
                TejHQSymbol(
                    symbol="RELIANCE",
                    series="EQ",
                    isin="INE002A01018",
                    name="Reliance Industries Limited",
                    close=Decimal("2500.50"),
                    prev_close=Decimal("2490.00"),
                ),
                TejHQSymbol(
                    symbol="SBIGOLD",
                    series="EQ",
                    isin="INF204KB17I5",
                    name="Nippon India ETF Gold BeES",
                    close=Decimal("62.30"),
                    prev_close=Decimal("61.90"),
                ),
            ],
            "BSE": [
                TejHQSymbol(
                    symbol="RELIANCE",
                    series="EQ",
                    isin="INE002A01018",
                    name="Reliance Industries Limited",
                    close=Decimal("2500.50"),
                    prev_close=Decimal("2490.00"),
                ),
                TejHQSymbol(
                    symbol="TCS",
                    series="EQ",
                    isin="INE467B01029",
                    name="Tata Consultancy Services Limited",
                    close=Decimal("3500.00"),
                    prev_close=Decimal("3490.00"),
                ),
            ],
        }
        self.tejhq.fetch_snapshot = lambda exchange, trading_date: snapshots.get(
            exchange, []
        )
        self.tejhq_rows: list[TejHQOhlcvRow] = [
            TejHQOhlcvRow(date=THURSDAY, close=Decimal("2480.00"), prev_close=None),
            TejHQOhlcvRow(date=FRIDAY, close=Decimal("2500.50"), prev_close=None),
            TejHQOhlcvRow(date=MONDAY_AFTER, close=Decimal("2600.00"), prev_close=None),
        ]
        self.tejhq_meta: dict[str, object] = {
            "symbol": "RELIANCE",
            "requested_symbol": "RELIANCE",
        }
        self.tejhq.fetch_ohlcv_with_meta = lambda exchange, symbol, from_date, to_date: (
            list(self.tejhq_rows),
            dict(self.tejhq_meta),
        )
        self.tejhq.fetch_ohlcv = lambda exchange, symbol, from_date, to_date: list(
            self.tejhq_rows
        )
        self.tejhq.fetch_last_close_on_or_before = (
            lambda exchange, symbol, as_of_date, window_days=14: max(
                (row for row in self.tejhq_rows if row.date <= as_of_date),
                key=lambda row: row.date,
                default=None,
            )
        )

        self.amfi_schemes = [
            AmfiSchemeRow(
                scheme_code="120503",
                isin_growth="INF846K01EW2",
                isin_reinvestment=None,
                name="Axis Bluechip Fund",
                plan="Direct Plan",
                option="Growth",
                nav=Decimal("65.4321"),
                nav_date=MF_NAV_DATE,
            ),
            AmfiSchemeRow(
                scheme_code="119551",
                isin_growth="INF209K01YM2",
                isin_reinvestment=None,
                name="Aditya Birla Sun Life Tax Relief 96",
                plan=None,
                option=None,
                nav=Decimal("42.1000"),
                nav_date=MF_NAV_DATE,
            ),
        ]
        self.amfi.fetch_scheme_rows = lambda: list(self.amfi_schemes)
        self.amfi.fetch_nav_history = lambda from_date, to_date: [
            row
            for row in self.amfi_schemes
            if row.scheme_code == "120503" and from_date <= row.nav_date <= to_date
        ]

        self.us_hits = [
            TwelveDataSymbolHit(
                symbol="AAPL",
                name="Apple Inc.",
                exchange="NASDAQ",
                instrument_type="Common Stock",
                country="United States",
                currency="USD",
            )
        ]
        self.twelvedata.search_symbols = lambda query, outputsize=30: list(self.us_hits)
        self.twelvedata.fetch_daily_history = lambda symbol, from_date, to_date: [
            TwelveDataDailyRow(date=FRIDAY, close=Decimal("210.25"))
        ]
        self.twelvedata.fetch_quote = lambda symbol, default_currency="USD": PriceDTO(
            provider_code=TWELVEDATA_PROVIDER,
            instrument_symbol=symbol.upper(),
            price_kind="eod_close",
            value=Decimal("210.25"),
            currency="USD",
            as_of=datetime.combine(
                FRIDAY, datetime.min.time(), tzinfo=timezone.utc
            ).replace(hour=21),
            fetched_at=datetime.now(timezone.utc),
            source=TWELVEDATA_PROVIDER,
            freshness="eod",
            provider_ref=f"{TWELVEDATA_PROVIDER}:{symbol.upper()}:{FRIDAY.isoformat()}",
        )
        self.finnhub.fetch_quote = lambda symbol: PriceDTO(
            provider_code=FINNHUB_PROVIDER,
            instrument_symbol=symbol.upper(),
            price_kind="eod_close",
            value=Decimal("210.25"),
            currency="USD",
            as_of=datetime.combine(
                FRIDAY, datetime.min.time(), tzinfo=timezone.utc
            ).replace(hour=21),
            fetched_at=datetime.now(timezone.utc),
            source=FINNHUB_PROVIDER,
            freshness="eod",
            provider_ref=f"{FINNHUB_PROVIDER}:{symbol.upper()}:{FRIDAY.isoformat()}",
        )
        self.frankfurter.fetch_rates = lambda: []
        self.frankfurter.fetch_rate_range = (
            lambda base_currency, quote_currency, from_date, to_date: []
        )

    def get(self, code: str, settings):
        return {
            TEJHQ_PROVIDER: self.tejhq,
            AMFI_PROVIDER: self.amfi,
            TWELVEDATA_PROVIDER: self.twelvedata,
            FINNHUB_PROVIDER: self.finnhub,
            FRANKFURTER_PROVIDER: self.frankfurter,
        }[code]


@pytest.fixture(autouse=True)
def _reset_market_caches():
    market_service.reset_market_caches()
    yield
    market_service.reset_market_caches()


@pytest.fixture
def fake_market(monkeypatch, settings):
    fake = FakeProviders(settings)
    monkeypatch.setattr(
        "app.providers.market_registry.get_market_provider",
        lambda code, settings_arg: fake.get(code, settings_arg),
    )
    return fake


def _submit_market_payload(path: str, payload: dict, authed) -> object:
    return authed["client"].post(path, json=payload, headers=authed["headers"])


def test_market_endpoints_require_authentication(client, fake_market):
    assert client.get("/api/v1/market/search?market=IN&q=REL").status_code == 401
    assert client.get("/api/v1/market/search?market=US&q=AAP").status_code == 401
    assert client.get("/api/v1/market/search?market=MF&q=Axis").status_code == 401
    assert client.get("/api/v1/market/status").status_code == 401
    assert (
        client.post(
            "/api/v1/market/price-preview",
            json={
                "provider_code": "tejhq",
                "exchange": "NSE",
                "symbol": "RELIANCE",
                "asset_class": "indian_equity",
                "currency": "INR",
                "purchase_date": FRIDAY.isoformat(),
            },
        ).status_code
        == 401
    )
    assert client.post("/api/v1/market/refresh").status_code == 401
    assert (
        client.post(
            "/api/v1/holdings/quick-add",
            json={
                "provider_code": "tejhq",
                "exchange": "NSE",
                "symbol": "RELIANCE",
                "asset_class": "indian_equity",
                "currency": "INR",
                "quantity": "1",
                "purchase_date": FRIDAY.isoformat(),
            },
        ).status_code
        == 401
    )


def test_market_post_requires_csrf(authed, fake_market):
    response = authed["client"].post(
        "/api/v1/market/price-preview",
        json={
            "provider_code": "tejhq",
            "exchange": "NSE",
            "symbol": "RELIANCE",
            "asset_class": "indian_equity",
            "currency": "INR",
            "purchase_date": FRIDAY.isoformat(),
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


def test_search_catalogs_in_us_mf(authed, fake_market, session_factory):
    client, headers = authed["client"], authed["headers"]

    in_resp = client.get("/api/v1/market/search?market=IN&q=REL", headers=headers)
    assert in_resp.status_code == 200, in_resp.text
    in_rows = in_resp.json()
    assert in_rows
    assert in_rows[0]["provider_code"] == TEJHQ_PROVIDER
    assert in_rows[0]["market"] == "IN"
    assert in_rows[0]["exchange"] == "NSE"
    assert in_rows[0]["symbol"] == "RELIANCE"
    assert in_rows[0]["isin"] == "INE002A01018"
    assert Decimal(in_rows[0]["latest_price"]) == Decimal("2500.50")
    assert in_rows[0]["latest_price_date"] == TRADING_DATE.isoformat()
    assert in_rows[0]["latest_price_source"] == TEJHQ_PROVIDER
    assert in_rows[0]["latest_price_freshness"] == "eod"

    gold_resp = client.get("/api/v1/market/search?market=IN&q=GOLD", headers=headers)
    assert gold_resp.status_code == 200, gold_resp.text
    gold_rows = gold_resp.json()
    assert [row["symbol"] for row in gold_rows] == ["SBIGOLD"]
    assert gold_rows[0]["asset_class"] == "gold_etf"

    mf_resp = client.get("/api/v1/market/search?market=MF&q=Axis", headers=headers)
    assert mf_resp.status_code == 200, mf_resp.text
    mf_rows = mf_resp.json()
    assert mf_rows
    assert mf_rows[0]["provider_code"] == AMFI_PROVIDER
    assert mf_rows[0]["market"] == "MF"
    assert mf_rows[0]["exchange"] == "AMFI"
    assert mf_rows[0]["symbol"] == "120503"
    assert mf_rows[0]["asset_class"] == "indian_mutual_fund"
    assert Decimal(mf_rows[0]["latest_price"]) == Decimal("65.4321")
    assert mf_rows[0]["latest_price_date"] == MF_NAV_DATE.isoformat()
    assert mf_rows[0]["latest_price_freshness"] == "eod"

    us_resp = client.get("/api/v1/market/search?market=US&q=AAPL", headers=headers)
    assert us_resp.status_code == 200, us_resp.text
    us_rows = us_resp.json()
    assert us_rows
    assert us_rows[0]["provider_code"] == TWELVEDATA_PROVIDER
    assert us_rows[0]["market"] == "US"
    assert us_rows[0]["symbol"] == "AAPL"
    assert us_rows[0]["exchange"] == "NASDAQ"
    assert us_rows[0]["asset_class"] == "us_equity"
    assert us_rows[0]["currency"] == "USD"

    # Catalog mirror is populated with the model's real column names.
    db = session_factory()
    try:
        mf_catalog = db.scalar(
            select(MarketInstrument).where(
                MarketInstrument.provider_code == AMFI_PROVIDER,
                MarketInstrument.symbol == "120503",
            )
        )
        assert mf_catalog is not None
        assert mf_catalog.market == "MF"
        assert mf_catalog.exchange == "AMFI"
        assert mf_catalog.asset_class == "indian_mutual_fund"
        assert mf_catalog.currency == "INR"
        assert mf_catalog.as_of == MF_NAV_DATE

        in_catalog = db.scalar(
            select(MarketInstrument).where(
                MarketInstrument.provider_code == TEJHQ_PROVIDER,
                MarketInstrument.exchange == "NSE",
                MarketInstrument.symbol == "SBIGOLD",
            )
        )
        assert in_catalog is not None
        assert in_catalog.asset_class == "gold_etf"
        assert in_catalog.as_of == TRADING_DATE
    finally:
        db.close()

    status_resp = client.get("/api/v1/market/status", headers=headers)
    assert status_resp.status_code == 200, status_resp.text
    catalog = status_resp.json()["catalog"]
    assert catalog["in_count"] >= 2
    assert catalog["mf_count"] >= 1


def test_price_preview_weekend_uses_last_eod_and_discloses_date(authed, fake_market):
    payload = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "asset_class": "indian_equity",
        "currency": "INR",
        "purchase_date": SUNDAY.isoformat(),
        "quantity": "3",
    }
    response = _submit_market_payload("/api/v1/market/price-preview", payload, authed)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["purchase_date"] == SUNDAY.isoformat()
    assert body["price_date"] == FRIDAY.isoformat()
    assert body["price_date"] <= body["purchase_date"]
    assert body["price_date"] != MONDAY_AFTER.isoformat()
    assert Decimal(body["unit_price"]) == Decimal("2500.50")
    assert Decimal(body["estimated_amount"]) == Decimal("7501.5000")
    assert body["price_kind"] == "eod_close"
    assert body["freshness"] == "eod"
    assert body["unit_price_source"] == "provider_eod"
    assert body["source"] == TEJHQ_PROVIDER
    assert body["is_auto"] is True
    assert "holiday/weekend" in body["note"]
    assert FRIDAY.isoformat() in body["note"]
    assert body["instrument"]["symbol"] == "RELIANCE"
    assert body["instrument"]["latest_price_freshness"] == "eod"

    # Future purchase dates are rejected before hitting providers.
    future_payload = {
        **payload,
        "purchase_date": (TODAY + timedelta(days=1)).isoformat(),
    }
    future_resp = _submit_market_payload(
        "/api/v1/market/price-preview", future_payload, authed
    )
    assert future_resp.status_code == 422
    assert future_resp.json()["error"]["code"] == "validation_error"

    # No row on/before the date is an explicit price_unavailable error.
    fake_market.tejhq.fetch_ohlcv_with_meta = (
        lambda exchange, symbol, from_date, to_date: (
            [
                TejHQOhlcvRow(
                    date=MONDAY_AFTER, close=Decimal("2600.00"), prev_close=None
                )
            ],
            {"symbol": "RELIANCE", "requested_symbol": "RELIANCE"},
        )
    )
    missing_resp = _submit_market_payload(
        "/api/v1/market/price-preview", payload, authed
    )
    assert missing_resp.status_code == 422
    assert missing_resp.json()["error"]["code"] == "price_unavailable"


def test_price_preview_rename_and_mf_nav(authed, fake_market):
    client, headers = authed["client"], authed["headers"]

    def renamed_ohlcv(exchange, symbol, from_date, to_date):
        if symbol == "SETFGOLD":
            return (
                [TejHQOhlcvRow(date=FRIDAY, close=Decimal("62.30"), prev_close=None)],
                {"symbol": "SBIGOLD", "requested_symbol": "SETFGOLD"},
            )
        return list(fake_market.tejhq_rows), dict(fake_market.tejhq_meta)

    fake_market.tejhq.fetch_ohlcv_with_meta = renamed_ohlcv
    rename_payload = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "SETFGOLD",
        "asset_class": "gold_etf",
        "currency": "INR",
        "purchase_date": FRIDAY.isoformat(),
    }
    rename_resp = _submit_market_payload(
        "/api/v1/market/price-preview", rename_payload, authed
    )
    assert rename_resp.status_code == 200, rename_resp.text
    rename_body = rename_resp.json()
    assert rename_body["instrument"]["symbol"] == "SBIGOLD"
    assert rename_body["instrument"]["former_symbol"] == "SETFGOLD"
    assert rename_body["instrument"]["isin"] == "INF204KB17I5"
    assert "renamed to SBIGOLD" in rename_body["note"]
    assert Decimal(rename_body["unit_price"]) == Decimal("62.30")

    mf_payload = {
        "provider_code": "amfi",
        "exchange": "AMFI",
        "symbol": "120503",
        "asset_class": "indian_mutual_fund",
        "currency": "INR",
        "purchase_date": TODAY.isoformat(),
        "quantity": "2",
    }
    mf_resp = _submit_market_payload("/api/v1/market/price-preview", mf_payload, authed)
    assert mf_resp.status_code == 200, mf_resp.text
    mf_body = mf_resp.json()
    assert mf_body["price_date"] == MF_NAV_DATE.isoformat()
    assert Decimal(mf_body["unit_price"]) == Decimal("65.4321")
    assert Decimal(mf_body["estimated_amount"]) == Decimal("130.8642")
    assert mf_body["price_kind"] == "nav"
    assert mf_body["freshness"] == "eod"
    assert mf_body["unit_price_source"] == "provider_eod"
    assert mf_body["instrument"]["symbol"] == "120503"
    assert mf_body["instrument"]["name"] == "Axis Bluechip Fund - Direct Plan - Growth"
    assert "No NAV published" in mf_body["note"]

    # The UI never sends future dates; backend rejects them as well.
    too_future = client.post(
        "/api/v1/market/price-preview",
        json={**mf_payload, "purchase_date": (TODAY + timedelta(days=2)).isoformat()},
        headers=headers,
    )
    assert too_future.status_code == 422


def test_quick_add_auto_price_creates_entities_and_provenance(
    authed, fake_market, session_factory
):
    fake_market.tejhq.fetch_ohlcv = lambda exchange, symbol, from_date, to_date: [
        TejHQOhlcvRow(date=THURSDAY, close=Decimal("2480.00"), prev_close=None),
        TejHQOhlcvRow(date=FRIDAY, close=Decimal("2500.50"), prev_close=None),
    ]
    payload = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "asset_class": "indian_equity",
        "currency": "INR",
        "quantity": "2",
        "purchase_date": FRIDAY.isoformat(),
        "fees_amount": "10.00",
        "taxes_amount": "0.00",
    }
    response = _submit_market_payload("/api/v1/holdings/quick-add", payload, authed)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["auto_priced"] is True
    assert body["price_note"] is None
    assert body["market_data_warnings"] == []

    txn = body["transaction"]
    assert txn["transaction_type"] == "buy"
    assert txn["unit_price_source"] == "provider_eod"
    assert txn["unit_price_as_of"] == FRIDAY.isoformat()
    assert Decimal(txn["unit_price"]) == Decimal("2500.50")
    assert Decimal(txn["quantity"]) == Decimal("2")
    assert Decimal(txn["gross_amount"]) == Decimal("5001.0000")
    assert Decimal(txn["net_amount"]) == Decimal("-5011.0000")
    assert txn["currency"] == "INR"
    assert txn["is_user_entered"] is True

    assert body["account"]["account_type"] == "indian_broker"
    assert body["account"]["currency"] == "INR"
    assert body["account"]["entry_mode"] == "automatic"
    assert body["instrument"]["ticker"] == "RELIANCE"
    assert body["instrument"]["exchange"] == "NSE"
    assert body["instrument"]["isin"] == "INE002A01018"
    assert body["portfolio"]["id"]

    db = session_factory()
    try:
        stored_txn = db.get(Transaction, __import__("uuid").UUID(txn["id"]))
        assert stored_txn is not None
        assert stored_txn.unit_price_source == "provider_eod"
        assert stored_txn.unit_price_as_of == FRIDAY
        account = db.get(Account, __import__("uuid").UUID(body["account"]["id"]))
        portfolio = db.get(Portfolio, __import__("uuid").UUID(body["portfolio"]["id"]))
        instrument = db.get(
            Instrument, __import__("uuid").UUID(body["instrument"]["id"])
        )
        assert account is not None and account.account_type == "indian_broker"
        assert portfolio is not None and portfolio.user_id == authed["user"].id
        assert instrument is not None and instrument.ticker == "RELIANCE"
        ref = db.scalar(
            select(InstrumentProviderRef).where(
                InstrumentProviderRef.instrument_id == instrument.id,
                InstrumentProviderRef.provider_code == TEJHQ_PROVIDER,
            )
        )
        assert ref is not None
        assert ref.external_symbol == "NSE:RELIANCE"

        from app.models.market import Price

        prices = db.scalars(
            select(Price).where(Price.instrument_id == instrument.id)
        ).all()
        assert len(prices) == 2
        assert {p.source for p in prices} == {TEJHQ_PROVIDER}
        assert {p.freshness for p in prices} == {"eod"}
        assert {p.as_of for p in prices} == {
            tejhq_eod_as_of(THURSDAY),
            tejhq_eod_as_of(FRIDAY),
        }
    finally:
        db.close()


def test_quick_add_manual_override_and_manual_transaction_provenance(
    authed, fake_market, session_factory
):
    fake_market.tejhq.fetch_ohlcv = lambda exchange, symbol, from_date, to_date: []
    payload = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "asset_class": "indian_equity",
        "currency": "INR",
        "quantity": "1",
        "purchase_date": FRIDAY.isoformat(),
        "unit_price": "2400.00",
    }
    response = _submit_market_payload("/api/v1/holdings/quick-add", payload, authed)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["auto_priced"] is False
    assert body["price_note"] == "User-entered unit price."
    txn = body["transaction"]
    assert txn["unit_price_source"] == "user"
    assert txn["unit_price_as_of"] is None
    assert Decimal(txn["unit_price"]) == Decimal("2400.00")

    db = session_factory()
    try:
        stored = db.get(Transaction, __import__("uuid").UUID(txn["id"]))
        assert stored is not None
        assert stored.unit_price_source == "user"
        assert stored.unit_price_as_of is None
    finally:
        db.close()

    # Manual transaction endpoint: user provenance only when a price is supplied.
    account_id = body["account"]["id"]
    manual = authed["client"].post(
        "/api/v1/transactions/manual",
        json={
            "account_id": account_id,
            "symbol": "TCS",
            "instrument_name": "Tata Consultancy Services Limited",
            "asset_class": "indian_equity",
            "exchange": "NSE",
            "transaction_type": "buy",
            "trade_date": FRIDAY.isoformat(),
            "quantity": "3",
            "unit_price": "3500.00",
            "currency": "INR",
        },
        headers=authed["headers"],
    )
    assert manual.status_code == 201, manual.text
    manual_body = manual.json()
    assert manual_body["unit_price_source"] == "user"
    assert manual_body["unit_price_as_of"] is None
    assert manual_body["is_user_entered"] is True

    dividend = authed["client"].post(
        "/api/v1/transactions/manual",
        json={
            "account_id": account_id,
            "symbol": "TCS",
            "asset_class": "indian_equity",
            "exchange": "NSE",
            "transaction_type": "dividend",
            "trade_date": FRIDAY.isoformat(),
            "gross_amount": "100.00",
            "currency": "INR",
        },
        headers=authed["headers"],
    )
    assert dividend.status_code == 201, dividend.text
    dividend_body = dividend.json()
    assert dividend_body["unit_price"] is None
    assert dividend_body["unit_price_source"] is None
    assert dividend_body["unit_price_as_of"] is None


def test_quick_add_backfill_failure_returns_warnings_without_rollback(
    authed, fake_market, session_factory
):
    def fail_backfill(exchange, symbol, from_date, to_date):
        raise RuntimeError("simulated backfill failure")

    fake_market.tejhq.fetch_ohlcv = fail_backfill
    payload = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "asset_class": "indian_equity",
        "currency": "INR",
        "quantity": "1",
        "purchase_date": FRIDAY.isoformat(),
    }
    response = _submit_market_payload("/api/v1/holdings/quick-add", payload, authed)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["transaction"]["unit_price_source"] == "provider_eod"
    assert body["market_data_warnings"]
    assert any("backfill incomplete" in w for w in body["market_data_warnings"])
    assert body["account"]["id"]
    assert body["instrument"]["id"]

    db = session_factory()
    try:
        stored = db.get(Transaction, __import__("uuid").UUID(body["transaction"]["id"]))
        assert stored is not None
        assert stored.status == "posted"
        assert stored.unit_price_source == "provider_eod"
    finally:
        db.close()


def test_market_refresh_is_idempotent_and_user_scoped(
    authed, fake_market, user_factory, session_factory
):
    client, headers = authed["client"], authed["headers"]
    portfolio = client.post(
        "/api/v1/portfolios", json={"name": "Refresh"}, headers=headers
    )
    assert portfolio.status_code == 201, portfolio.text
    portfolio_id = portfolio.json()["id"]
    account = client.post(
        "/api/v1/accounts",
        json={
            "portfolio_id": portfolio_id,
            "account_type": "indian_broker",
            "label": "Broker",
            "currency": "INR",
            "entry_mode": "automatic",
        },
        headers=headers,
    )
    assert account.status_code == 201, account.text
    account_id = account.json()["id"]
    buy = client.post(
        "/api/v1/transactions/manual",
        json={
            "account_id": account_id,
            "symbol": "RELIANCE",
            "instrument_name": "Reliance Industries Limited",
            "asset_class": "indian_equity",
            "exchange": "NSE",
            "transaction_type": "buy",
            "trade_date": THURSDAY.isoformat(),
            "quantity": "1",
            "unit_price": "2480.00",
            "currency": "INR",
        },
        headers=headers,
    )
    assert buy.status_code == 201, buy.text
    instrument_id = buy.json()["instrument_id"]

    fake_market.tejhq_rows = [
        TejHQOhlcvRow(date=FRIDAY, close=Decimal("2510.00"), prev_close=None)
    ]

    first = client.post("/api/v1/market/refresh", headers=headers)
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["status"] == "succeeded", first_body
    assert first_body["prices_created"] == 1
    assert first_body["prices_skipped"] == 0
    assert first_body["prices_failed"] == 0

    second = client.post("/api/v1/market/refresh", headers=headers)
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["prices_created"] == 0
    assert second_body["prices_skipped"] == 1
    assert second_body["prices_failed"] == 0

    db = session_factory()
    try:
        from app.models.market import Price

        prices = db.scalars(
            select(Price).where(
                Price.instrument_id == __import__("uuid").UUID(instrument_id)
            )
        ).all()
        assert len(prices) == 1
        assert prices[0].source == TEJHQ_PROVIDER
        assert prices[0].freshness == "eod"
        assert prices[0].price_kind == "eod_close"
        assert prices[0].as_of == tejhq_eod_as_of(FRIDAY)
        assert Decimal(prices[0].value) == Decimal("2510.00")
    finally:
        db.close()

    # Another user's refresh must not touch this user's holdings/prices.
    user_factory("market-other@example.com")
    other_headers = login_headers(client, "market-other@example.com")
    other_refresh = client.post("/api/v1/market/refresh", headers=other_headers)
    assert other_refresh.status_code == 200, other_refresh.text
    other_body = other_refresh.json()
    assert other_body["prices_created"] == 0
    assert other_body["prices_skipped"] == 0


def test_market_status_never_exposes_keys_and_reports_markets(
    authed, fake_market, settings, monkeypatch
):
    client, headers = authed["client"], authed["headers"]
    monkeypatch.setattr(settings, "tejhq_api_key", SecretStr("tejhq-secret-value-123"))
    monkeypatch.setattr(
        settings, "twelvedata_api_key", SecretStr("twelvedata-secret-value-456")
    )
    monkeypatch.setattr(
        settings, "finnhub_api_key", SecretStr("finnhub-secret-value-789")
    )

    response = client.get("/api/v1/market/status", headers=headers)
    assert response.status_code == 200, response.text
    raw = response.text
    for secret in (
        "tejhq-secret-value-123",
        "twelvedata-secret-value-456",
        "finnhub-secret-value-789",
    ):
        assert secret not in raw
    assert "api_key" not in raw.lower()

    body = response.json()
    providers = {provider["code"]: provider for provider in body["providers"]}
    assert providers[TEJHQ_PROVIDER]["configured"] is True
    assert providers[TEJHQ_PROVIDER]["freshness"] == "eod"
    assert providers[TEJHQ_PROVIDER]["markets"] == ["IN"]
    assert providers[AMFI_PROVIDER]["freshness"] == "eod"
    assert providers[AMFI_PROVIDER]["markets"] == ["MF"]
    assert providers[TWELVEDATA_PROVIDER]["markets"] == ["US"]
    assert providers[FINNHUB_PROVIDER]["markets"] == ["US"]
    assert providers[FRANKFURTER_PROVIDER]["markets"] == ["FX"]
    assert providers[TWELVEDATA_PROVIDER]["configured"] is True
    assert providers[FINNHUB_PROVIDER]["configured"] is True
    assert body["warnings"] == []

    monkeypatch.setattr(settings, "tejhq_api_key", None)
    monkeypatch.setattr(settings, "twelvedata_api_key", None)
    monkeypatch.setattr(settings, "finnhub_api_key", None)
    status_unconfigured = client.get("/api/v1/market/status", headers=headers)
    assert status_unconfigured.status_code == 200, status_unconfigured.text
    body2 = status_unconfigured.json()
    providers2 = {provider["code"]: provider for provider in body2["providers"]}
    assert providers2[TEJHQ_PROVIDER]["status"] == "keyless"
    assert providers2[TEJHQ_PROVIDER]["configured"] is False
    assert providers2[TWELVEDATA_PROVIDER]["status"] == "unconfigured"
    assert providers2[FINNHUB_PROVIDER]["status"] == "unconfigured"
    assert any("Twelve Data is not configured" in w for w in body2["warnings"])
    assert any("Finnhub is not configured" in w for w in body2["warnings"])
    assert any("TejHQ runs keyless" in w for w in body2["warnings"])


def test_provider_error_messages_are_sanitized(authed, fake_market):
    def fail_ohlcv(exchange, symbol, from_date, to_date):
        raise ProviderError("upstream failure")

    fake_market.tejhq.fetch_ohlcv_with_meta = fail_ohlcv
    response = _submit_market_payload(
        "/api/v1/market/price-preview",
        {
            "provider_code": "tejhq",
            "exchange": "NSE",
            "symbol": "RELIANCE",
            "asset_class": "indian_equity",
            "currency": "INR",
            "purchase_date": FRIDAY.isoformat(),
        },
        authed,
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_unavailable"
    text = response.text
    assert "api_key" not in text.lower()
    assert "Traceback" not in text


def test_market_hostile_tejhq_identity_is_rejected_before_provider_io(
    authed, fake_market, settings, session_factory
):
    client, headers = authed["client"], authed["headers"]
    calls: list[tuple[str, tuple]] = []
    fake_market.tejhq.fetch_status = lambda: calls.append(("status", ()))
    fake_market.tejhq.fetch_snapshot = lambda exchange, trading_date: (
        calls.append(("snapshot", (exchange,))) or []
    )
    fake_market.tejhq.fetch_ohlcv_with_meta = (
        lambda exchange, symbol, from_date, to_date: (
            calls.append(("ohlcv", (exchange, symbol))) or ([], {})
        )
    )

    base = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "asset_class": "indian_equity",
        "currency": "INR",
        "purchase_date": FRIDAY.isoformat(),
    }
    hostile_payloads = [
        {**base, "exchange": "../NSE"},
        {**base, "exchange": "NSE?x=1"},
        {**base, "symbol": "../RELIANCE"},
        {**base, "symbol": "RELIANCE/../../etc"},
        {**base, "symbol": "RELIANCE?x=1"},
        {**base, "symbol": "RELIANCE#frag"},
        {**base, "symbol": "REL%2fIANCE"},
        {**base, "symbol": "RE LIANCE"},
    ]
    for payload in hostile_payloads:
        response = _submit_market_payload(
            "/api/v1/market/price-preview", payload, authed
        )
        assert response.status_code == 422, (payload, response.text)
        assert response.json()["error"]["code"] == "validation_error"

        quick_payload = {
            **payload,
            "quantity": "1",
            "unit_price": "2400.00",
        }
        quick = _submit_market_payload(
            "/api/v1/holdings/quick-add", quick_payload, authed
        )
        assert quick.status_code == 422, (quick_payload, quick.text)
        assert quick.json()["error"]["code"] == "validation_error"

    # Defense in depth: the service validates even when a caller bypasses the
    # request schema (e.g. internal callers).
    db = session_factory()
    try:
        with pytest.raises(AppError) as exc_info:
            market_service.resolve_unit_price(
                db,
                settings,
                provider_code=TEJHQ_PROVIDER,
                exchange="../NSE",
                symbol="RELIANCE",
                asset_class="indian_equity",
                currency="INR",
                purchase_date=FRIDAY,
            )
        assert exc_info.value.status_code == 422
        assert exc_info.value.code == "validation_error"
    finally:
        db.close()
    assert calls == []


def test_market_refresh_skips_hostile_stored_provider_ref_without_provider_io(
    authed, fake_market, session_factory
):
    client, headers = authed["client"], authed["headers"]
    payload = {
        "provider_code": "tejhq",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "asset_class": "indian_equity",
        "currency": "INR",
        "quantity": "1",
        "purchase_date": FRIDAY.isoformat(),
        "unit_price": "2400.00",
    }
    added = _submit_market_payload("/api/v1/holdings/quick-add", payload, authed)
    assert added.status_code == 201, added.text

    db = session_factory()
    try:
        ref = db.scalar(
            select(InstrumentProviderRef).where(
                InstrumentProviderRef.provider_code == TEJHQ_PROVIDER
            )
        )
        assert ref is not None
        ref.external_symbol = "NSE:../RELIANCE"
        db.commit()
    finally:
        db.close()

    calls: list[str] = []
    fake_market.tejhq.fetch_status = lambda: calls.append("status")
    fake_market.tejhq.fetch_ohlcv = lambda exchange, symbol, from_date, to_date: (
        calls.append(f"{exchange}:{symbol}") or []
    )
    fake_market.tejhq.fetch_last_close_on_or_before = (
        lambda exchange, symbol, as_of_date, window_days=14: (
            calls.append(f"last:{exchange}:{symbol}") or None
        )
    )

    response = client.post("/api/v1/market/refresh", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["prices_failed"] == 1
    assert any("Invalid NSE/BSE symbol" in warning for warning in body["warnings"])
    assert calls == []


def test_us_search_cache_is_bounded_and_evicts_least_recently_used(
    monkeypatch, settings, fake_market
):
    monkeypatch.setattr(market_service, "_US_SEARCH_CACHE_MAX_ENTRIES", 4)
    for key in ("A", "B", "C", "D"):
        market_service._search_us(settings, key, limit=5)
    assert len(market_service._us_search_cache) == 4

    # Touch A so B becomes the least-recently-used entry.
    market_service._search_us(settings, "A", limit=5)
    market_service._search_us(settings, "E", limit=5)

    cache = market_service._us_search_cache
    assert len(cache) == 4
    assert "B" not in cache
    assert "A" in cache
    assert list(cache.keys()) == ["C", "D", "A", "E"]


def test_market_routes_are_rate_limited_per_user(authed, fake_market):
    client = authed["client"]
    client.app.state.market_throttle = SlidingWindowThrottle(
        max_requests=1, window_seconds=60
    )
    first = client.get("/api/v1/market/status", headers=authed["headers"])
    assert first.status_code == 200, first.text

    second = client.get("/api/v1/market/status", headers=authed["headers"])
    assert second.status_code == 429
    body = second.json()
    assert body["error"]["code"] == "rate_limited"
    assert second.headers.get("retry-after") is not None
