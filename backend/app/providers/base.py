"""Provider interfaces, capability descriptors and normalized DTOs."""

from __future__ import annotations

import json
import threading
import urllib.request
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

# Provider responses are bounded so a misbehaving/malicious endpoint cannot
# exhaust worker memory. All provider adapters read through these helpers.
MAX_PROVIDER_RESPONSE_BYTES = 5 * 1024 * 1024
_OPENER_LOCK = threading.Lock()
_SAFE_OPENER_INSTALLED = False

# Ingestion scopes supported by the provider layer.
SCOPES = frozenset(
    {
        "accounts",
        "transactions",
        "holdings",
        "prices",
        "nav",
        "fx",
        "corporate_actions",
        "all",
    }
)


class ProviderError(Exception):
    """Base typed provider error (message is safe to summarize)."""


class ProviderCredentialsError(ProviderError):
    pass


class ProviderPlanError(ProviderError):
    """The configured key's plan does not cover the requested endpoint."""


class ProviderRateLimitError(ProviderError):
    """The provider rate-limited the request (HTTP 429) after retries.

    ``retry_after_seconds`` is populated from the ``Retry-After`` or
    ``X-RateLimit-Reset`` response header when the provider advertises one,
    so callers can surface a ``Retry-After`` header to the client.
    """

    def __init__(self, message: str, *, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class ProviderTimeoutError(ProviderError):
    pass


class ProviderUnavailableError(ProviderError):
    pass


class ProviderPayloadError(ProviderError):
    """A provider response failed validation."""


class ProviderInputError(ProviderError):
    """A provider request parameter failed validation before network I/O."""


class ProviderItemError(ProviderError):
    """A single item in an otherwise valid provider batch failed."""

    def __init__(self, message: str, *, external_id: str | None = None) -> None:
        super().__init__(message)
        self.external_id = external_id


class RejectRedirectsHandler(urllib.request.HTTPRedirectHandler):
    """Block every redirect for fixed provider API endpoints.

    Provider adapters call only known, fixed hosts/paths; a redirect could send
    a request (and provider credentials) off-host. Return a sanitized error
    rather than following any Location header.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        raise ProviderUnavailableError("Provider redirect was rejected")


def _ensure_safe_urllib_opener() -> None:
    """Install a process-wide urllib opener that refuses redirects.

    ``urllib.request.urlopen`` resolves the installed opener dynamically, so
    adapters can keep calling ``urlopen`` (and remain mockable) while redirect
    handling is enforced for every provider request.
    """
    global _SAFE_OPENER_INSTALLED
    if _SAFE_OPENER_INSTALLED:
        return
    with _OPENER_LOCK:
        if _SAFE_OPENER_INSTALLED:
            return
        opener = urllib.request.build_opener(RejectRedirectsHandler())
        urllib.request.install_opener(opener)
        _SAFE_OPENER_INSTALLED = True


def open_provider_request(req: urllib.request.Request, *, timeout: float):
    """Open a provider request with redirects disabled."""
    _ensure_safe_urllib_opener()
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310


def read_bounded_response(
    resp,  # noqa: ANN001 - urllib response or test double
    *,
    provider: str,
    max_bytes: int = MAX_PROVIDER_RESPONSE_BYTES,
) -> bytes:
    """Read at most ``max_bytes`` from a response; reject oversized payloads."""
    try:
        body = resp.read(max_bytes + 1)
    except TypeError:
        # Lightweight test doubles may expose read() without a size argument.
        body = resp.read()
    if len(body) > max_bytes:
        raise ProviderPayloadError(
            f"{provider} response exceeded the maximum allowed size"
        )
    return body


def read_bounded_text(
    resp,  # noqa: ANN001
    *,
    provider: str,
    max_bytes: int = MAX_PROVIDER_RESPONSE_BYTES,
) -> str:
    return read_bounded_response(resp, provider=provider, max_bytes=max_bytes).decode(
        "utf-8", errors="replace"
    )


def read_bounded_json(
    resp,  # noqa: ANN001
    *,
    provider: str,
    max_bytes: int = MAX_PROVIDER_RESPONSE_BYTES,
) -> object:
    """Read bounded response text and parse JSON with exact decimal tokens."""
    text = read_bounded_text(resp, provider=provider, max_bytes=max_bytes)
    try:
        return json.loads(text, parse_float=str, parse_int=str)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ProviderPayloadError(f"{provider} returned a non-JSON response") from exc


@dataclass(frozen=True)
class ProviderCapabilities:
    code: str
    name: str
    markets: frozenset[str]
    feeds: frozenset[str]  # ledger, snapshot
    scopes: frozenset[str] = field(default_factory=lambda: SCOPES)
    freshness: str = "eod"
    official: bool = False
    development_only: bool = False


@dataclass(frozen=True)
class AccountContext:
    """Account information supplied to a portfolio source adapter."""

    account_id: uuid.UUID
    user_id: uuid.UUID
    external_account_ref: str
    account_type: str
    currency: str


@dataclass(frozen=True)
class InstrumentDTO:
    provider_code: str
    external_symbol: str
    asset_class: str
    name: str
    currency: str
    isin: str | None = None
    exchange: str | None = None
    ticker: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TransactionDTO:
    provider_code: str
    account_id: uuid.UUID
    user_id: uuid.UUID
    external_id: str
    instrument_symbol: str | None
    transaction_type: str
    trade_date: date
    quantity: Decimal | None
    unit_price: Decimal | None
    gross_amount: Decimal | None
    fees_amount: Decimal
    taxes_amount: Decimal
    net_amount: Decimal | None
    currency: str
    settlement_date: date | None = None


@dataclass(frozen=True)
class PositionSnapshotDTO:
    provider_code: str
    account_id: uuid.UUID
    user_id: uuid.UUID
    external_id: str
    instrument_symbol: str
    as_of: datetime
    quantity: Decimal
    reported_cost_basis: Decimal | None
    cost_basis_currency: str | None
    market_value: Decimal | None
    currency: str
    fetched_at: datetime


@dataclass(frozen=True)
class PriceDTO:
    provider_code: str
    instrument_symbol: str
    price_kind: str  # eod_close | nav | last
    value: Decimal
    currency: str
    as_of: datetime
    fetched_at: datetime
    source: str
    freshness: str  # live | delayed | eod
    provider_ref: str | None = None


@dataclass(frozen=True)
class FxRateDTO:
    provider_code: str
    base_currency: str
    quote_currency: str
    rate: Decimal
    as_of: date
    fetched_at: datetime
    source: str
    freshness: str  # live | delayed | eod
    provider_ref: str | None = None


class PortfolioSourceProvider(Protocol):
    capabilities: ProviderCapabilities

    def fetch_accounts(self) -> Iterable[AccountContext]: ...

    def fetch_instruments(self) -> Iterable[InstrumentDTO]: ...

    def fetch_transactions(
        self, accounts: Iterable[AccountContext]
    ) -> Iterable[TransactionDTO]: ...

    def fetch_position_snapshots(
        self, accounts: Iterable[AccountContext]
    ) -> Iterable[PositionSnapshotDTO]: ...


class MarketDataProvider(Protocol):
    capabilities: ProviderCapabilities

    def fetch_eod_prices(self) -> Iterable[PriceDTO]: ...


class NavProvider(Protocol):
    capabilities: ProviderCapabilities

    def fetch_navs(self) -> Iterable[PriceDTO]: ...


class FxRateProvider(Protocol):
    capabilities: ProviderCapabilities

    def fetch_rates(self) -> Iterable[FxRateDTO]: ...


import time
from urllib.error import HTTPError, URLError


def _parse_retry_after_seconds(headers) -> int | None:
    """Parse a retry-delay in seconds from provider response headers.

    Checks ``Retry-After`` then ``X-RateLimit-Reset``. Values are treated as
    seconds; HTTP-date forms are not parsed and safely yield ``None`` so callers
    degrade gracefully rather than guessing a wait time.
    """
    if headers is None:
        return None
    for name in ("Retry-After", "X-RateLimit-Reset"):
        raw = headers.get(name)
        if raw is None:
            continue
        try:
            return max(int(str(raw).strip()), 0)
        except (TypeError, ValueError):
            continue
    return None


def fetch_json_with_retry(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
    max_retries: int = 3,
    backoff_base: float = 1.0,
    provider: str = "provider",
) -> object:
    """Fetch JSON from a provider with retries, bounded response, and redirect blocking.

    Args:
        url: Full URL to fetch.
        headers: Optional request headers (e.g., API keys).
        timeout: Request timeout in seconds.
        max_retries: Maximum number of retries for transient failures (429, 5xx, network).
        backoff_base: Base backoff in seconds (exponential backoff: base * 2^attempt).
        provider: Provider name for error messages.

    Returns:
        Parsed JSON object (floats/ints as strings for Decimal conversion).

    Raises:
        ProviderRateLimitError: On 429 after retries exhausted.
        ProviderUnavailableError: On 5xx after retries exhausted or redirect blocked.
        ProviderPayloadError: On response size limit or non-JSON response.
        ProviderError: On other HTTP errors (4xx) or network failures after retries.
    """
    _ensure_safe_urllib_opener()

    attempt = 0
    while True:
        req = urllib.request.Request(url, headers=headers or {})
        try:
            resp = open_provider_request(req, timeout=timeout)
            return read_bounded_json(resp, provider=provider)
        except HTTPError as exc:
            status = exc.code
            if status == 429:
                if attempt >= max_retries:
                    retry_after = _parse_retry_after_seconds(exc.headers)
                    raise ProviderRateLimitError(
                        f"{provider} rate limited (429) after retries",
                        retry_after_seconds=retry_after,
                    ) from exc
            elif 500 <= status < 600:
                if attempt >= max_retries:
                    raise ProviderUnavailableError(
                        f"{provider} server error ({status}) after retries"
                    ) from exc
            elif 400 <= status < 500:
                # Client error (400, 401, 403, 404) - do not retry
                raise ProviderError(f"{provider} HTTP {status}: {exc.reason}") from exc
        except URLError as exc:
            if attempt >= max_retries:
                raise ProviderError(
                    f"{provider} network error after retries: {exc.reason}"
                ) from exc
        except ProviderPayloadError:
            raise  # Do not retry payload errors
        except ProviderUnavailableError:
            raise  # Do not retry redirect errors

        attempt += 1
        if attempt > max_retries:
            raise ProviderError(f"{provider} failed after {max_retries} retries")
        time.sleep(backoff_base * (2 ** (attempt - 1)))
