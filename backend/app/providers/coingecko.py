"""CoinGecko Demo API adapter (D-025).

Free-tier endpoints for cryptocurrency market data:
- GET /simple/price -- current prices (batch multiple ids, vs_currencies=inr,usd)
- GET /coins/markets -- search/discover with name, symbol, logo, market cap
- GET /coins/{id}/history -- price on a specific date (buy-date P&L)
- GET /coins/{id}/market_chart -- price history for charts (optional)

Rate limits: 10-30 calls/minute depending on endpoint. Implementation caches,
batches where possible, and backs off on 429.

Key: DWORTH_COINGECKO_API_KEY (header x-cg-demo-api-key). Optional for Demo plan;
without key, lower limits apply. Never logged or committed.
"""

from __future__ import annotations

from collections import OrderedDict

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.base import (
    ProviderError,
    ProviderInputError,
    ProviderPayloadError,
    fetch_json_with_retry,
)

COINGECKO_PROVIDER = "coingecko"
COINGECKO_BASE_URL = "https://api.coingecko.com/api/v3"

# CoinGecko ids are lowercase alphanumeric with hyphens (e.g. "bitcoin").
# Anything else must be rejected before it is interpolated into a URL path.
COIN_ID_REGEX = re.compile(r"^[a-z0-9-]+$")


def _validate_coin_id(coin_id: str) -> str:
    """Validate a CoinGecko coin id before URL interpolation.

    Rejects empty, uppercase, dotted, slashy or otherwise hostile values that
    could traverse paths or inject query/fragment components.
    """
    if not coin_id or not COIN_ID_REGEX.match(coin_id):
        raise ProviderInputError(f"Invalid CoinGecko coin id: {coin_id!r}")
    return coin_id


@dataclass(frozen=True)
class CoinGeckoCoin:
    """Coin from /coins/markets or /coins/list."""

    id: str
    symbol: str
    name: str
    image: str | None = None
    market_cap: Decimal | None = None
    current_price: Decimal | None = None
    last_updated: datetime | None = None


@dataclass(frozen=True)
class CoinGeckoPrice:
    """Price from /simple/price."""

    id: str
    vs_currency: str
    price: Decimal
    last_updated_at: int | None = None


@dataclass(frozen=True)
class CoinGeckoHistoryPrice:
    """Price from /coins/{id}/history."""

    id: str
    date: date
    price_inr: Decimal | None = None
    price_usd: Decimal | None = None


