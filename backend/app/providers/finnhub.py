"""Finnhub US equity/ETF quote adapter (free API key via DWORTH_FINNHUB_API_KEY).

Never logs or leaks the API key. Freshness is labelled honestly based on the
quote timestamp age: <= 5 minutes -> 'live', <= 24 hours -> 'delayed', else 'eod'.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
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
    open_provider_request,
    read_bounded_json,
)

FINNHUB_PROVIDER = "finnhub"
FINNHUB_QUOTE_URL = "https://finnhub.io/api/v1/quote"

FINNHUB_CAPABILITIES = ProviderCapabilities(
    code=FINNHUB_PROVIDER,
    name="Finnhub US Stock & ETF Quotes",
    markets=frozenset({"US"}),
    feeds=frozenset({"prices"}),
    scopes=frozenset({"prices"}),
    freshness="delayed",
    official=True,
    development_only=False,
)


def parse_finnhub_quote(
    symbol: str,
    payload: dict[str, object],
    *,
    fetched_at: datetime | None = None,
) -> PriceDTO:
    fetched = fetched_at or datetime.now(timezone.utc)
    raw_current = payload.get("c")
    raw_ts = payload.get("t")
    if raw_current is None or raw_ts is None:
        raise ProviderPayloadError(
            f"Finnhub quote missing price or timestamp for {symbol}"
        )
    try:
        value = Decimal(str(raw_current))
        ts_int = int(str(raw_ts))
    except (InvalidOperation, ValueError) as exc:
        raise ProviderPayloadError(
            f"Finnhub quote has invalid numeric values for {symbol}"
        ) from exc
    if value <= Decimal("0") or ts_int <= 0:
        raise ProviderPayloadError(f"Finnhub returned empty/zero quote for {symbol}")
    as_of = datetime.fromtimestamp(ts_int, tz=timezone.utc)
    age_seconds = max(0, int((fetched - as_of).total_seconds()))
    if age_seconds <= 300:
        freshness = "live"
    elif age_seconds <= 86400:
        freshness = "delayed"
    else:
        freshness = "eod"
    return PriceDTO(
        provider_code=FINNHUB_PROVIDER,
        instrument_symbol=symbol.upper(),
        price_kind="last" if freshness == "live" else "eod_close",
        value=value,
        currency="USD",
        as_of=as_of,
        fetched_at=fetched,
        source=FINNHUB_PROVIDER,
        freshness=freshness,
        provider_ref=f"{FINNHUB_PROVIDER}:{symbol.upper()}:{ts_int}",
    )


class FinnhubAdapter:
    capabilities = FINNHUB_CAPABILITIES

    def __init__(self, settings: Settings, *, timeout_seconds: float = 10.0) -> None:
        if (
            not settings.finnhub_api_key
            or not settings.finnhub_api_key.get_secret_value().strip()
        ):
            raise ProviderCredentialsError("DWORTH_FINNHUB_API_KEY is not configured")
        self._api_key = settings.finnhub_api_key.get_secret_value().strip()
        self._timeout = timeout_seconds

    def fetch_quote(self, symbol: str) -> PriceDTO:
        query = urllib.parse.urlencode(
            {"symbol": symbol.upper(), "token": self._api_key}
        )
        req = urllib.request.Request(
            f"{FINNHUB_QUOTE_URL}?{query}",
            headers={"User-Agent": "D-worth/0.1 (personal portfolio tracker)"},
        )
        try:
            with open_provider_request(req, timeout=self._timeout) as resp:
                payload = read_bounded_json(resp, provider="Finnhub")
        except urllib.error.HTTPError as exc:
            if exc.code == 401 or exc.code == 403:
                raise ProviderCredentialsError(
                    "Finnhub rejected the configured API key"
                ) from exc
            if exc.code == 429:
                raise ProviderRateLimitError(
                    "Finnhub free-tier rate limit reached"
                ) from exc
            raise ProviderUnavailableError("Finnhub returned an HTTP error") from exc
        except TimeoutError as exc:
            raise ProviderTimeoutError("Finnhub request timed out") from exc
        except urllib.error.URLError as exc:
            raise ProviderUnavailableError("Finnhub endpoint is unavailable") from exc
        if not isinstance(payload, dict):
            raise ProviderPayloadError("Finnhub response must be a JSON object")
        return parse_finnhub_quote(symbol, payload)
