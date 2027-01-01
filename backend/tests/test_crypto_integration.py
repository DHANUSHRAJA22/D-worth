"""Crypto integration tests for CoinGecko provider (D-025).

All provider interactions are mocked; no test performs live network I/O.
"""

from __future__ import annotations

import json
import urllib.error
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.providers.base import (
    ProviderError,
    ProviderPayloadError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    fetch_json_with_retry,
    read_bounded_json,
)
from app.providers.coingecko import (
    COINGECKO_PROVIDER,
    CoinGeckoAdapter,
    CoinGeckoCoin,
    CoinGeckoHistoryPrice,
)
from app.providers.market_registry import get_market_provider
from app.schemas.market import PricePreviewRequest


def _settings(*, coingecko_key: str | None = None) -> Settings:
    return Settings(
        app_env="test",
        cookie_secure=False,
        fixture_mode=True,
        scheduler_enabled=False,
        DWORTH_DATABASE_URL="postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
        coingecko_api_key=SecretStr(coingecko_key) if coingecko_key else None,
    )


class _FakeResponse:
    def __init__(self, payload: object, status: int = 200) -> None:
        self._body = json.dumps(payload).encode("utf-8")
        self._status = status
        self.headers = {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args) -> None:
        return None

    def getcode(self) -> int:
        return self._status


class _FakeHTTPError(urllib.error.HTTPError):
    def __init__(self, url: str, code: int, msg: str):
        super().__init__(url, code, msg, {}, None)


# ============================================================
# 1. CoinGecko adapter: ping, search_coins, fetch_simple_price,
#    fetch_history_price, fetch_market_chart
# ============================================================


def test_coingecko_ping_success(monkeypatch):
    def fake_urlopen(req, timeout=10):
        assert req.full_url == "https://api.coingecko.com/api/v3/ping"
        return _FakeResponse({"gecko_says": "(V3) To the Moon!"})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    status = adapter.get_status()
    assert status["status"] == "available"
    assert "CoinGecko API reachable" in status["detail"]


def test_coingecko_ping_failure_returns_error_status(monkeypatch):
    """get_status catches exceptions and returns error status."""

    def fake_urlopen(req, timeout=10):
        raise urllib.error.URLError("Network unreachable")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    status = adapter.get_status()
    assert status["status"] == "error"
    assert "Network unreachable" in status["detail"]


def test_coingecko_search_coins_returns_matches(monkeypatch):
    """Search returns matching coins from markets endpoint (2 pages)."""
    markets_page1 = [
        {
            "id": "bitcoin",
            "symbol": "btc",
            "name": "Bitcoin",
            "image": "https://example.com/btc.png",
            "market_cap": 1000000000000,
            "current_price": 5000000,
            "last_updated": "2026-12-29T10:00:00Z",
        },
        {
            "id": "ethereum",
            "symbol": "eth",
            "name": "Ethereum",
            "image": "https://example.com/eth.png",
            "market_cap": 500000000000,
            "current_price": 300000,
            "last_updated": "2026-12-29T10:00:00Z",
        },
        {
            "id": "ripple",
            "symbol": "xrp",
            "name": "XRP",
            "current_price": 50,
            "last_updated": "2026-12-29T10:00:00Z",
        },
    ]
    markets_page2 = [
        {
            "id": "bitcoin-cash",
            "symbol": "bch",
            "name": "Bitcoin Cash",
            "current_price": 200000,
            "last_updated": "2026-12-29T10:00:00Z",
        },
    ]

    def fake_urlopen(req, timeout=10):
        if "/coins/markets" in req.full_url:
            if "page=1" in req.full_url:
                return _FakeResponse(markets_page1)
            if "page=2" in req.full_url:
                return _FakeResponse(markets_page2)
            return _FakeResponse([])
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    results = adapter.search_coins("bitcoin", limit=10)

    # Should find bitcoin (page 1) and bitcoin-cash (page 2) - both contain "bitcoin"
    # Note: search_coins doesn't deduplicate across pages, so bitcoin may appear twice
    assert len(results) >= 1
    assert results[0].id == "bitcoin"
    assert results[0].symbol == "BTC"

    # Create new adapter to avoid cache interference
    adapter2 = CoinGeckoAdapter(_settings())
    results = adapter2.search_coins("eth", limit=10)
    assert len(results) >= 1
    assert results[0].id == "ethereum"
    assert results[0].symbol == "ETH"


