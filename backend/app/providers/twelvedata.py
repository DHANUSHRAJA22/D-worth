"""Twelve Data quote adapter (free API key via DWORTH_TWELVEDATA_API_KEY).

Free-tier Twelve Data covers US symbols only (D-024: NSE/BSE requires paid
plans, so Indian data is served by TejHQ). Never logs the API key.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from app.core.config import Settings
from app.providers.base import (
    PriceDTO,
    ProviderCapabilities,
    ProviderCredentialsError,
    ProviderPayloadError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    _parse_retry_after_seconds,
    open_provider_request,
    read_bounded_json,
)

TWELVEDATA_PROVIDER = "twelvedata"
TWELVEDATA_QUOTE_URL = "https://api.twelvedata.com/quote"
TWELVEDATA_SYMBOL_SEARCH_URL = "https://api.twelvedata.com/symbol_search"
TWELVEDATA_TIME_SERIES_URL = "https://api.twelvedata.com/time_series"

# US exchanges/types accepted for market search (D-023 US stack).
US_SEARCH_EXCHANGES = frozenset({"NASDAQ", "NYSE", "AMEX", "ARCA", "BATS"})
US_SEARCH_INSTRUMENT_TYPES = frozenset({"Common Stock", "ETF"})


@dataclass(frozen=True)
class TwelveDataSymbolHit:
    """One symbol_search match, filtered to US-listed stocks/ETFs."""

    symbol: str
    name: str
    exchange: str
    instrument_type: str
    country: str
    currency: str


@dataclass(frozen=True)
class TwelveDataDailyRow:
    """One daily bar from time_series (exact Decimal close)."""

    date: date
    close: Decimal


TWELVEDATA_CAPABILITIES = ProviderCapabilities(
    code=TWELVEDATA_PROVIDER,
    name="Twelve Data EOD/Delayed Quotes",
    markets=frozenset({"US"}),
    feeds=frozenset({"prices"}),
    scopes=frozenset({"prices"}),
    freshness="delayed",
    official=True,
    development_only=False,
)


def parse_twelvedata_quote(
    symbol: str,
    payload: dict[str, object],
    *,
    default_currency: str = "INR",
    fetched_at: datetime | None = None,
) -> PriceDTO:
    fetched = fetched_at or datetime.now(timezone.utc)
    if payload.get("status") == "error":
        raise ProviderPayloadError(f"Twelve Data returned an error for {symbol}")
    raw_close = payload.get("close")
    raw_ts = payload.get("timestamp")
    raw_currency = payload.get("currency")
    if raw_close is None:
        raise ProviderPayloadError(
            f"Twelve Data quote missing close price for {symbol}"
        )
    try:
        value = Decimal(str(raw_close))
    except InvalidOperation as exc:
        raise ProviderPayloadError(
            f"Twelve Data close price is invalid for {symbol}"
        ) from exc
    if value <= Decimal("0"):
        raise ProviderPayloadError(
            f"Twelve Data returned zero/negative price for {symbol}"
        )

    currency = str(raw_currency).upper() if raw_currency else default_currency.upper()
    as_of = fetched
    if raw_ts is not None:
        try:
            as_of = datetime.fromtimestamp(int(str(raw_ts)), tz=timezone.utc)
        except ValueError:
            pass
    age_seconds = max(0, int((fetched - as_of).total_seconds()))
    if age_seconds <= 300:
        freshness = "live"
    elif age_seconds <= 86400:
        freshness = "delayed"
    else:
        freshness = "eod"
    return PriceDTO(
        provider_code=TWELVEDATA_PROVIDER,
        instrument_symbol=symbol.upper(),
        price_kind="last" if freshness == "live" else "eod_close",
        value=value,
        currency=currency,
        as_of=as_of,
        fetched_at=fetched,
        source=TWELVEDATA_PROVIDER,
        freshness=freshness,
        provider_ref=f"{TWELVEDATA_PROVIDER}:{symbol.upper()}:{int(as_of.timestamp())}",
    )


def parse_twelvedata_symbol_search(
    payload: object, *, us_only: bool = True
) -> list[TwelveDataSymbolHit]:
    """Parse a symbol_search response into US-listed stock/ETF hits.

    Filtering (D-023 US stack): country "United States", currency USD,
    exchange in NASDAQ/NYSE/AMEX/ARCA/BATS, instrument type Common Stock/ETF.
    """
    if not isinstance(payload, dict):
        raise ProviderPayloadError("Twelve Data symbol_search must be a JSON object")
    if payload.get("status") == "error":
        raise ProviderPayloadError("Twelve Data symbol_search returned an error")
    data = payload.get("data")
    if data is None:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ProviderPayloadError("Twelve Data symbol_search data must be a list")
    hits: list[TwelveDataSymbolHit] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            continue
        country = str(row.get("country") or "")
        currency = str(row.get("currency") or "").upper()
        exchange = str(row.get("exchange") or "").upper()
        instrument_type = str(row.get("instrument_type") or "")
        if us_only:
            if country != "United States" or currency != "USD":
                continue
            if exchange not in US_SEARCH_EXCHANGES:
                continue
            if instrument_type not in US_SEARCH_INSTRUMENT_TYPES:
                continue
        name = str(row.get("instrument_name") or "").strip() or symbol.strip().upper()
        hits.append(
            TwelveDataSymbolHit(
                symbol=symbol.strip().upper(),
                name=name,
                exchange=exchange,
                instrument_type=instrument_type,
                country=country,
                currency=currency,
            )
        )
    return hits


def parse_twelvedata_time_series(
    payload: object, *, symbol: str
) -> list[TwelveDataDailyRow]:
    """Parse a time_series (daily) response into exact Decimal rows."""
    if not isinstance(payload, dict):
        raise ProviderPayloadError("Twelve Data time_series must be a JSON object")
    if payload.get("status") == "error":
        raise ProviderPayloadError(
            f"Twelve Data time_series returned an error for {symbol}"
        )
    values = payload.get("values")
    if not isinstance(values, list):
        raise ProviderPayloadError("Twelve Data time_series is missing values")
    rows: list[TwelveDataDailyRow] = []
    for row in values:
        if not isinstance(row, dict):
            continue
        raw_date = row.get("datetime")
        raw_close = row.get("close")
        if not isinstance(raw_date, str) or raw_close is None:
            continue
        try:
            row_date = date.fromisoformat(raw_date[:10])
            close = Decimal(str(raw_close))
        except (ValueError, InvalidOperation):
            continue
        if close <= Decimal("0"):
            continue
        rows.append(TwelveDataDailyRow(date=row_date, close=close))
    rows.sort(key=lambda item: item.date)
    return rows


class TwelveDataAdapter:
    capabilities = TWELVEDATA_CAPABILITIES

    def __init__(self, settings: Settings, *, timeout_seconds: float = 10.0) -> None:
        if (
            not settings.twelvedata_api_key
            or not settings.twelvedata_api_key.get_secret_value().strip()
        ):
            raise ProviderCredentialsError(
                "DWORTH_TWELVEDATA_API_KEY is not configured"
            )
        self._api_key = settings.twelvedata_api_key.get_secret_value().strip()
        self._timeout = timeout_seconds

    def _get_json(self, url: str, params: dict[str, str]) -> object:
        query = urllib.parse.urlencode({**params, "apikey": self._api_key})
        req = urllib.request.Request(
            f"{url}?{query}",
            headers={"User-Agent": "D-worth/0.1 (personal portfolio tracker)"},
        )
        try:
            with open_provider_request(req, timeout=self._timeout) as resp:
                payload = read_bounded_json(resp, provider="Twelve Data")
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise ProviderCredentialsError(
                    "Twelve Data rejected the configured API key"
                ) from exc
            if exc.code == 429:
                raise ProviderRateLimitError(
                    "Twelve Data free-tier rate limit reached",
                    retry_after_seconds=_parse_retry_after_seconds(exc.headers),
                ) from exc
            raise ProviderUnavailableError(
                "Twelve Data returned an HTTP error"
            ) from exc
        except TimeoutError as exc:
            raise ProviderTimeoutError("Twelve Data request timed out") from exc
        except urllib.error.URLError as exc:
            raise ProviderUnavailableError(
                "Twelve Data endpoint is unavailable"
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderPayloadError("Twelve Data response must be a JSON object")
        return payload

    def fetch_quote(self, symbol: str, *, default_currency: str = "INR") -> PriceDTO:
        payload = self._get_json(TWELVEDATA_QUOTE_URL, {"symbol": symbol})
        return parse_twelvedata_quote(
            symbol, payload, default_currency=default_currency
        )

    def search_symbols(
        self, query: str, *, outputsize: int = 30
    ) -> list[TwelveDataSymbolHit]:
        payload = self._get_json(
            TWELVEDATA_SYMBOL_SEARCH_URL,
            {"symbol": query, "outputsize": str(outputsize)},
        )
        return parse_twelvedata_symbol_search(payload)

    def fetch_daily_history(
        self, symbol: str, from_date: date, to_date: date
    ) -> list[TwelveDataDailyRow]:
        payload = self._get_json(
            TWELVEDATA_TIME_SERIES_URL,
            {
                "symbol": symbol,
                "interval": "1day",
                "start_date": from_date.isoformat(),
                "end_date": to_date.isoformat(),
            },
        )
        return parse_twelvedata_time_series(payload, symbol=symbol)
