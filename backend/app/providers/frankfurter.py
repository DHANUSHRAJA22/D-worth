"""Frankfurter / ECB daily FX reference rate adapter (free, keyless, EOD).

Source: https://api.frankfurter.app/latest?from=USD&to=INR
"""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Iterable
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from app.providers.base import (
    FxRateDTO,
    ProviderCapabilities,
    ProviderPayloadError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    open_provider_request,
    read_bounded_json,
)

FRANKFURTER_PROVIDER = "frankfurter_ecb"
FRANKFURTER_BASE_URL = "https://api.frankfurter.dev/v1"

FRANKFURTER_CAPABILITIES = ProviderCapabilities(
    code=FRANKFURTER_PROVIDER,
    name="Frankfurter / ECB Daily FX Reference Rates",
    markets=frozenset({"FX"}),
    feeds=frozenset({"fx"}),
    scopes=frozenset({"fx"}),
    freshness="eod",
    official=True,
    development_only=False,
)


def parse_frankfurter_payload(
    payload: dict[str, object],
    *,
    base_currency: str = "USD",
    quote_currency: str = "INR",
    fetched_at: datetime | None = None,
) -> FxRateDTO:
    """Parse a Frankfurter JSON response into an exact Decimal FxRateDTO."""
    fetched = fetched_at or datetime.now(timezone.utc)
    raw_date = payload.get("date")
    rates = payload.get("rates")
    if not isinstance(raw_date, str) or not isinstance(rates, dict):
        raise ProviderPayloadError("Frankfurter FX payload is missing date or rates")
    try:
        as_of = date.fromisoformat(raw_date)
    except ValueError as exc:
        raise ProviderPayloadError("Frankfurter FX payload has invalid date") from exc
    raw_rate = rates.get(quote_currency)
    if raw_rate is None:
        raise ProviderPayloadError(
            f"Frankfurter FX payload missing rate for {quote_currency}"
        )
    try:
        # Parse via str to avoid binary float contamination from json.loads.
        rate_dec = Decimal(str(raw_rate))
    except InvalidOperation as exc:
        raise ProviderPayloadError(
            "Frankfurter FX rate is not a valid decimal"
        ) from exc
    if rate_dec <= Decimal("0"):
        raise ProviderPayloadError("Frankfurter FX rate must be positive")
    return FxRateDTO(
        provider_code=FRANKFURTER_PROVIDER,
        base_currency=base_currency.upper(),
        quote_currency=quote_currency.upper(),
        rate=rate_dec,
        as_of=as_of,
        fetched_at=fetched,
        source=FRANKFURTER_PROVIDER,
        freshness="eod",
        provider_ref=f"{FRANKFURTER_PROVIDER}:fx:{base_currency.upper()}:{quote_currency.upper()}:{as_of.isoformat()}",
    )


class FrankfurterFxAdapter:
    capabilities = FRANKFURTER_CAPABILITIES

    def __init__(self, *, timeout_seconds: float = 10.0) -> None:
        self._timeout = timeout_seconds

    def fetch_rates(
        self,
        *,
        base_currency: str = "USD",
        quote_currency: str = "INR",
        as_of_date: date | None = None,
    ) -> Iterable[FxRateDTO]:
        path = as_of_date.isoformat() if as_of_date else "latest"
        url = f"{FRANKFURTER_BASE_URL}/{path}?from={base_currency.upper()}&to={quote_currency.upper()}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "D-worth/0.1 (personal portfolio tracker)"},
        )
        try:
            with open_provider_request(req, timeout=self._timeout) as resp:
                # Parse floats as Decimal strings to avoid binary float drift.
                payload = read_bounded_json(resp, provider="Frankfurter FX")
        except TimeoutError as exc:
            raise ProviderTimeoutError("Frankfurter FX request timed out") from exc
        except urllib.error.URLError as exc:
            raise ProviderUnavailableError(
                "Frankfurter FX endpoint is unavailable"
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderPayloadError("Frankfurter FX response must be a JSON object")
        return [
            parse_frankfurter_payload(
                payload,
                base_currency=base_currency,
                quote_currency=quote_currency,
            )
        ]

    def fetch_rate_range(
        self,
        *,
        base_currency: str = "USD",
        quote_currency: str = "INR",
        from_date: date,
        to_date: date,
    ) -> list[FxRateDTO]:
        """Daily ECB reference rates over a bounded window (range endpoint).

        Response shape: {"rates": {"2026-12-01": {"INR": 92.5}, ...}}.
        Each day becomes one FxRateDTO with exact Decimal rate and EOD
        freshness; the range is capped to protect the free endpoint.
        """
        if (to_date - from_date).days > 366:
            raise ProviderPayloadError(
                "Frankfurter FX range exceeds the supported window"
            )
        path = f"{from_date.isoformat()}..{to_date.isoformat()}"
        url = (
            f"{FRANKFURTER_BASE_URL}/{path}"
            f"?from={base_currency.upper()}&to={quote_currency.upper()}"
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "D-worth/0.1 (personal portfolio tracker)"},
        )
        try:
            with open_provider_request(req, timeout=self._timeout) as resp:
                payload = read_bounded_json(resp, provider="Frankfurter FX")
        except TimeoutError as exc:
            raise ProviderTimeoutError("Frankfurter FX request timed out") from exc
        except urllib.error.URLError as exc:
            raise ProviderUnavailableError(
                "Frankfurter FX endpoint is unavailable"
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderPayloadError("Frankfurter FX response must be a JSON object")
        rates = payload.get("rates")
        if not isinstance(rates, dict):
            raise ProviderPayloadError("Frankfurter FX range is missing rates")
        quote = quote_currency.upper()
        results: list[FxRateDTO] = []
        for raw_day, day_rates in rates.items():
            if not isinstance(raw_day, str) or not isinstance(day_rates, dict):
                continue
            try:
                day = date.fromisoformat(raw_day)
            except ValueError:
                continue
            day_payload = {"date": raw_day, "rates": day_rates}
            results.append(
                parse_frankfurter_payload(
                    day_payload,
                    base_currency=base_currency,
                    quote_currency=quote,
                )
            )
        results.sort(key=lambda item: item.as_of)
        return results