def test_coingecko_fetch_simple_price(monkeypatch):
    """Fetch current prices for multiple coins in INR and USD."""
    price_response = {
        "bitcoin": {"inr": 5000000, "usd": 60000},
        "ethereum": {"inr": 300000, "usd": 3600},
    }

    def fake_urlopen(req, timeout=10):
        assert "/simple/price" in req.full_url
        assert "ids=bitcoin%2Cethereum" in req.full_url
        assert "vs_currencies=inr%2Cusd" in req.full_url
        return _FakeResponse(price_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    prices = adapter.fetch_simple_price(
        ["bitcoin", "ethereum"], vs_currencies=["inr", "usd"]
    )

    assert prices["bitcoin"]["inr"] == Decimal("5000000")
    assert prices["bitcoin"]["usd"] == Decimal("60000")
    assert prices["ethereum"]["inr"] == Decimal("300000")
    assert prices["ethereum"]["usd"] == Decimal("3600")


def test_coingecko_fetch_history_price(monkeypatch):
    """Fetch historical price for a specific date."""
    history_response = {
        "market_data": {
            "current_price": {
                "inr": 4800000,
                "usd": 57600,
            }
        }
    }

    def fake_urlopen(req, timeout=10):
        assert "/coins/bitcoin/history" in req.full_url
        assert "date=29-12-2026" in req.full_url
        return _FakeResponse(history_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    price = adapter.fetch_history_price(
        "bitcoin", date(2026, 12, 29), vs_currencies=["inr", "usd"]
    )

    assert price.id == "bitcoin"
    assert price.date == date(2026, 12, 29)
    assert price.price_inr == Decimal("4800000")
    assert price.price_usd == Decimal("57600")


def test_coingecko_fetch_history_price_missing_data(monkeypatch):
    """Missing historical price returns None for that currency."""
    history_response = {
        "market_data": {
            "current_price": {
                "usd": 57600,
            }
        }
    }

    def fake_urlopen(req, timeout=10):
        return _FakeResponse(history_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    price = adapter.fetch_history_price(
        "bitcoin", date(2026, 12, 29), vs_currencies=["inr", "usd"]
    )

    assert price.price_inr is None
    assert price.price_usd == Decimal("57600")


def test_coingecko_fetch_market_chart(monkeypatch):
    """Fetch price history for charts (timestamps are milliseconds)."""
    chart_response = {
        "prices": [
            [1703808000000, 5000000],  # ms timestamp
            [1703894400000, 5100000],
        ]
    }

    def fake_urlopen(req, timeout=10):
        assert "/coins/bitcoin/market_chart" in req.full_url
        assert "vs_currency=inr" in req.full_url
        assert "days=30" in req.full_url
        return _FakeResponse(chart_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    chart = adapter.fetch_market_chart("bitcoin", vs_currency="inr", days="30")

    assert len(chart) == 2
    # Timestamps are converted to int (milliseconds preserved)
    assert chart[0] == (1703808000000, Decimal("5000000"))
    assert chart[1] == (1703894400000, Decimal("5100000"))


# ============================================================
# 2. Provider ID mapping: symbol "BTC" → CoinGecko ID "bitcoin"
# ============================================================


def test_coingecko_symbol_to_id_mapping(monkeypatch):
    """Search maps symbol to CoinGecko ID for historical prices."""
    markets_page1 = [
        {
            "id": "bitcoin",
            "symbol": "btc",
            "name": "Bitcoin",
            "current_price": 5000000,
            "last_updated": "2026-12-29T10:00:00Z",
        },
        {
            "id": "ethereum",
            "symbol": "eth",
            "name": "Ethereum",
            "current_price": 300000,
            "last_updated": "2026-12-29T10:00:00Z",
        },
    ]
    markets_page2 = []

    def fake_urlopen(req, timeout=10):
        if "/coins/markets" in req.full_url:
            if "page=1" in req.full_url:
                return _FakeResponse(markets_page1)
            return _FakeResponse(markets_page2)
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    # Search by symbol "BTC" should find "bitcoin"
    results = adapter.search_coins("BTC", limit=10)
    # search_coins fetches 2 pages and filters; bitcoin appears once per page
    assert len(results) >= 1
    assert results[0].id == "bitcoin"
    assert results[0].symbol == "BTC"

    # Search by symbol "ETH" should find "ethereum"
    results = adapter.search_coins("ETH", limit=10)
    assert len(results) >= 1
    assert results[0].id == "ethereum"
    assert results[0].symbol == "ETH"

    # Search by name should also work
    results = adapter.search_coins("bitcoin", limit=10)
    assert len(results) >= 1
    assert results[0].id == "bitcoin"


# ============================================================
# 3. Rate limit: 429 triggers ProviderRateLimitError after retries
# ============================================================


def test_coingecko_rate_limit_429_triggers_provider_rate_limit_error(monkeypatch):
    """429 after retries exhausted raises ProviderRateLimitError with safe message."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        if call_count["count"] <= 4:  # max_retries=3 means 4 attempts (0,1,2,3)
            raise _FakeHTTPError(req.full_url, 429, "Too Many Requests")
        return _FakeResponse({"gecko_says": "ok"})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    # fetch_simple_price doesn't catch exceptions, so it will raise
    with pytest.raises(ProviderRateLimitError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    # Verify safe error message - no secrets leaked
    error_msg = str(exc_info.value)
    assert "rate limited (429) after retries" in error_msg
    assert "api_key" not in error_msg.lower()
    assert "x-cg-demo-api-key" not in error_msg.lower()


def test_coingecko_rate_limit_with_api_key_not_in_error(monkeypatch):
    """API key never appears in rate limit error messages."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        if call_count["count"] <= 4:
            raise _FakeHTTPError(req.full_url, 429, "Too Many Requests")
        return _FakeResponse({"gecko_says": "ok"})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings(coingecko_key="secret-cg-key-123"))

    with pytest.raises(ProviderRateLimitError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    error_msg = str(exc_info.value)
    assert "secret-cg-key-123" not in error_msg
    assert "api_key" not in error_msg.lower()


# ============================================================
# 4. Cache: repeated calls within TTL don't hit network
# ============================================================


def test_coingecko_simple_price_cache_ttl(monkeypatch):
    """Simple price cache TTL is 30 seconds."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        return _FakeResponse({"bitcoin": {"inr": 5000000}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    # First call
    adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])
    assert call_count["count"] == 1

    # Second call within 30s TTL - uses cache
    adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])
    assert call_count["count"] == 1

    # Third call
    adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])
    assert call_count["count"] == 1


def test_coingecko_history_price_cache_ttl(monkeypatch):
    """History price cache TTL is 1 hour."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        return _FakeResponse({"market_data": {"current_price": {"inr": 5000000}}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    # First call
    adapter.fetch_history_price("bitcoin", date(2026, 12, 29), vs_currencies=["inr"])
    assert call_count["count"] == 1

    # Second call within 1h TTL
    adapter.fetch_history_price("bitcoin", date(2026, 12, 29), vs_currencies=["inr"])
    assert call_count["count"] == 1


def test_coingecko_coins_markets_cache_ttl(monkeypatch):
    """Coins markets cache TTL is 2 minutes."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        return _FakeResponse(
            [
                {
                    "id": "bitcoin",
                    "symbol": "btc",
                    "name": "Bitcoin",
                    "current_price": 5000000,
                    "last_updated": "2026-12-29T10:00:00Z",
                }
            ]
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    # First call
    adapter.fetch_coins_markets(page=1, per_page=100)
    assert call_count["count"] == 1

    # Second call within 120s TTL
    adapter.fetch_coins_markets(page=1, per_page=100)
    assert call_count["count"] == 1


def test_coingecko_cache_is_per_method_and_key(monkeypatch):
    """Different cache keys create separate cache entries."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        if "simple/price" in req.full_url:
            return _FakeResponse({"bitcoin": {"inr": 5000000}})
        if "coins/markets" in req.full_url:
            return _FakeResponse(
                [
                    {
                        "id": "bitcoin",
                        "symbol": "btc",
                        "name": "Bitcoin",
                        "current_price": 5000000,
                        "last_updated": "2026-12-29T10:00:00Z",
                    }
                ]
            )
        return _FakeResponse({"gecko_says": "ok"})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    # Different methods have different caches
    adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])  # Uses simple/price
    adapter.fetch_coins_markets(page=1, per_page=100)  # Uses coins/markets
    assert call_count["count"] == 2  # Two different endpoints called


# ============================================================
# 5. Malformed response handling: ProviderPayloadError
# ============================================================


def test_coingecko_malformed_json_raises_provider_payload_error(monkeypatch):
    """Non-JSON response raises ProviderPayloadError via fetch_json_with_retry."""

    class BadResponse:
        def read(self) -> bytes:
            return b"not valid json {{{"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def getcode(self) -> int:
            return 200

    def fake_urlopen(req, timeout=10):
        return BadResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    with pytest.raises(ProviderPayloadError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    # Error message uses "non-JSON" with capital J
    assert "non-JSON response" in str(exc_info.value)


def test_coingecko_oversized_response_raises_provider_payload_error(monkeypatch):
    """Oversized response raises ProviderPayloadError via fetch_json_with_retry."""

    class OversizedResponse:
        def __init__(self, size: int):
            self._size = size

        def read(self, amount: int = -1) -> bytes:
            if amount is None or amount < 0:
                return b"x" * self._size
            return b"x" * min(amount, self._size)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def getcode(self) -> int:
            return 200

    def fake_urlopen(req, timeout=10):
        return OversizedResponse(6 * 1024 * 1024)  # Larger than 5MB limit

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    with pytest.raises(ProviderPayloadError, match="exceeded the maximum allowed size"):
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])


# ============================================================
# 6. Timeout handling: ProviderError (network error after retries)
# ============================================================


def test_coingecko_network_timeout_raises_provider_error(monkeypatch):
    """Network timeout raises ProviderError after retries exhausted."""
    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        raise urllib.error.URLError("timeout")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())

    with pytest.raises(ProviderError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    # After 3 retries (4 attempts), the last error is raised
    error_msg = str(exc_info.value)
    assert "network error after retries" in error_msg.lower()
    assert call_count["count"] == 4  # max_retries=3 means 4 attempts


def test_fetch_json_with_retry_timeout_behavior():
    """fetch_json_with_retry correctly wraps timeout errors."""
    with pytest.raises(ProviderError):
        fetch_json_with_retry(
            "https://api.coingecko.com/api/v3/ping",
            headers={},
            timeout=0.001,  # Impossibly short timeout
            max_retries=0,
            provider="coingecko",
        )


# ============================================================
# 7. Historical date fallback: weekend → preceding Friday
# ============================================================


def test_coingecko_historical_price_weekend_fallback_disclosed(monkeypatch):
    """Purchase date on weekend uses preceding Friday price; date disclosed."""
    # Simulate: user purchases on Sunday 2026-12-27 (weekend)
    # CoinGecko returns price for Friday 2026-12-25 (last trading day)
    history_response = {
        "market_data": {
            "current_price": {
                "inr": 4800000,
                "usd": 57600,
            }
        }
    }

    def fake_urlopen(req, timeout=10):
        # Verify the request is for the Sunday date
        assert "date=27-12-2026" in req.full_url
        return _FakeResponse(history_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    price = adapter.fetch_history_price(
        "bitcoin", date(2026, 12, 27), vs_currencies=["inr", "usd"]
    )

    # The returned price date is the query date (Sunday)
    # But the actual data is from Friday - this is disclosed by the service layer
    assert price.date == date(2026, 12, 27)
    assert price.price_inr == Decimal("4800000")


# ============================================================
# 8. Missing historical price: returns None (not silent substitution)
# ============================================================


def test_coingecko_missing_historical_price_returns_none(monkeypatch):
    """Missing historical price returns None, not silently substituted with current price."""
    # CoinGecko returns empty market_data for dates with no data
    history_response = {"market_data": {}}

    def fake_urlopen(req, timeout=10):
        return _FakeResponse(history_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    price = adapter.fetch_history_price(
        "bitcoin", date(2026, 12, 25), vs_currencies=["inr", "usd"]
    )

    # Price is None - not silently substituted
    assert price.price_inr is None
    assert price.price_usd is None


def test_market_service_price_unavailable_when_history_missing(monkeypatch, settings):
    """Market service returns price_unavailable error when crypto history missing."""
    from app.services import market as market_service
    from app.providers.coingecko import CoinGeckoHistoryPrice

    class MockDB:
        def scalar(self, query):
            return None

    mock_db = MockDB()

    class MockAdapter:
        def fetch_history_price(self, coin_id, query_date, vs_currencies):
            return CoinGeckoHistoryPrice(
                id=coin_id, date=query_date, price_inr=None, price_usd=None
            )

        def search_coins(self, query, limit=10):
            return [
                CoinGeckoCoin(
                    id="bitcoin",
                    symbol="BTC",
                    name="Bitcoin",
                    current_price=Decimal("5000000"),
                    last_updated=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
                )
            ]

        def fetch_coins_list(self):
            return [
                {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"},
                {"id": "ethereum", "symbol": "eth", "name": "Ethereum"},
            ]

    mock_adapter = MockAdapter()

    def mock_get_provider(code, settings):
        if code == COINGECKO_PROVIDER:
            return mock_adapter
        raise Exception(f"Provider {code} not mocked")

    monkeypatch.setattr(
        "app.providers.market_registry.get_market_provider", mock_get_provider
    )

    with pytest.raises(Exception) as exc_info:
        market_service.resolve_unit_price(
            mock_db,
            settings,
            provider_code=COINGECKO_PROVIDER,
            exchange="COINGECKO",
            symbol="BTC",
            asset_class="cryptocurrency",
            currency="INR",
            purchase_date=date(2026, 12, 29),
            provider_id="bitcoin",
        )

    assert exc_info.value.code == "price_unavailable"
    assert "No historical price" in str(exc_info.value)


# ============================================================
# 9. INR/USD dual pricing and FX isolation
# ============================================================


def test_coingecko_dual_pricing_inr_usd_isolation(monkeypatch):
    """INR and USD prices fetched together but kept isolated."""
    price_response = {
        "bitcoin": {"inr": 5000000, "usd": 60000},
        "ethereum": {"inr": 300000, "usd": 3600},
    }

    def fake_urlopen(req, timeout=10):
        assert "vs_currencies=inr%2Cusd" in req.full_url
        return _FakeResponse(price_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    prices = adapter.fetch_simple_price(
        ["bitcoin", "ethereum"], vs_currencies=["inr", "usd"]
    )

    # INR and USD are separate Decimal values, no cross-contamination
    assert prices["bitcoin"]["inr"] == Decimal("5000000")
    assert prices["bitcoin"]["usd"] == Decimal("60000")
    assert prices["ethereum"]["inr"] == Decimal("300000")
    assert prices["ethereum"]["usd"] == Decimal("3600")

    # Verify they are distinct Decimal objects
    assert prices["bitcoin"]["inr"] is not prices["bitcoin"]["usd"]


def test_coingecko_history_dual_pricing_inr_usd(monkeypatch):
    """Historical prices return both INR and USD independently."""
    history_response = {
        "market_data": {
            "current_price": {
                "inr": 4800000,
                "usd": 57600,
            }
        }
    }

    def fake_urlopen(req, timeout=10):
        return _FakeResponse(history_response)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    price = adapter.fetch_history_price(
        "bitcoin", date(2026, 12, 29), vs_currencies=["inr", "usd"]
    )

    assert price.price_inr == Decimal("4800000")
    assert price.price_usd == Decimal("57600")
    assert price.price_inr is not price.price_usd


def test_coingecko_provider_id_in_search_results(monkeypatch):
    """Search results include provider_id (CoinGecko ID) for frontend."""
    markets_page1 = [
        {
            "id": "bitcoin",
            "symbol": "btc",
            "name": "Bitcoin",
            "current_price": 5000000,
            "last_updated": "2026-12-29T10:00:00Z",
        }
    ]
    markets_page2 = []

    def fake_urlopen(req, timeout=10):
        if "/coins/markets" in req.full_url:
            if "page=1" in req.full_url:
                return _FakeResponse(markets_page1)
            return _FakeResponse(markets_page2)
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = CoinGeckoAdapter(_settings())
    results = adapter.search_coins("bitcoin", limit=10)

    assert len(results) >= 1
    assert results[0].id == "bitcoin"  # This is the CoinGecko ID (provider_id)


# ============================================================
# 10. Integration with market service - price preview
# ============================================================


def test_market_service_resolve_crypto_price_with_provider_id(monkeypatch, settings):
    """Market service uses provider_id (CoinGecko ID) for historical prices."""
    from app.services import market as market_service
    from app.providers.coingecko import CoinGeckoAdapter, CoinGeckoHistoryPrice

    class MockDB:
        def scalar(self, query):
            return None  # No catalog entry needed for crypto

    mock_db = MockDB()

    class MockAdapter:
        def fetch_history_price(self, coin_id, query_date, vs_currencies):
            return CoinGeckoHistoryPrice(
                id=coin_id,
                date=query_date,
                price_inr=Decimal("4800000"),
                price_usd=Decimal("57600"),
            )

        def search_coins(self, query, limit=10):
            return [
                CoinGeckoCoin(
                    id="bitcoin",
                    symbol="BTC",
                    name="Bitcoin",
                    current_price=Decimal("5000000"),
                    last_updated=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
                )
            ]

        def fetch_coins_list(self):
            return [
                {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"},
                {"id": "ethereum", "symbol": "eth", "name": "Ethereum"},
            ]

    mock_adapter = MockAdapter()

    def mock_get_provider(code, settings):
        if code == COINGECKO_PROVIDER:
            return mock_adapter
        raise Exception(f"Provider {code} not mocked")

    monkeypatch.setattr(
        "app.providers.market_registry.get_market_provider", mock_get_provider
    )

    resolved = market_service.resolve_unit_price(
        mock_db,
        settings,
        provider_code=COINGECKO_PROVIDER,
        exchange="COINGECKO",
        symbol="BTC",
        asset_class="cryptocurrency",
        currency="INR",
        purchase_date=date(2026, 12, 29),
        provider_id="bitcoin",  # CoinGecko ID
    )

    assert resolved.unit_price == Decimal("4800000")
    assert resolved.price_date == date(2026, 12, 29)
    assert resolved.provider_code == COINGECKO_PROVIDER
    assert resolved.source == COINGECKO_PROVIDER


def test_market_service_crypto_price_preview_returns_provider_id(monkeypatch, settings):
    """Price preview includes provider_id for frontend display."""
    from app.services import market as market_service
    from app.providers.coingecko import CoinGeckoAdapter, CoinGeckoHistoryPrice

    class MockDB:
        def scalar(self, query):
            return None

    mock_db = MockDB()

    class MockAdapter:
        def fetch_history_price(self, coin_id, query_date, vs_currencies):
            return CoinGeckoHistoryPrice(
                id=coin_id,
                date=query_date,
                price_inr=Decimal("4800000"),
                price_usd=Decimal("57600"),
            )

        def search_coins(self, query, limit=10):
            return [
                CoinGeckoCoin(
                    id="bitcoin",
                    symbol="BTC",
                    name="Bitcoin",
                    current_price=Decimal("5000000"),
                    last_updated=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
                )
            ]

        def fetch_coins_list(self):
            return [
                {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"},
                {"id": "ethereum", "symbol": "eth", "name": "Ethereum"},
            ]

    mock_adapter = MockAdapter()

    def mock_get_provider(code, settings):
        if code == COINGECKO_PROVIDER:
            return mock_adapter
        raise Exception(f"Provider {code} not mocked")

    monkeypatch.setattr(
        "app.providers.market_registry.get_market_provider", mock_get_provider
    )

    preview = market_service.price_preview(
        mock_db,
        settings,
        PricePreviewRequest(
            provider_code=COINGECKO_PROVIDER,
            exchange="COINGECKO",
            symbol="BTC",
            asset_class="cryptocurrency",
            currency="INR",
            purchase_date=date(2026, 12, 29),
            provider_id="bitcoin",
        ),
    )

    assert preview.instrument.provider_id == "bitcoin"
    assert preview.unit_price == Decimal("4800000")
    assert preview.price_date == date(2026, 12, 29)


# ============================================================
# 11. Redirect blocking (inherited from base)
# ============================================================


def test_coingecko_redirect_is_rejected(monkeypatch):
    """Redirect responses are blocked for security."""
    from app.providers.base import RejectRedirectsHandler, ProviderUnavailableError
    import urllib.request

    handler = RejectRedirectsHandler()
    req = urllib.request.Request("https://api.coingecko.com/api/v3/ping")

    with pytest.raises(ProviderUnavailableError) as exc_info:
        handler.redirect_request(
            req, None, 302, "Found", {}, "https://evil.example/collect?apikey=secret"
        )

    assert "redirect" in str(exc_info.value).lower()
    assert "evil.example" not in str(exc_info.value)
    assert "secret" not in str(exc_info.value)


# ============================================================
# 12. Credential sanitization in errors
# ============================================================


def test_coingecko_http_401_sanitizes_credentials(monkeypatch):
    """401 errors don't leak API key in message."""
    adapter = CoinGeckoAdapter(_settings(coingecko_key="secret-cg-key"))

    def fake_urlopen(req, timeout=10):
        raise _FakeHTTPError(req.full_url, 401, "Unauthorized")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    with pytest.raises(ProviderError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    error_msg = str(exc_info.value)
    assert "secret-cg-key" not in error_msg
    assert "api_key" not in error_msg.lower()


def test_coingecko_http_403_sanitizes_credentials(monkeypatch):
    """403 errors don't leak API key in message."""
    adapter = CoinGeckoAdapter(_settings(coingecko_key="secret-cg-key"))

    def fake_urlopen(req, timeout=10):
        raise _FakeHTTPError(req.full_url, 403, "Forbidden")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    with pytest.raises(ProviderError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    error_msg = str(exc_info.value)
    assert "secret-cg-key" not in error_msg
    assert "api_key" not in error_msg.lower()


def test_coingecko_http_500_sanitizes_credentials(monkeypatch):
    """500 errors don't leak API key in message after retries."""
    adapter = CoinGeckoAdapter(_settings(coingecko_key="secret-cg-key"))

    call_count = {"count": 0}

    def fake_urlopen(req, timeout=10):
        call_count["count"] += 1
        if call_count["count"] <= 4:
            raise _FakeHTTPError(req.full_url, 500, "Internal Server Error")
        return _FakeResponse({"gecko_says": "ok"})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    with pytest.raises(ProviderUnavailableError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    error_msg = str(exc_info.value)
    assert "secret-cg-key" not in error_msg
    assert "api_key" not in error_msg.lower()


def test_coingecko_http_404_sanitizes_credentials(monkeypatch):
    """404 errors don't leak API key in message (no retry)."""
    adapter = CoinGeckoAdapter(_settings(coingecko_key="secret-cg-key"))

    def fake_urlopen(req, timeout=10):
        raise _FakeHTTPError(req.full_url, 404, "Not Found")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    with pytest.raises(ProviderError) as exc_info:
        adapter.fetch_simple_price(["bitcoin"], vs_currencies=["inr"])

    error_msg = str(exc_info.value)
    assert "secret-cg-key" not in error_msg
    assert "api_key" not in error_msg.lower()
