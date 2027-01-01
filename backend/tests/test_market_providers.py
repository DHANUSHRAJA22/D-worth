"""Offline contract tests for the D-024 free market-data provider adapters."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.providers import base as provider_base
from app.providers.amfi import AmfiNavAdapter, parse_amfi_scheme_rows
from app.providers.base import (
    MAX_PROVIDER_RESPONSE_BYTES,
    ProviderCredentialsError,
    ProviderInputError,
    ProviderPayloadError,
    ProviderPlanError,
    ProviderRateLimitError,
    ProviderUnavailableError,
    RejectRedirectsHandler,
    read_bounded_response,
)
from app.providers.tejhq import (
    TejHQAdapter,
    TejHQOhlcvRow,
    parse_tejhq_ohlcv,
    parse_tejhq_snapshot,
    parse_tejhq_status,
    tejhq_eod_as_of,
)
from app.providers.twelvedata import (
    TWELVEDATA_CAPABILITIES,
    parse_twelvedata_symbol_search,
    parse_twelvedata_time_series,
)


def _settings(*, tejhq_key: str | None = None) -> Settings:
    return Settings(
        app_env="test",
        cookie_secure=False,
        fixture_mode=True,
        scheduler_enabled=False,
        DWORTH_DATABASE_URL="postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
        tejhq_api_key=SecretStr(tejhq_key) if tejhq_key else None,
    )


class _FakeResponse:
    def __init__(self, payload: object) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args) -> None:
        return None


def test_tejhq_only_calls_free_endpoints_and_sends_key_in_header(monkeypatch):
    captured: list[tuple[str, str | None]] = []

    def fake_urlopen(req, timeout=15):
        captured.append((req.full_url, req.get_header("Authorization")))
        path = urlparse(req.full_url).path
        if path == "/v1/status":
            return _FakeResponse({"trading_date": "2026-12-29", "stage": "closed"})
        if path.startswith("/v1/snapshot/"):
            return _FakeResponse(
                {
                    "data": [
                        {
                            "symbol": "RELIANCE",
                            "series": "EQ",
                            "isin": "INE002A01018",
                            "name": "Reliance Industries Limited",
                            "close": "2500.50",
                            "prev_close": "2490.00",
                        }
                    ]
                }
            )
        if path.startswith("/v1/ohlcv/"):
            return _FakeResponse(
                {
                    "data": [{"date": "2026-12-29", "close": "2500.50"}],
                    "meta": {
                        "symbol": "SBIGOLD",
                        "requested_symbol": "SETFGOLD",
                    },
                }
            )
        raise AssertionError(f"Unexpected endpoint called: {req.full_url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = TejHQAdapter(_settings(tejhq_key="tejhq-secret-header-key"))
    assert adapter.has_key is True

    status = adapter.fetch_status()
    assert status.trading_date == date(2026, 12, 29)
    snapshot = adapter.fetch_snapshot("NSE", date(2026, 12, 29))
    assert snapshot[0].symbol == "RELIANCE"
    assert snapshot[0].close == Decimal("2500.50")
    rows, meta = adapter.fetch_ohlcv_with_meta(
        "NSE", "SETFGOLD", date(2026, 12, 22), date(2026, 12, 29)
    )
    assert rows[0].close == Decimal("2500.50")
    assert meta["symbol"] == "SBIGOLD"

    paths = [urlparse(url).path for url, _ in captured]
    assert paths == [
        "/v1/status",
        "/v1/snapshot/nse",
        "/v1/ohlcv/nse/SETFGOLD",
    ]
    allowed = ("/v1/status", "/v1/snapshot/", "/v1/ohlcv/")
    assert all(path.startswith(allowed) for path in paths)
    for url, auth in captured:
        assert "apikey" not in url.lower()
        assert "tejhq-secret-header-key" not in url
        assert auth == "Bearer tejhq-secret-header-key"
        query = urlparse(url).query
        assert query == "" or "date=" in query or "from=" in query


def test_tejhq_keyless_mode_omits_auth_header(monkeypatch):
    captured: list[str | None] = []

    def fake_urlopen(req, timeout=15):
        captured.append(req.get_header("Authorization"))
        return _FakeResponse({"trading_date": "2026-12-29", "stage": "closed"})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = TejHQAdapter(_settings(tejhq_key=None))
    assert adapter.has_key is False
    adapter.fetch_status()
    assert captured == [None]


@pytest.mark.parametrize(
    ("status_code", "error_cls"),
    [
        (401, ProviderCredentialsError),
        (402, ProviderPlanError),
        (429, ProviderRateLimitError),
        (500, ProviderUnavailableError),
    ],
)
def test_tejhq_http_errors_are_sanitized(monkeypatch, status_code, error_cls):
    secret = "tejhq-super-secret-key-000"
    adapter = TejHQAdapter(_settings(tejhq_key=secret))

    def fake_urlopen(req, timeout=15):
        raise urllib.error.HTTPError(
            req.full_url, status_code, "provider error", hdrs=None, fp=None
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    with pytest.raises(error_cls) as exc_info:
        adapter.fetch_status()
    assert secret not in str(exc_info.value)
    assert "api_key" not in str(exc_info.value).lower()
    assert "bearer" not in str(exc_info.value).lower()


def test_tejhq_payload_parsing_is_exact_and_never_zeros_missing_data():
    snapshot = parse_tejhq_snapshot(
        {
            "data": [
                {
                    "symbol": "reliance",
                    "series": "eq",
                    "isin": " INE002A01018 ",
                    "name": " Reliance ",
                    "close": "2500.50",
                    "prev_close": "2490",
                },
                {"symbol": "SUSPENDED", "close": "0"},
                {"symbol": "NO_CLOSE"},
                {"symbol": " ", "close": "10"},
            ]
        },
        exchange="NSE",
    )
    assert len(snapshot) == 1
    row = snapshot[0]
    assert row.symbol == "RELIANCE"
    assert row.isin == "INE002A01018"
    assert row.name == "Reliance"
    assert row.close == Decimal("2500.50")
    assert row.prev_close == Decimal("2490")

    with pytest.raises(ProviderPayloadError):
        parse_tejhq_snapshot({"data": "not-a-list"}, exchange="NSE")
    with pytest.raises(ProviderPayloadError):
        parse_tejhq_snapshot([], exchange="NSE")

    ohlcv = parse_tejhq_ohlcv(
        {
            "data": [
                {"date": "2026-12-29", "close": "2500.50"},
                {"date": "2026-12-28", "close": "2480"},
                {"date": "2026-12-27", "close": "-1"},
            ]
        },
        symbol="RELIANCE",
    )
    assert [r.date for r in ohlcv] == [date(2026, 12, 28), date(2026, 12, 29)]
    assert [r.close for r in ohlcv] == [Decimal("2480"), Decimal("2500.50")]
    with pytest.raises(ProviderPayloadError):
        parse_tejhq_ohlcv(
            {"data": [{"date": "bad", "close": "2500"}]}, symbol="RELIANCE"
        )

    status = parse_tejhq_status({"trading_date": "2026-12-29", "stage": "closed"})
    assert status.trading_date == date(2026, 12, 29)
    with pytest.raises(ProviderPayloadError):
        parse_tejhq_status({"trading_date": 20261229})


def test_tejhq_eod_convention_is_never_live():
    assert tejhq_eod_as_of(date(2026, 12, 29)) == datetime(
        2026, 12, 29, 10, 0, tzinfo=timezone.utc
    )
    adapter = TejHQAdapter(_settings())
    assert adapter.capabilities.freshness == "eod"
    assert adapter.capabilities.markets == frozenset({"IN"})
    assert "live" not in adapter.capabilities.freshness


def test_tejhq_rename_meta_is_conservative():
    adapter = TejHQAdapter(_settings())
    meta = {"symbol": "SBIGOLD", "requested_symbol": "SETFGOLD"}
    assert adapter.resolve_symbol_meta(meta, "setfgold") == ("SBIGOLD", "SETFGOLD")
    assert adapter.former_symbol_from_meta(meta, "SETFGOLD") == "SETFGOLD"

    # Current symbol requested: no rename reported.
    assert adapter.resolve_symbol_meta(
        {"symbol": "SBIGOLD", "requested_symbol": "SBIGOLD"}, "SBIGOLD"
    ) == ("SBIGOLD", None)
    assert adapter.resolve_symbol_meta({"symbol": "SBIGOLD"}, "SBIGOLD") == (
        "SBIGOLD",
        None,
    )

    # Untrusted/mismatched metadata never rewrites the requested symbol.
    assert adapter.resolve_symbol_meta(
        {"symbol": "BAD SYMBOL$", "requested_symbol": "SETFGOLD"}, "SETFGOLD"
    ) == ("SETFGOLD", None)
    assert adapter.resolve_symbol_meta(
        {"symbol": "SBIGOLD", "requested_symbol": "OTHER"}, "SETFGOLD"
    ) == ("SETFGOLD", None)
    assert adapter.resolve_symbol_meta(
        {"symbol": "X" * 100, "requested_symbol": "SETFGOLD"}, "SETFGOLD"
    ) == ("SETFGOLD", None)
    assert adapter.resolve_symbol_meta({}, "SETFGOLD") == ("SETFGOLD", None)


def test_twelvedata_us_only_and_exact_daily_parsing():
    assert TWELVEDATA_CAPABILITIES.markets == frozenset({"US"})

    hits = parse_twelvedata_symbol_search(
        {
            "data": [
                {
                    "symbol": "AAPL",
                    "instrument_name": "Apple Inc.",
                    "exchange": "NASDAQ",
                    "instrument_type": "Common Stock",
                    "country": "United States",
                    "currency": "USD",
                },
                {
                    "symbol": "RELIANCE",
                    "instrument_name": "Reliance Industries",
                    "exchange": "NSE",
                    "instrument_type": "Common Stock",
                    "country": "India",
                    "currency": "INR",
                },
                {
                    "symbol": "NONUS",
                    "instrument_name": "Non US",
                    "exchange": "NYSE",
                    "instrument_type": "Common Stock",
                    "country": "India",
                    "currency": "USD",
                },
            ]
        }
    )
    assert [hit.symbol for hit in hits] == ["AAPL"]
    assert hits[0].exchange == "NASDAQ"

    rows = parse_twelvedata_time_series(
        {
            "values": [
                {"datetime": "2026-12-29", "close": "210.25"},
                {"datetime": "2026-12-28", "close": "209.10"},
                {"datetime": "2026-12-27", "close": "0"},
            ]
        },
        symbol="AAPL",
    )
    assert [row.date for row in rows] == [date(2026, 12, 28), date(2026, 12, 29)]
    assert rows[1].close == Decimal("210.25")


def test_amfi_scheme_rows_keep_plan_and_option_for_catalog_names():
    rows = parse_amfi_scheme_rows(
        "\n".join(
            [
                "120503;INF846K01EW2;-;Axis Bluechip Fund;Direct Plan;Growth;65.4321;29-Dec-2026",
                "119551;INF209K01YM2;-;Aditya Birla Sun Life Tax Relief 96;42.1000;29-Dec-2026",
            ]
        )
    )
    assert len(rows) == 2
    assert rows[0].scheme_code == "120503"
    assert rows[0].plan == "Direct Plan"
    assert rows[0].option == "Growth"
    assert rows[0].nav == Decimal("65.4321")
    assert rows[1].plan is None
    assert rows[1].nav == Decimal("42.1000")


class _OversizedResponse:
    def __init__(self, size: int) -> None:
        self._size = size

    def read(self, amount: int = -1) -> bytes:
        if amount is None or amount < 0:
            return b"x" * self._size
        return b"x" * min(amount, self._size)

    def __enter__(self) -> "_OversizedResponse":
        return self

    def __exit__(self, *args) -> None:
        return None


@pytest.mark.parametrize(
    ("exchange", "symbol"),
    [
        ("../NSE", "RELIANCE"),
        ("NSE/../BSE", "RELIANCE"),
        ("NSE?x=1", "RELIANCE"),
        ("NSE#frag", "RELIANCE"),
        ("NSE BSE", "RELIANCE"),
        ("", "RELIANCE"),
        ("NSE", ""),
        ("NSE", "."),
        ("NSE", ".."),
        ("NSE", "../RELIANCE"),
        ("NSE", "RELIANCE/../../etc/passwd"),
        ("NSE", "RELIANCE?x=1"),
        ("NSE", "RELIANCE#frag"),
        ("NSE", "REL%2fIANCE"),
        ("NSE", "RE LIANCE"),
        ("NSE", "REL\tIANCE"),
        ("NSE", "RELIANCE\\x"),
        ("NSE", "RELIANCE."),
        ("NSE", "RE..LIANCE"),
        ("NSE", "A" * 65),
    ],
)
def test_tejhq_rejects_hostile_identity_before_http(monkeypatch, exchange, symbol):
    calls: list[str] = []

    def fake_urlopen(req, timeout=15):
        calls.append(req.full_url)
        raise AssertionError("HTTP must not be called for hostile input")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = TejHQAdapter(_settings(tejhq_key="tejhq-secret-key"))

    with pytest.raises(ProviderInputError) as exc_info:
        adapter.fetch_ohlcv_with_meta(
            exchange, symbol, date(2026, 12, 22), date(2026, 12, 29)
        )
    assert calls == []
    assert "tejhq-secret-key" not in str(exc_info.value)
    assert "api_key" not in str(exc_info.value).lower()


@pytest.mark.parametrize(
    "exchange", ["../NSE", "NSE/..", "NSE?x=1", "NSE#frag", "NSE BSE", ""]
)
def test_tejhq_rejects_hostile_exchange_for_snapshot(monkeypatch, exchange):
    calls: list[str] = []

    def fake_urlopen(req, timeout=15):
        calls.append(req.full_url)
        raise AssertionError("HTTP must not be called for hostile input")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = TejHQAdapter(_settings())
    with pytest.raises(ProviderInputError):
        adapter.fetch_snapshot(exchange, date(2026, 12, 29))
    assert calls == []


def test_tejhq_valid_symbols_are_normalized_and_only_free_urls_emitted(monkeypatch):
    captured: list[str] = []

    def fake_urlopen(req, timeout=15):
        captured.append(req.full_url)
        return _FakeResponse({"data": [{"date": "2026-12-29", "close": "10.00"}]})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = TejHQAdapter(_settings(tejhq_key="tejhq-secret-key"))
    valid_symbols = ("RELIANCE", "SBIGOLD", "SETFGOLD", "M&M", "BAJAJ-AUTO")
    for symbol in valid_symbols:
        adapter.fetch_ohlcv("nse", symbol, date(2026, 12, 29), date(2026, 12, 29))

    paths = [urlparse(url).path for url in captured]
    assert paths[0] == "/v1/ohlcv/nse/RELIANCE"
    assert "/v1/ohlcv/nse/SBIGOLD" in paths
    assert "/v1/ohlcv/nse/SETFGOLD" in paths
    assert "/v1/ohlcv/nse/M%26M" in paths
    assert "/v1/ohlcv/nse/BAJAJ-AUTO" in paths

    allowed_path = re.compile(
        r"^/v1/(status|snapshot/(nse|bse)|ohlcv/(nse|bse)/[A-Z0-9&._%-]+)$"
    )
    for url in captured:
        parsed = urlparse(url)
        assert parsed.scheme == "https"
        assert parsed.netloc == "api.tejhq.dev"
        assert parsed.fragment == ""
        assert allowed_path.fullmatch(parsed.path)
        assert set(parse_qs(parsed.query)) <= {"date", "from", "to"}
        assert "tejhq-secret-key" not in url
        assert "apikey" not in url.lower()


def test_provider_response_reads_are_bounded(monkeypatch):
    response = _OversizedResponse(MAX_PROVIDER_RESPONSE_BYTES + 1)
    with pytest.raises(ProviderPayloadError, match="exceeded the maximum allowed size"):
        read_bounded_response(response, provider="Test")

    secret = "tejhq-secret-over-limit-key"
    adapter = TejHQAdapter(_settings(tejhq_key=secret))

    def fake_urlopen(req, timeout=15):
        return _OversizedResponse(MAX_PROVIDER_RESPONSE_BYTES + 1)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ProviderPayloadError) as exc_info:
        adapter.fetch_status()
    message = str(exc_info.value)
    assert secret not in message
    assert "api.tejhq.dev" not in message
    assert "v1/status" not in message

    # Text endpoints (AMFI NAV) use the same bounded reader.
    amfi = AmfiNavAdapter()
    with pytest.raises(ProviderPayloadError, match="AMFI NAV response exceeded"):
        list(amfi.fetch_navs())


def test_provider_redirect_handler_rejects_and_opener_installed():
    handler = RejectRedirectsHandler()
    req = urllib.request.Request("https://api.tejhq.dev/v1/status")
    with pytest.raises(ProviderUnavailableError) as exc_info:
        handler.redirect_request(
            req,
            None,
            302,
            "Found",
            {},  # type: ignore[arg-type]
            "https://evil.example/collect?apikey=redirect-secret",
        )
    message = str(exc_info.value)
    assert "redirect" in message.lower()
    assert "evil.example" not in message
    assert "redirect-secret" not in message

    original_opener = urllib.request._opener  # type: ignore[attr-defined]
    original_flag = provider_base._SAFE_OPENER_INSTALLED
    try:
        provider_base._SAFE_OPENER_INSTALLED = False
        provider_base._ensure_safe_urllib_opener()
        installed = urllib.request._opener  # type: ignore[attr-defined]
        assert installed is not None
        assert any(
            isinstance(candidate, RejectRedirectsHandler)
            for candidate in installed.handlers
        )
    finally:
        urllib.request._opener = original_opener  # type: ignore[attr-defined]
        provider_base._SAFE_OPENER_INSTALLED = original_flag