class CoinGeckoAdapter:
    """CoinGecko Demo API adapter.

    The in-process cache is bounded (``_CACHE_MAX_ENTRIES``) with LRU eviction
    so a long-running process cannot grow it without bound. Each adapter
    instance owns its cache, so there is no cross-request shared state.
    """

    _CACHE_MAX_ENTRIES = 256

    def __init__(self, settings: Settings):
        self._settings = settings
        self._api_key = settings.coingecko_api_key
        self._cache: "OrderedDict[str, tuple[Any, datetime]]" = OrderedDict()

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._api_key:
            headers["x-cg-demo-api-key"] = self._api_key.get_secret_value()
        return headers

    def _build_url(self, path: str, params: dict[str, Any] | None = None) -> str:
        url = f"{COINGECKO_BASE_URL}{path}"
        if params:
            query = urllib.parse.urlencode(params, doseq=True)
            url = f"{url}?{query}"
        return url

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = self._build_url(path, params)
        return fetch_json_with_retry(url, headers=self._headers())

    def _cache_get(self, key: str, ttl_seconds: int = 60) -> Any | None:
        """TTL cache get with LRU ordering (hit moves the entry to the end)."""
        if key in self._cache:
            value, cached_at = self._cache[key]
            if (datetime.now() - cached_at).total_seconds() < ttl_seconds:
                self._cache.move_to_end(key)
                return value
            del self._cache[key]
        return None

    def _cache_set(self, key: str, value: Any) -> None:
        """TTL cache set; evict the least recently used entry when over capacity."""
        self._cache[key] = (value, datetime.now())
        self._cache.move_to_end(key)
        while len(self._cache) > self._CACHE_MAX_ENTRIES:
            self._cache.popitem(last=False)

    def fetch_coins_markets(
        self,
        vs_currency: str = "inr",
        order: str = "market_cap_desc",
        per_page: int = 100,
        page: int = 1,
        search: str | None = None,
    ) -> list[CoinGeckoCoin]:
        """Fetch coins from /coins/markets with optional search filter."""
        cache_key = f"markets:{vs_currency}:{order}:{per_page}:{page}:{search or ''}"
        cached = self._cache_get(cache_key, ttl_seconds=120)
        if cached is not None:
            return cached

        params = {
            "vs_currency": vs_currency,
            "order": order,
            "per_page": str(per_page),
            "page": str(page),
        }
        data = self._get_json("/coins/markets", params)

        coins = []
        for item in data:
            if (
                search
                and search.lower() not in item.get("id", "").lower()
                and search.lower() not in item.get("symbol", "").lower()
                and search.lower() not in item.get("name", "").lower()
            ):
                continue
            coins.append(
                CoinGeckoCoin(
                    id=item["id"],
                    symbol=item["symbol"].upper(),
                    name=item["name"],
                    image=item.get("image"),
                    market_cap=Decimal(str(item["market_cap"]))
                    if item.get("market_cap")
                    else None,
                    current_price=Decimal(str(item["current_price"]))
                    if item.get("current_price")
                    else None,
                    last_updated=datetime.fromisoformat(
                        item["last_updated"].replace("Z", "+00:00")
                    )
                    if item.get("last_updated")
                    else None,
                )
            )

        self._cache_set(cache_key, coins)
        return coins

    def fetch_coins_list(self) -> list[dict[str, str]]:
        """Fetch the full /coins/list (id, symbol, name) for id validation.

        The provider coin universe changes rarely, so the result is cached
        long-term (24h) and bounded by the adapter LRU cache. Used to validate
        an explicit provider_id before it is used in price resolution.
        """
        cache_key = "coins_list"
        cached = self._cache_get(cache_key, ttl_seconds=86400)
        if cached is not None:
            return cached
        data = self._get_json("/coins/list")
        if not isinstance(data, list):
            raise ProviderPayloadError("CoinGecko /coins/list did not return a list")
        self._cache_set(cache_key, data)
        return data

    def fetch_simple_price(
        self,
        ids: list[str],
        vs_currencies: list[str] = None,
    ) -> dict[str, dict[str, Decimal]]:
        """Fetch current prices from /simple/price (batched)."""
        if vs_currencies is None:
            vs_currencies = ["inr", "usd"]

        ids_str = ",".join(ids)
        vs_str = ",".join(vs_currencies)
        cache_key = f"simple_price:{ids_str}:{vs_str}"
        cached = self._cache_get(cache_key, ttl_seconds=30)
        if cached is not None:
            return cached

        params = {"ids": ids_str, "vs_currencies": vs_str}
        data = self._get_json("/simple/price", params)

        result = {}
        for coin_id, prices in data.items():
            result[coin_id] = {}
            for vs_curr, price in prices.items():
                result[coin_id][vs_curr] = Decimal(str(price))

        self._cache_set(cache_key, result)
        return result

    def fetch_history_price(
        self,
        coin_id: str,
        query_date: date,
        vs_currencies: list[str] = None,
    ) -> CoinGeckoHistoryPrice:
        """Fetch historical price from /coins/{id}/history for a specific date."""
        if vs_currencies is None:
            vs_currencies = ["inr", "usd"]

        coin_id = _validate_coin_id(coin_id)
        date_str = query_date.strftime("%d-%m-%Y")
        cache_key = f"history:{coin_id}:{date_str}:{','.join(vs_currencies)}"
        cached = self._cache_get(cache_key, ttl_seconds=3600)
        if cached is not None:
            return cached

        params = {"date": date_str, "localization": "false"}
        data = self._get_json(f"/coins/{coin_id}/history", params)

        price_inr = None
        price_usd = None
        market_data = data.get("market_data", {})
        current_price = market_data.get("current_price", {})
        if "inr" in current_price:
            price_inr = Decimal(str(current_price["inr"]))
        if "usd" in current_price:
            price_usd = Decimal(str(current_price["usd"]))

        result = CoinGeckoHistoryPrice(
            id=coin_id,
            date=query_date,
            price_inr=price_inr,
            price_usd=price_usd,
        )
        self._cache_set(cache_key, result)
        return result

    def fetch_market_chart(
        self,
        coin_id: str,
        vs_currency: str = "inr",
        days: str = "30",
    ) -> list[tuple[int, Decimal]]:
        """Fetch price history from /coins/{id}/market_chart."""
        coin_id = _validate_coin_id(coin_id)
        cache_key = f"chart:{coin_id}:{vs_currency}:{days}"
        cached = self._cache_get(cache_key, ttl_seconds=300)
        if cached is not None:
            return cached

        params = {"vs_currency": vs_currency, "days": days}
        data = self._get_json(f"/coins/{coin_id}/market_chart", params)

        prices = data.get("prices", [])
        result = [(int(ts), Decimal(str(price))) for ts, price in prices]
        self._cache_set(cache_key, result)
        return result

    def search_coins(self, query: str, limit: int = 10) -> list[CoinGeckoCoin]:
        """Search coins by name/symbol using /coins/markets with filtering.

        Limit-aware page sizing: fetch one page at a time (up to 2 pages, the
        previous worst case) and stop as soon as ``limit`` matches are found,
        instead of always fetching 200 coins. Results are not deduplicated
        across pages, mirroring the previous behavior.
        """
        if limit < 1:
            return []
        query_lower = query.lower()
        matches: list[CoinGeckoCoin] = []
        page = 1
        while len(matches) < limit and page <= 2:
            page_coins = self.fetch_coins_markets(page=page, per_page=100)
            if not page_coins:
                break
            matches.extend(
                c
                for c in page_coins
                if query_lower in c.id.lower()
                or query_lower in c.symbol.lower()
                or query_lower in c.name.lower()
            )
            page += 1
        return matches[:limit]

    def get_status(self) -> dict:
        """Check API availability via /ping."""
        try:
            self._get_json("/ping")
            return {
                "status": "available",
                "detail": "CoinGecko API reachable",
            }
        except Exception as e:
            return {
                "status": "error",
                "detail": str(e),
            }
