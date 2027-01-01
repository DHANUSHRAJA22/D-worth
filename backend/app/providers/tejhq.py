"""TejHQ Indian EOD market-data adapter (NSE/BSE; D-023 free stack).

Official NSE/BSE bhavcopy-derived end-of-day data. The core endpoints
(``/v1/status``, ``/v1/snapshot/{exchange}``, ``/v1/ohlcv/{exchange}/{symbol}``)
work keyless; a free key (``DWORTH_TEJHQ_API_KEY``) raises the quota. Paid
endpoints are never called by this adapter.

All numeric values are parsed through ``Decimal(str(...))`` with
``json.loads(parse_float=str, parse_int=str)`` so binary floats never enter
financial paths. TejHQ data is EOD only: prices are labelled
``price_kind=eod_close``, ``freshness=eod``, ``source=tejhq`` and ``as_of``
is 10:00 UTC on the trading date (15:30 IST close).
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation

from app.core.config import Settings
from app.core.market_symbols import (
    is_valid_indian_symbol,
    normalize_indian_exchange,
    normalize_indian_symbol,
)
from app.providers.base import (
    ProviderCapabilities,
    ProviderCredentialsError,
    ProviderInputError,
    ProviderPayloadError,
    ProviderPlanError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    _parse_retry_after_seconds,
    open_provider_request,
    read_bounded_json,
)

TEJHQ_PROVIDER = "tejhq"
TEJHQ_SOURCE = "tejhq"
TEJHQ_BASE_URL = "https://api.tejhq.dev"
TEJHQ_USER_AGENT = "D-worth/0.1 (personal portfolio tracker)"

# EOD convention: NSE/BSE close 15:30 IST == 10:00 UTC on the trading date.
TEJHQ_EOD_TIME = time(10, 0)

TEJHQ_CAPABILITIES = ProviderCapabilities(
    code=TEJHQ_PROVIDER,
    name="TejHQ Indian EOD Equity Prices (NSE/BSE)",
    markets=frozenset({"IN"}),
    feeds=frozenset({"prices"}),
    scopes=frozenset({"prices"}),
    freshness="eod",
    official=False,
    development_only=False,
)


@dataclass(frozen=True)
class TejHQStatus:
    """Freshness signal from ``/v1/status``."""

    trading_date: date
    stage: str | None
    prices_published_at: datetime | None
    generated_at: datetime | None


@dataclass(frozen=True)
class TejHQSymbol:
    """One symbol row of a full-market snapshot (``/v1/snapshot/{exchange}``)."""

    symbol: str
    series: str | None
    isin: str | None
    name: str | None
    close: Decimal
    prev_close: Decimal | None


@dataclass(frozen=True)
class TejHQOhlcvRow:
    """One daily OHLCV row (``/v1/ohlcv/{exchange}/{symbol}``)."""

    date: date
    close: Decimal
    prev_close: Decimal | None


def _decimal_or_none(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return dec if dec.is_finite() else None


def _parse_iso_date(value: object) -> date:
    if not isinstance(value, str):
        raise ProviderPayloadError("TejHQ payload has a non-string date")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ProviderPayloadError("TejHQ payload has an invalid date") from exc


def _parse_iso_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_tejhq_status(payload: object) -> TejHQStatus:
    """Parse ``/v1/status``; ``trading_date`` is the honest freshness signal."""
    if not isinstance(payload, dict):
        raise ProviderPayloadError("TejHQ status response must be a JSON object")
    trading_date = _parse_iso_date(payload.get("trading_date"))
    stage = payload.get("stage")
    return TejHQStatus(
        trading_date=trading_date,
        stage=stage if isinstance(stage, str) else None,
        prices_published_at=_parse_iso_datetime(payload.get("prices_published_at")),
        generated_at=_parse_iso_datetime(payload.get("generated_at")),
    )


def parse_tejhq_snapshot(payload: object, *, exchange: str) -> list[TejHQSymbol]:
    """Parse a full-market snapshot envelope into Decimal-exact symbol rows.

    Rows without a positive close (suspended/halted symbols) are skipped:
    a missing close is never fabricated as zero.
    """
    if not isinstance(payload, dict):
        raise ProviderPayloadError("TejHQ snapshot response must be a JSON object")
    data = payload.get("data")
    if not isinstance(data, list):
        raise ProviderPayloadError("TejHQ snapshot response is missing data rows")
    results: list[TejHQSymbol] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            continue
        close = _decimal_or_none(row.get("close"))
        if close is None or close <= Decimal("0"):
            continue
        isin = row.get("isin")
        name = row.get("name")
        series = row.get("series")
        results.append(
            TejHQSymbol(
                symbol=symbol.strip().upper(),
                series=series.strip()
                if isinstance(series, str) and series.strip()
                else None,
                isin=isin.strip() if isinstance(isin, str) and isin.strip() else None,
                name=name.strip() if isinstance(name, str) and name.strip() else None,
                close=close,
                prev_close=_decimal_or_none(row.get("prev_close")),
            )
        )
    return results


def parse_tejhq_ohlcv(payload: object, *, symbol: str) -> list[TejHQOhlcvRow]:
    """Parse OHLCV rows; each row keeps its exact Decimal close."""
    if not isinstance(payload, dict):
        raise ProviderPayloadError("TejHQ OHLCV response must be a JSON object")
    data = payload.get("data")
    if not isinstance(data, list):
        raise ProviderPayloadError("TejHQ OHLCV response is missing data rows")
    results: list[TejHQOhlcvRow] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        row_date = _parse_iso_date(row.get("date"))
        close = _decimal_or_none(row.get("close"))
        if close is None or close <= Decimal("0"):
            continue
        results.append(
            TejHQOhlcvRow(
                date=row_date,
                close=close,
                prev_close=_decimal_or_none(row.get("prev_close")),
            )
        )
    results.sort(key=lambda item: item.date)
    return results


def tejhq_eod_as_of(trading_date: date) -> datetime:
    """EOD ``as_of`` for a trading date: 10:00 UTC (15:30 IST close)."""
    return datetime.combine(trading_date, TEJHQ_EOD_TIME, tzinfo=timezone.utc)


class TejHQAdapter:
    """Keyless-first TejHQ client. Never logs or leaks the API key."""

    capabilities = TEJHQ_CAPABILITIES

    def __init__(
        self,
        settings: Settings,
        *,
        timeout_seconds: float = 15.0,
        base_url: str = TEJHQ_BASE_URL,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        key = settings.tejhq_api_key
        self._api_key = key.get_secret_value().strip() if key else ""

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    # -- transport -----------------------------------------------------------

    def _get_json(self, path: str, params: dict[str, str] | None = None) -> object:
        query = ""
        if params:
            query = "?" + urllib.parse.urlencode(params)
        url = f"{self._base_url}{path}{query}"
        headers = {"User-Agent": TEJHQ_USER_AGENT, "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with open_provider_request(req, timeout=self._timeout) as resp:
                return read_bounded_json(resp, provider="TejHQ")
        except urllib.error.HTTPError as exc:
            raise self._http_error(exc) from exc
        except TimeoutError as exc:
            raise ProviderTimeoutError("TejHQ request timed out") from exc
        except urllib.error.URLError as exc:
            raise ProviderUnavailableError("TejHQ endpoint is unavailable") from exc

    @staticmethod
    def _http_error(exc: urllib.error.HTTPError) -> Exception:
        if exc.code in (401, 403):
            return ProviderCredentialsError("TejHQ rejected the configured API key")
        if exc.code == 402:
            return ProviderPlanError(
                "TejHQ plan restriction: this endpoint needs a higher plan"
            )
        if exc.code == 429:
            return ProviderRateLimitError(
                "TejHQ rate limit reached",
                retry_after_seconds=_parse_retry_after_seconds(exc.headers),
            )
        return ProviderUnavailableError("TejHQ returned an HTTP error")

    # -- endpoints -----------------------------------------------------------

    def fetch_status(self) -> TejHQStatus:
        """Pipeline freshness; ``trading_date`` answers "what is current"."""
        return parse_tejhq_status(self._get_json("/v1/status"))

    @staticmethod
    def _require_exchange(exchange: str) -> str:
        normalized = normalize_indian_exchange(exchange)
        if normalized is None:
            raise ProviderInputError("TejHQ exchange must be NSE or BSE")
        return normalized

    @staticmethod
    def _require_symbol(symbol: str) -> str:
        normalized = normalize_indian_symbol(symbol)
        if normalized is None:
            raise ProviderInputError("TejHQ symbol is invalid")
        return normalized

    def fetch_snapshot(self, exchange: str, trading_date: date) -> list[TejHQSymbol]:
        """Every symbol's bhavcopy line for one trading date on one exchange."""
        normalized_exchange = self._require_exchange(exchange)
        segment = urllib.parse.quote(normalized_exchange.lower(), safe="")
        payload = self._get_json(
            f"/v1/snapshot/{segment}", {"date": trading_date.isoformat()}
        )
        return parse_tejhq_snapshot(payload, exchange=normalized_exchange)

    def fetch_ohlcv(
        self, exchange: str, symbol: str, from_date: date, to_date: date
    ) -> list[TejHQOhlcvRow]:
        """Daily OHLCV for one symbol across a date range (ascending)."""
        rows, _meta = self.fetch_ohlcv_with_meta(exchange, symbol, from_date, to_date)
        return rows

    def fetch_ohlcv_with_meta(
        self, exchange: str, symbol: str, from_date: date, to_date: date
    ) -> tuple[list[TejHQOhlcvRow], dict[str, object]]:
        """OHLCV rows plus the response ``meta`` (symbol rename tracking).

        When a company renames its symbol, TejHQ follows the history and
        ``meta.symbol`` is the current symbol while ``meta.requested_symbol``
        is the former one that was asked for.
        """
        normalized_exchange = self._require_exchange(exchange)
        normalized_symbol = self._require_symbol(symbol)
        exchange_segment = urllib.parse.quote(normalized_exchange.lower(), safe="")
        symbol_segment = urllib.parse.quote(normalized_symbol, safe="")
        payload = self._get_json(
            f"/v1/ohlcv/{exchange_segment}/{symbol_segment}",
            {"from": from_date.isoformat(), "to": to_date.isoformat()},
        )
        rows = parse_tejhq_ohlcv(payload, symbol=normalized_symbol)
        meta: dict[str, object] = {}
        if isinstance(payload, dict):
            raw_meta = payload.get("meta")
            if isinstance(raw_meta, dict):
                meta = raw_meta
        return rows, meta

    def resolve_symbol_meta(
        self, meta: dict[str, object], requested_symbol: str
    ) -> tuple[str, str | None]:
        """Map a requested symbol to TejHQ's current symbol after a rename.

        Returns ``(effective_symbol, former_symbol)``. TejHQ follows symbol
        history, so requesting a former symbol (for example SETFGOLD) returns
        rows with ``meta.symbol`` set to the current symbol (SBIGOLD) and
        ``meta.requested_symbol`` set to the requested one. Only a well-formed
        symbol is accepted from the untrusted payload; anything else keeps the
        requested symbol and reports no rename.
        """
        requested = requested_symbol.strip().upper()
        current = meta.get("symbol")
        if not isinstance(current, str) or not current.strip():
            return requested, None
        current = current.strip().upper()
        if current == requested:
            return current, None
        if not is_valid_indian_symbol(current):
            return requested, None
        meta_requested = meta.get("requested_symbol")
        if (
            isinstance(meta_requested, str)
            and meta_requested.strip().upper() != requested
        ):
            return requested, None
        return current, requested

    def former_symbol_from_meta(
        self, meta: dict[str, object], requested_symbol: str
    ) -> str | None:
        """Return the requested former symbol when the series was renamed."""
        _effective, former = self.resolve_symbol_meta(meta, requested_symbol)
        return former

    def fetch_last_close_on_or_before(
        self, exchange: str, symbol: str, as_of_date: date, *, window_days: int = 14
    ) -> TejHQOhlcvRow | None:
        """Last EOD close with ``date <= as_of_date`` (holidays/weekends fall
        back to the prior trading date naturally). ``None`` when the provider
        has no row in the window — callers must surface this, never substitute.
        """
        from_date = as_of_date - timedelta(days=window_days)
        rows = self.fetch_ohlcv(exchange, symbol, from_date, as_of_date)
        for row in reversed(rows):
            if row.date <= as_of_date:
                return row
        return None
