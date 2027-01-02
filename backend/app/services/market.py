"""Market-data services (D-023 free stack).

Covers instrument search, unit-price preview, holdings quick-add, held-price
refresh and provider status for:

- Indian NSE/BSE EOD equities + gold ETFs via TejHQ (keyless fallback),
- Indian mutual funds via the official AMFI NAV publication,
- US stocks/ETFs via Twelve Data (search/history) and Finnhub (quotes),
- USD/INR reference FX via Frankfurter / ECB.

Integrity rules honored here:

- Every numeric value stays ``Decimal`` end to end (providers parse JSON with
  ``parse_float=str`` / ``parse_int=str`` and convert via ``Decimal(str(...))``).
- Prices carry source/as_of/freshness; EOD values are never labelled live and
  missing data is never fabricated (an empty provider result is an explicit
  ``price_unavailable`` error or a warning, never a zero).
- Provider caches (TejHQ snapshots, AMFI scheme rows, US symbol search) are
  process-local and refreshed only when stale, to protect free-tier quotas.
- API keys are read from settings, never logged and never included in any
  response payload.
"""

from __future__ import annotations

import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from threading import Lock

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.decimals import PrecisionError, quantize_for_storage, validate_numeric
from app.core.errors import AppError
from app.core.market_symbols import normalize_indian_exchange, normalize_indian_symbol
from app.models.audit import AuditLog
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.market import FxRate, MarketInstrument, Price
from app.models.portfolio import Account, Instrument, InstrumentProviderRef, Portfolio
from app.providers import market_registry
from app.providers.coingecko import COINGECKO_PROVIDER
from app.providers.amfi import AMFI_PROVIDER
from app.providers.base import ProviderError, ProviderRateLimitError
from app.providers.finnhub import FINNHUB_PROVIDER, FinnhubAdapter
from app.providers.frankfurter import FRANKFURTER_PROVIDER
from app.providers.tejhq import (
    TEJHQ_PROVIDER,
    TejHQAdapter,
    TejHQSymbol,
    tejhq_eod_as_of,
)
from app.providers.twelvedata import TWELVEDATA_PROVIDER
from app.schemas.market import (
    HoldingRefreshFailureOut,
    MarketCandidateOut,
    MarketCatalogStatusOut,
    MarketProviderStatusOut,
    MarketRefreshOut,
    MarketStatusOut,
    PricePreviewOut,
    PricePreviewRequest,
    QuickAddOut,
    QuickAddRequest,
)
from app.schemas.portfolio import AccountOut, InstrumentOut, PortfolioOut
from app.schemas.transactions import TransactionOut
from app.services.audit import write_audit
from app.services.observability import safe_error_summary

# --- process-local provider caches (protect free-tier quotas) ----------------

_TEJHQ_STATUS_TTL_SECONDS = 300
_AMFI_CACHE_TTL_SECONDS = 6 * 3600
_US_SEARCH_TTL_SECONDS = 600
_US_SEARCH_CACHE_MAX_ENTRIES = 128
_MAX_REFRESH_INSTRUMENTS = 50
_PREVIEW_WINDOW_DAYS = 14
_BACKFILL_WINDOW_DAYS = 365
_US_EOD_TIME = time(21, 0)  # US equity close convention (16:00 ET ~ 20/21 UTC)
_AMFI_EOD_TIME = time(18, 0)  # AMFI publishes daily EOD NAVs (23:30 IST)

_cache_lock = Lock()
_refresh_lock_guard = Lock()
_refresh_locks_by_user: dict[uuid.UUID, Lock] = {}
_tejhq_status_cache: tuple[datetime, object] | None = None
_tejhq_snapshot_cache: dict[str, dict[str, list[TejHQSymbol]]] | None = None
_amfi_cache: tuple[datetime, list] | None = None
_us_search_cache: "OrderedDict[str, tuple[datetime, list]]" = OrderedDict()


def reset_market_caches() -> None:
    """Clear process-local provider caches (used by tests and app startup)."""
    global _tejhq_status_cache, _tejhq_snapshot_cache, _amfi_cache, _us_search_cache
    with _cache_lock:
        _tejhq_status_cache = None
        _tejhq_snapshot_cache = None
        _amfi_cache = None
        _us_search_cache = OrderedDict()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _retry_after_headers(exc: ProviderError) -> dict[str, str] | None:
    """Return a Retry-After header when the provider advertised one."""
    if isinstance(exc, ProviderRateLimitError) and exc.retry_after_seconds is not None:
        return {"Retry-After": str(exc.retry_after_seconds)}
    return None


def _provider_unavailable(
    detail: str, *, headers: dict[str, str] | None = None
) -> AppError:
    return AppError(502, "provider_unavailable", detail, headers=headers)


# --- provider routing metadata ------------------------------------------------

_MARKET_FOR_PROVIDER = {
    TEJHQ_PROVIDER: ("IN", "INR"),
    AMFI_PROVIDER: ("MF", "INR"),
    TWELVEDATA_PROVIDER: ("US", "USD"),
    FINNHUB_PROVIDER: ("US", "USD"),
    COINGECKO_PROVIDER: ("CR", "INR"),
}

_ASSET_CLASSES_FOR_PROVIDER = {
    TEJHQ_PROVIDER: ("indian_equity", "gold_etf"),
    AMFI_PROVIDER: ("indian_mutual_fund",),
    TWELVEDATA_PROVIDER: ("us_equity", "etf"),
    FINNHUB_PROVIDER: ("us_equity", "etf"),
    COINGECKO_PROVIDER: ("cryptocurrency",),
}

# asset_class -> (account_type, auto-provision label, account currency)
_ACCOUNT_FOR_ASSET_CLASS = {
    "indian_equity": ("indian_broker", "Indian Equities", "INR"),
    "gold_etf": ("indian_broker", "Indian Equities", "INR"),
    "sgb": ("indian_broker", "Indian Equities", "INR"),
    "us_equity": ("us_broker", "US Equities", "USD"),
    "etf": ("us_broker", "US Equities", "USD"),
    "indian_mutual_fund": ("mutual_fund_folio", "Mutual Funds", "INR"),
    "cryptocurrency": ("us_broker", "Cryptocurrency", "INR"),
}


def _routing_for(provider_code: str) -> tuple[str, str, tuple[str, ...]]:
    routing = _MARKET_FOR_PROVIDER.get(provider_code)
    if routing is None:
        raise AppError(
            422,
            "validation_error",
            f"Unsupported market-data provider {provider_code!r}",
        )
    market, currency = routing
    return market, currency, _ASSET_CLASSES_FOR_PROVIDER[provider_code]


def _validate_market_request(
    provider_code: str, asset_class: str, currency: str
) -> str:
    market, expected_currency, allowed_classes = _routing_for(provider_code)
    if asset_class not in allowed_classes:
        raise AppError(
            422,
            "validation_error",
            f"Asset class {asset_class!r} is not supported for provider {provider_code!r}",
        )
    if currency != expected_currency:
        raise AppError(
            422,
            "validation_error",
            f"Currency {currency!r} is not valid for {market} market instruments "
            f"(expected {expected_currency})",
        )
    return market


def _require_tejhq_identity(exchange: str, symbol: str) -> tuple[str, str]:
    """Validate NSE/BSE identity before any TejHQ network I/O."""
    normalized_exchange = normalize_indian_exchange(exchange)
    if normalized_exchange is None:
        raise AppError(422, "validation_error", "Exchange must be NSE or BSE")
    normalized_symbol = normalize_indian_symbol(symbol)
    if normalized_symbol is None:
        raise AppError(422, "validation_error", "Invalid NSE/BSE symbol")
    return normalized_exchange, normalized_symbol


# --- ranking -------------------------------------------------------------------


def _rank_match(
    query: str, symbol: str, name: str, isin: str | None = None
) -> int | None:
    """Rank: exact symbol/ISIN > symbol prefix > name prefix > substring."""
    qs = query.strip().upper()
    if not qs:
        return None
    sym = symbol.strip().upper()
    if sym == qs:
        return 0
    if isin and isin.strip().upper() == qs:
        return 0
    if sym.startswith(qs):
        return 1
    nm = (name or "").strip().upper()
    if nm.startswith(qs):
        return 2
    if qs in sym or qs in nm or (isin and qs in isin.strip().upper()):
        return 3
    return None


# --- TejHQ catalog (Indian equities + gold ETFs) --------------------------------


def _get_tejhq_status(adapter: TejHQAdapter):
    global _tejhq_status_cache
    now = _utcnow()
    with _cache_lock:
        cached = _tejhq_status_cache
    if (
        cached is not None
        and (now - cached[0]).total_seconds() < _TEJHQ_STATUS_TTL_SECONDS
    ):
        return cached[1]
    try:
        status = adapter.fetch_status()
    except ProviderError as exc:
        if cached is not None:
            return cached[1]  # serve the last known status rather than failing
        raise _provider_unavailable(
            f"TejHQ status unavailable: {safe_error_summary(exc)}",
            headers=_retry_after_headers(exc),
        ) from exc
    with _cache_lock:
        _tejhq_status_cache = (now, status)
    return status


def _fetch_in_snapshots(
    adapter: TejHQAdapter, trading_date: date
) -> dict[str, list[TejHQSymbol]]:
    """Fetch NSE + BSE snapshots in parallel; require at least one success."""
    results: dict[str, list[TejHQSymbol]] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {
            exchange: pool.submit(adapter.fetch_snapshot, exchange, trading_date)
            for exchange in ("NSE", "BSE")
        }
        for exchange, future in futures.items():
            try:
                results[exchange] = future.result()
            except ProviderError as exc:
                errors.append(f"{exchange}: {safe_error_summary(exc)}")
    if not results:
        raise _provider_unavailable("TejHQ snapshots unavailable: " + "; ".join(errors))
    return results


def _upsert_market_catalog(
    db: Session,
    provider_code: str,
    market: str,
    rows: list[dict[str, object]],
) -> None:
    """Bulk upsert catalog rows keyed by (provider_code, exchange, symbol).

    Every row carries the full provider-universe metadata the model requires
    (market, symbol, name, asset_class, currency, as_of) plus the last/prev
    close snapshot when the provider publishes one.
    """
    if not rows:
        return
    now = _utcnow()
    chunk = 500
    for start in range(0, len(rows), chunk):
        statement = pg_insert(MarketInstrument).values(
            [
                {
                    "id": uuid.uuid4(),
                    "provider_code": provider_code,
                    "market": market,
                    "exchange": str(row["exchange"]),
                    "symbol": str(row["symbol"]),
                    "isin": row.get("isin"),
                    "name": (str(row.get("name") or row["symbol"]))[:300],
                    "series": row.get("series"),
                    "asset_class": str(row["asset_class"]),
                    "currency": str(row["currency"]),
                    "last_close": row.get("last_close"),
                    "prev_close": row.get("prev_close"),
                    "as_of": row["as_of"],
                }
                for row in rows[start : start + chunk]
            ]
        )
        statement = statement.on_conflict_do_update(
            constraint="uq_market_instruments_identity",
            set_={
                "isin": statement.excluded.isin,
                "name": statement.excluded.name,
                "series": statement.excluded.series,
                "asset_class": statement.excluded.asset_class,
                "currency": statement.excluded.currency,
                "last_close": statement.excluded.last_close,
                "prev_close": statement.excluded.prev_close,
                "as_of": statement.excluded.as_of,
                "updated_at": now,
            },
        )
        db.execute(statement)


def _in_asset_class(symbol: str, name: str | None) -> str:
    """Conservative heuristic: gold ETFs are equities whose symbol/name says so."""
    text = f"{symbol} {name or ''}".upper()
    if "GOLD" in text and ("ETF" in text or "BEES" in symbol.upper()):
        return "gold_etf"
    return "indian_equity"


def _ensure_in_catalog(
    db: Session, settings: Settings
) -> tuple[object, dict[str, list[TejHQSymbol]]]:
    """Return (status, snapshot rows); refresh the catalog only when stale.

    The catalog mirror is provider reference data (never user data), and every
    caller invokes this before staging user writes, so a refresh commits
    immediately. The in-process cache then suppresses re-fetching for the same
    trading date, protecting the free-tier quota.
    """
    adapter = market_registry.get_market_provider(TEJHQ_PROVIDER, settings)
    if not isinstance(adapter, TejHQAdapter):  # pragma: no cover - defensive
        raise _provider_unavailable("TejHQ adapter unavailable")
    status = _get_tejhq_status(adapter)
    global _tejhq_snapshot_cache
    with _cache_lock:
        cached = _tejhq_snapshot_cache
    if (
        cached is not None
        and cached.get("trading_date") == status.trading_date.isoformat()
        and cached.get("rows")
    ):
        return status, cached["rows"]
    rows = _fetch_in_snapshots(adapter, status.trading_date)
    catalog_rows: list[dict[str, object]] = []
    for exchange, symbols in rows.items():
        for row in symbols:
            catalog_rows.append(
                {
                    "symbol": row.symbol,
                    "exchange": exchange,
                    "isin": row.isin,
                    "name": row.name or row.symbol,
                    "series": row.series,
                    "asset_class": _in_asset_class(row.symbol, row.name),
                    "currency": "INR",
                    "last_close": row.close,
                    "prev_close": row.prev_close,
                    "as_of": status.trading_date,
                }
            )
    try:
        _upsert_market_catalog(db, TEJHQ_PROVIDER, "IN", catalog_rows)
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - defensive
        db.rollback()
        raise AppError(
            500, "internal_error", "Unable to refresh instrument catalog"
        ) from exc
    with _cache_lock:
        _tejhq_snapshot_cache = {
            "trading_date": status.trading_date.isoformat(),
            "rows": rows,
        }
    return status, rows


def _search_in(
    db: Session, settings: Settings, q: str, limit: int
) -> list[MarketCandidateOut]:
    status, rows_by_exchange = _ensure_in_catalog(db, settings)
    trading_date: date = status.trading_date
    ranked: list[tuple[int, str, str, TejHQSymbol]] = []
    nse_isins: set[str] = set()
    for row in rows_by_exchange.get("NSE", []):
        if row.isin:
            nse_isins.add(row.isin)
    for exchange in ("NSE", "BSE"):
        for row in rows_by_exchange.get(exchange, []):
            # Dedupe by ISIN preferring NSE listings.
            if row.isin and row.isin in nse_isins and exchange != "NSE":
                continue
            rank = _rank_match(q, row.symbol, row.name or "", row.isin)
            if rank is None:
                continue
            ranked.append((rank, exchange, row.symbol, row))
    ranked.sort(key=lambda item: (item[0], item[1] != "NSE", item[2]))
    results: list[MarketCandidateOut] = []
    seen: set[tuple[str, str]] = set()
    for rank, exchange, symbol, row in ranked:
        if (exchange, symbol) in seen:
            continue
        seen.add((exchange, symbol))
        results.append(
            MarketCandidateOut(
                provider_code=TEJHQ_PROVIDER,
                market="IN",
                exchange=exchange,
                symbol=row.symbol,
                name=row.name or row.symbol,
                isin=row.isin,
                asset_class=_in_asset_class(row.symbol, row.name),
                currency="INR",
                latest_price=row.close,
                latest_price_date=trading_date,
                latest_price_source=TEJHQ_PROVIDER,
                latest_price_freshness="eod",
            )
        )
        if len(results) >= limit:
            break
    return results


# --- AMFI catalog (Indian mutual funds) -----------------------------------------


def _mf_display_name(row) -> str:
    """Scheme name including plan/option so Direct/Growth variants are distinct."""
    parts = (row.name, row.plan, row.option)
    return " - ".join(part for part in parts if part)


def _ensure_mf_catalog(db: Session, settings: Settings) -> list:
    """Return AMFI scheme rows; refresh the catalog mirror only when stale.

    Provider reference data; committed immediately like the TejHQ catalog.
    """
    global _amfi_cache
    now = _utcnow()
    with _cache_lock:
        cached = _amfi_cache
    if (
        cached is not None
        and (now - cached[0]).total_seconds() < _AMFI_CACHE_TTL_SECONDS
    ):
        return cached[1]
    adapter = market_registry.get_market_provider(AMFI_PROVIDER, settings)
    try:
        scheme_rows = adapter.fetch_scheme_rows()
    except ProviderError as exc:
        if cached is not None and cached[1]:
            return cached[1]  # serve the last known catalog rather than failing
        raise _provider_unavailable(
            f"AMFI NAV catalog unavailable: {safe_error_summary(exc)}",
            headers=_retry_after_headers(exc),
        ) from exc
    catalog_rows: list[dict[str, object]] = [
        {
            "symbol": row.scheme_code,
            "exchange": "AMFI",
            "isin": row.isin_growth,
            "name": _mf_display_name(row)[:300],
            "series": None,
            "asset_class": "indian_mutual_fund",
            "currency": "INR",
            "last_close": row.nav,
            "prev_close": None,
            "as_of": row.nav_date,
        }
        for row in scheme_rows
    ]
    try:
        _upsert_market_catalog(db, AMFI_PROVIDER, "MF", catalog_rows)
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - defensive
        db.rollback()
        raise AppError(500, "internal_error", "Unable to refresh MF catalog") from exc
    with _cache_lock:
        _amfi_cache = (now, scheme_rows)
    return scheme_rows


def _search_mf(
    db: Session, settings: Settings, q: str, limit: int
) -> list[MarketCandidateOut]:
    scheme_rows = _ensure_mf_catalog(db, settings)
    ranked: list[tuple[int, str, object]] = []
    for row in scheme_rows:
        name = _mf_display_name(row)
        rank = _rank_match(q, row.scheme_code, name, row.isin_growth)
        if rank is None:
            continue
        ranked.append((rank, row.scheme_code, row))
    ranked.sort(key=lambda item: (item[0], item[1]))
    results: list[MarketCandidateOut] = []
    for _, _, row in ranked[:limit]:
        name = _mf_display_name(row)
        results.append(
            MarketCandidateOut(
                provider_code=AMFI_PROVIDER,
                market="MF",
                exchange="AMFI",
                symbol=row.scheme_code,
                name=name[:300],
                isin=row.isin_growth,
                asset_class="indian_mutual_fund",
                currency="INR",
                latest_price=row.nav,
                latest_price_date=row.nav_date,
                latest_price_source=AMFI_PROVIDER,
                latest_price_freshness="eod",
            )
        )
    return results


# --- US search (Twelve Data) ----------------------------------------------------


def _search_us(settings: Settings, q: str, limit: int) -> list[MarketCandidateOut]:
    adapter = market_registry.get_market_provider(TWELVEDATA_PROVIDER, settings)
    key = q.strip().upper()
    now = _utcnow()
    hits: list | None = None
    with _cache_lock:
        cached = _us_search_cache.get(key)
        if (
            cached is not None
            and (now - cached[0]).total_seconds() < _US_SEARCH_TTL_SECONDS
        ):
            _us_search_cache.move_to_end(key)
            hits = cached[1]
    if hits is None:
        try:
            hits = adapter.search_symbols(key)
        except ProviderError as exc:
            raise _provider_unavailable(
                f"Twelve Data search unavailable: {safe_error_summary(exc)}",
                headers=_retry_after_headers(exc),
            ) from exc
        with _cache_lock:
            _us_search_cache[key] = (now, hits)
            _us_search_cache.move_to_end(key)
            while len(_us_search_cache) > _US_SEARCH_CACHE_MAX_ENTRIES:
                _us_search_cache.popitem(last=False)
    ranked: list[tuple[int, str, object]] = []
    for hit in hits:
        rank = _rank_match(key, hit.symbol, hit.name)
        if rank is None:
            continue
        ranked.append((rank, hit.symbol, hit))
    ranked.sort(key=lambda item: (item[0], item[1]))
    results: list[MarketCandidateOut] = []
    for _, _, hit in ranked[:limit]:
        results.append(
            MarketCandidateOut(
                provider_code=TWELVEDATA_PROVIDER,
                market="US",
                exchange=hit.exchange,
                symbol=hit.symbol,
                name=hit.name,
                isin=None,
                asset_class="etf" if hit.instrument_type == "ETF" else "us_equity",
                currency="USD",
            )
        )
    return results


def _search_crypto(
    db: Session, settings: Settings, q: str, limit: int
) -> list[MarketCandidateOut]:
    """Search cryptocurrencies via CoinGecko /coins/markets."""
    adapter = market_registry.get_market_provider(COINGECKO_PROVIDER, settings)
    try:
        coins = adapter.search_coins(q, limit=limit)
    except ProviderError as exc:
        raise _provider_unavailable(
            f"CoinGecko search unavailable: {safe_error_summary(exc)}",
            headers=_retry_after_headers(exc),
        ) from exc

    results: list[MarketCandidateOut] = []
    for coin in coins:
        results.append(
            MarketCandidateOut(
                provider_code=COINGECKO_PROVIDER,
                market="CR",
                exchange="COINGECKO",
                symbol=coin.symbol,
                name=coin.name,
                isin=None,
                asset_class="cryptocurrency",
                currency="INR",  # We quote in INR
                latest_price=coin.current_price,
                latest_price_date=coin.last_updated.date()
                if coin.last_updated
                else None,
                latest_price_source=COINGECKO_PROVIDER,
                latest_price_freshness="live" if coin.current_price else "eod",
                provider_id=coin.id,
            )
        )
    return results


# --- public: search ---------------------------------------------------------------


def search_market(
    db: Session, settings: Settings, *, q: str, market: str, limit: int
) -> list[MarketCandidateOut]:
    query = q.strip()
    if len(query) < 2 or len(query) > 64:
        raise AppError(422, "validation_error", "Search query must be 2-64 characters")
    if limit < 1 or limit > 10:
        raise AppError(422, "validation_error", "Limit must be between 1 and 10")
    if market == "IN":
        return _search_in(db, settings, query, limit)
    if market == "MF":
        return _search_mf(db, settings, query, limit)
    if market == "US":
        return _search_us(settings, query, limit)
    if market == "CR":
        return _search_crypto(db, settings, query, limit)
    raise AppError(422, "validation_error", "Market must be one of IN, US, MF, CR")


# --- price preview -----------------------------------------------------------------


@dataclass
class ResolvedPrice:
    provider_code: str
    exchange: str
    symbol: str
    asset_class: str
    currency: str
    name: str
    isin: str | None
    unit_price: Decimal
    price_date: date
    price_kind: str
    source: str
    freshness: str
    unit_price_source: str
    note: str | None
    quote_provider: str | None = None  # finnhub when a quote priced the preview
    former_symbol: str | None = None  # TejHQ symbol rename tracking


def _resolve_in_price(
    db: Session,
    settings: Settings,
    *,
    exchange: str,
    symbol: str,
    asset_class: str,
    purchase_date: date,
) -> ResolvedPrice:
    # Validate the identity before any provider I/O (catalog status/snapshot
    # or OHLCV); hostile path/query characters must never reach urlopen.
    exchange, symbol = _require_tejhq_identity(exchange, symbol)
    # Ensure the catalog mirror is current (freshness comes from the OHLCV row).
    _ensure_in_catalog(db, settings)
    adapter = market_registry.get_market_provider(TEJHQ_PROVIDER, settings)
    if not isinstance(adapter, TejHQAdapter):  # pragma: no cover - defensive
        raise _provider_unavailable("TejHQ adapter unavailable")
    window_from = purchase_date - timedelta(days=_PREVIEW_WINDOW_DAYS)
    try:
        rows, meta = adapter.fetch_ohlcv_with_meta(
            exchange, symbol, window_from, purchase_date
        )
    except ProviderError as exc:
        raise _provider_unavailable(
            f"TejHQ OHLCV unavailable: {safe_error_summary(exc)}",
            headers=_retry_after_headers(exc),
        ) from exc
    effective_symbol, former_symbol = adapter.resolve_symbol_meta(meta, symbol)
    row = None
    for candidate_row in rows:
        if candidate_row.date <= purchase_date:
            if row is None or candidate_row.date > row.date:
                row = candidate_row
    if row is None:
        raise AppError(
            422,
            "price_unavailable",
            f"No TejHQ EOD close for {exchange}:{symbol} on or before {purchase_date.isoformat()}",
        )
    catalog = db.scalar(
        select(MarketInstrument).where(
            MarketInstrument.provider_code == TEJHQ_PROVIDER,
            MarketInstrument.exchange == exchange,
            MarketInstrument.symbol == effective_symbol,
        )
    )
    if catalog is None:
        raise AppError(
            422,
            "instrument_not_found",
            f"{exchange}:{effective_symbol} is not in the TejHQ instrument catalog",
        )
    note = None
    if row.date < purchase_date:
        note = (
            f"No trading on {purchase_date.isoformat()} (holiday/weekend); "
            f"using the EOD close of {row.date.isoformat()}."
        )
    if former_symbol is not None:
        rename_note = (
            f"{former_symbol} was renamed to {effective_symbol}; "
            "using the current symbol."
        )
        note = f"{note} {rename_note}" if note else rename_note
    name = catalog.name or effective_symbol
    isin = catalog.isin
    return ResolvedPrice(
        provider_code=TEJHQ_PROVIDER,
        exchange=exchange,
        symbol=effective_symbol,
        asset_class=asset_class,
        currency="INR",
        name=name,
        isin=isin,
        unit_price=validate_numeric(row.close, "price", field="unit_price"),
        price_date=row.date,
        price_kind="eod_close",
        source=TEJHQ_PROVIDER,
        freshness="eod",
        unit_price_source="provider_eod",
        note=note,
        former_symbol=former_symbol,
    )


def _resolve_mf_price(
    db: Session,
    settings: Settings,
    *,
    symbol: str,
    purchase_date: date,
) -> ResolvedPrice:
    _ensure_mf_catalog(db, settings)
    adapter = market_registry.get_market_provider(AMFI_PROVIDER, settings)
    window_from = purchase_date - timedelta(days=_PREVIEW_WINDOW_DAYS)
    try:
        history = adapter.fetch_nav_history(window_from, purchase_date)
    except ProviderError as exc:
        raise _provider_unavailable(
            f"AMFI NAV history unavailable: {safe_error_summary(exc)}",
            headers=_retry_after_headers(exc),
        ) from exc
    match = None
    for row in history:
        if row.scheme_code != symbol or row.nav_date > purchase_date:
            continue
        if match is None or row.nav_date > match.nav_date:
            match = row
    if match is None:
        raise AppError(
            422,
            "price_unavailable",
            f"No AMFI NAV for scheme {symbol} on or before {purchase_date.isoformat()}",
        )
    catalog = db.scalar(
        select(MarketInstrument).where(
            MarketInstrument.provider_code == AMFI_PROVIDER,
            MarketInstrument.symbol == symbol,
        )
    )
    name = (catalog.name if catalog else None) or match.name or symbol
    note = None
    if match.nav_date < purchase_date:
        note = (
            f"No NAV published on {purchase_date.isoformat()}; "
            f"using the NAV of {match.nav_date.isoformat()}."
        )
    return ResolvedPrice(
        provider_code=AMFI_PROVIDER,
        exchange="AMFI",
        symbol=symbol,
        asset_class="indian_mutual_fund",
        currency="INR",
        name=name[:300],
        isin=match.isin_growth or (catalog.isin if catalog else None),
        unit_price=validate_numeric(match.nav, "price", field="unit_price"),
        price_date=match.nav_date,
        price_kind="nav",
        source=AMFI_PROVIDER,
        freshness="eod",
        unit_price_source="provider_eod",
        note=note,
    )


def _us_adapter_or_none(settings: Settings, code: str):
    try:
        return market_registry.get_market_provider(code, settings)
    except AppError:
        return None


def _resolve_us_price(
    db: Session,
    settings: Settings,
    *,
    provider_code: str,
    exchange: str,
    symbol: str,
    asset_class: str,
    purchase_date: date,
) -> ResolvedPrice:
    today = _utcnow().date()
    name = symbol
    isin: str | None = None
    if purchase_date < today:
        adapter = _us_adapter_or_none(settings, TWELVEDATA_PROVIDER)
        if adapter is None:
            raise AppError(
                422,
                "provider_unavailable",
                "Twelve Data is not configured (DWORTH_TWELVEDATA_API_KEY); "
                "historical US prices are unavailable",
            )
        window_from = purchase_date - timedelta(days=_PREVIEW_WINDOW_DAYS)
        try:
            rows = adapter.fetch_daily_history(symbol, window_from, purchase_date)
        except ProviderError as exc:
            raise _provider_unavailable(
                f"Twelve Data history unavailable: {safe_error_summary(exc)}",
                headers=_retry_after_headers(exc),
            ) from exc
        match = None
        for row in rows:
            if row.date > purchase_date:
                continue
            if match is None or row.date > match.date:
                match = row
        if match is None:
            raise AppError(
                422,
                "price_unavailable",
                f"No Twelve Data daily close for {symbol} on or before "
                f"{purchase_date.isoformat()}",
            )
        note = None
        if match.date < purchase_date:
            note = (
                f"No US trading on {purchase_date.isoformat()} (holiday/weekend); "
                f"using the daily close of {match.date.isoformat()}."
            )
        return ResolvedPrice(
            provider_code=TWELVEDATA_PROVIDER,
            exchange=exchange,
            symbol=symbol,
            asset_class=asset_class,
            currency="USD",
            name=name,
            isin=isin,
            unit_price=validate_numeric(match.close, "price", field="unit_price"),
            price_date=match.date,
            price_kind="eod_close",
            source=TWELVEDATA_PROVIDER,
            freshness="eod",
            unit_price_source="provider_eod",
            note=note,
        )

    # Current-day quote: Finnhub primary, Twelve Data fallback.
    quote = None
    quote_provider: str | None = None
    finnhub = _us_adapter_or_none(settings, FINNHUB_PROVIDER)
    if isinstance(finnhub, FinnhubAdapter):
        try:
            quote = finnhub.fetch_quote(symbol)
            quote_provider = FINNHUB_PROVIDER
        except ProviderError:
            quote = None
    if quote is None:
        twelvedata = _us_adapter_or_none(settings, TWELVEDATA_PROVIDER)
        if twelvedata is not None:
            try:
                quote = twelvedata.fetch_quote(symbol, default_currency="USD")
                quote_provider = TWELVEDATA_PROVIDER
            except ProviderError:
                quote = None
    if quote is None:
        raise AppError(
            502,
            "provider_unavailable",
            f"No US quote available for {symbol} (Finnhub/Twelve Data)",
        )
    note = None
    if quote.as_of.date() < purchase_date:
        note = (
            f"Latest quote is from {quote.as_of.date().isoformat()}; "
            "US markets have not traded on the purchase date yet."
        )
    return ResolvedPrice(
        provider_code=provider_code,
        exchange=exchange,
        symbol=symbol,
        asset_class=asset_class,
        currency="USD",
        name=name,
        isin=isin,
        unit_price=validate_numeric(quote.value, "price", field="unit_price"),
        price_date=quote.as_of.date(),
        price_kind=quote.price_kind,
        source=quote.source,
        freshness=quote.freshness,
        unit_price_source="provider_quote",
        note=note,
        quote_provider=quote_provider,
    )


def _resolve_crypto_coin_id(
    adapter, provider_id: str | None, symbol: str
) -> tuple[str, str | None]:
    """Resolve the CoinGecko id for a price request.

    Validates an explicit provider_id against the cached /coins/list before it
    is interpolated into a price endpoint URL. On a miss, falls back to a
    symbol-based lookup (catalog symbol, then /coins/markets search) and returns
    a warning so a wrong id is never silently used.
    Returns (coin_id, warning).
    """
    symbol = (symbol or "").strip().upper()
    warning: str | None = None

    try:
        listed = adapter.fetch_coins_list()
    except ProviderError:
        # If the catalog itself is unavailable, be honest rather than guessing.
        listed = []
    listed_ids = {
        str(item.get("id", ""))
        for item in listed
        if isinstance(item, dict) and item.get("id")
    }
    listed_by_symbol = {
        str(item.get("symbol", "")).upper(): str(item["id"])
        for item in listed
        if isinstance(item, dict) and item.get("symbol")
    }

    if provider_id:
        if provider_id in listed_ids:
            return provider_id, None
        warning = (
            f"CoinGecko id {provider_id} is not in the /coins/list catalog; "
            f"falling back to symbol-based lookup for {symbol or ''}"
        )

    coin_id = listed_by_symbol.get(symbol)
    if coin_id:
        return coin_id, warning

    try:
        results = adapter.search_coins(symbol, limit=5)
    except ProviderError:
        results = []
    for coin in results:
        if coin.id.upper() == symbol or coin.symbol.upper() == symbol:
            return coin.id, warning

    fallback = provider_id or symbol
    if not warning:
        warning = f"CoinGecko id for {symbol} not found; using {fallback} as the id"
    return fallback, warning


def _resolve_crypto_price(
    db: Session,
    settings: Settings,
    *,
    symbol: str,
    asset_class: str,
    purchase_date: date,
    provider_id: str | None = None,
) -> ResolvedPrice:
    """Resolve crypto unit price from CoinGecko for a purchase date."""
    adapter = market_registry.get_market_provider(COINGECKO_PROVIDER, settings)

    # Validate provider_id against /coins/list before any price endpoint URL is
    # built; fall back to symbol-based lookup with a warning on a miss.
    coin_id, id_warning = _resolve_crypto_coin_id(adapter, provider_id, symbol)

    # Try to get price on the exact purchase date (historical snapshot)
    try:
        history = adapter.fetch_history_price(
            coin_id, purchase_date, vs_currencies=["inr", "usd"]
        )
    except ProviderError as exc:
        raise _provider_unavailable(
            f"CoinGecko historical price unavailable: {safe_error_summary(exc)}",
            headers=_retry_after_headers(exc),
        ) from exc
    if history.price_inr is not None:
        price_date = history.date
        price_kind = "eod"
        source = COINGECKO_PROVIDER
        freshness = "eod"
        unit_price_source = "provider_eod"
        unit_price = history.price_inr
        note = None
        if price_date < purchase_date:
            note = f"No crypto snapshot on {purchase_date.isoformat()} (weekend/holiday); using snapshot of {price_date.isoformat()}."
        if id_warning:
            note = f"{id_warning}. {note}" if note else id_warning
    else:
        raise AppError(
            422,
            "price_unavailable",
            f"No historical price for {symbol} on or before {purchase_date.isoformat()}",
        )
    try:
        coins = adapter.search_coins(symbol, limit=10)
        coin_name = next(
            (
                c.name
                for c in coins
                if c.symbol.upper() == symbol.upper()
                or c.id.upper() == symbol.upper()
                or c.id.upper() == coin_id.upper()
            ),
            symbol,
        )
    except ProviderError:
        # Use a readable name from the coin_id (e.g., "bitcoin" -> "Bitcoin")
        coin_name = coin_id.replace("-", " ").title() if coin_id else symbol

    return ResolvedPrice(
        provider_code=COINGECKO_PROVIDER,
        exchange="COINGECKO",
        symbol=symbol,
        asset_class=asset_class,
        currency="INR",
        name=coin_name,
        isin=None,
        unit_price=quantize_for_storage(unit_price, "price", field="unit_price"),
        price_date=price_date,
        price_kind=price_kind,
        source=source,
        freshness=freshness,
        unit_price_source=unit_price_source,
        note=note,
    )


def resolve_unit_price(
    db: Session,
    settings: Settings,
    *,
    provider_code: str,
    exchange: str,
    symbol: str,
    asset_class: str,
    currency: str,
    purchase_date: date,
    provider_id: str | None = None,
) -> ResolvedPrice:
    """Resolve a provider unit price for a purchase date (no user-data writes).

    Candidate metadata is validated server-side against the provider catalog /
    search results; the client's asset_class and currency must be consistent.
    """
    market = _validate_market_request(provider_code, asset_class, currency)
    exchange = (exchange or "").strip().upper()
    symbol = symbol.strip().upper()
    if not symbol:
        raise AppError(422, "validation_error", "Symbol is required")

    if provider_code == TEJHQ_PROVIDER:
        if market != "IN":
            raise AppError(
                422, "validation_error", "TejHQ serves IN market instruments"
            )
        exchange, symbol = _require_tejhq_identity(exchange, symbol)
        # Catalog validation happens inside _resolve_in_price after the symbol
        # metadata is resolved, so documented provider-side renames work.
        return _resolve_in_price(
            db,
            settings,
            exchange=exchange,
            symbol=symbol,
            asset_class=asset_class,
            purchase_date=purchase_date,
        )

    if provider_code == AMFI_PROVIDER:
        if market != "MF":
            raise AppError(422, "validation_error", "AMFI serves MF market instruments")
        scheme_rows = _ensure_mf_catalog(db, settings)
        if not any(row.scheme_code == symbol for row in scheme_rows):
            raise AppError(
                422,
                "instrument_not_found",
                f"AMFI scheme {symbol} is not in the NAV catalog",
            )
        return _resolve_mf_price(
            db, settings, symbol=symbol, purchase_date=purchase_date
        )

    if provider_code in (TWELVEDATA_PROVIDER, FINNHUB_PROVIDER):
        if market != "US":
            raise AppError(422, "validation_error", "US providers serve US instruments")
        if provider_code == TWELVEDATA_PROVIDER:
            # Validate the candidate through the (TTL-cached) symbol search.
            hits = _search_us(settings, symbol, limit=50)
            if not any(hit.symbol == symbol for hit in hits):
                raise AppError(
                    422,
                    "instrument_not_found",
                    f"{symbol} was not found in the Twelve Data US catalog",
                )
        return _resolve_us_price(
            db,
            settings,
            provider_code=provider_code,
            exchange=exchange,
            symbol=symbol,
            asset_class=asset_class,
            purchase_date=purchase_date,
        )

    if provider_code == COINGECKO_PROVIDER:
        if market != "CR":
            raise AppError(
                422, "validation_error", "CoinGecko serves CR market instruments"
            )
        # Skip search validation to avoid rate limits; price endpoints will fail if symbol invalid.
        return _resolve_crypto_price(
            db,
            settings,
            symbol=symbol,
            asset_class=asset_class,
            purchase_date=purchase_date,
            provider_id=provider_id,
        )

    raise AppError(422, "validation_error", f"Unsupported provider {provider_code!r}")


def _estimated_amount(quantity: Decimal | None, unit_price: Decimal) -> Decimal | None:
    if quantity is None:
        return None
    try:
        return quantize_for_storage(
            quantity * unit_price, "money", field="estimated_amount"
        )
    except PrecisionError:
        return None


def price_preview(
    db: Session, settings: Settings, payload: PricePreviewRequest
) -> PricePreviewOut:
    resolved = resolve_unit_price(
        db,
        settings,
        provider_code=payload.provider_code,
        exchange=payload.exchange,
        symbol=payload.symbol,
        asset_class=payload.asset_class,
        currency=payload.currency,
        purchase_date=payload.purchase_date,
        provider_id=payload.provider_id,
    )
    return PricePreviewOut(
        instrument=MarketCandidateOut(
            provider_code=resolved.provider_code,
            market=_MARKET_FOR_PROVIDER[resolved.provider_code][0],
            exchange=resolved.exchange,
            symbol=resolved.symbol,
            name=resolved.name,
            isin=resolved.isin,
            asset_class=resolved.asset_class,
            currency=resolved.currency,
            latest_price=resolved.unit_price,
            latest_price_date=resolved.price_date,
            latest_price_source=resolved.source,
            latest_price_freshness=resolved.freshness,
            former_symbol=resolved.former_symbol,
            provider_id=payload.provider_id,
        ),
        purchase_date=payload.purchase_date,
        price_date=resolved.price_date,
        unit_price=resolved.unit_price,
        price_kind=resolved.price_kind,
        source=resolved.source,
        freshness=resolved.freshness,
        unit_price_source=resolved.unit_price_source,
        is_auto=True,
        estimated_amount=_estimated_amount(payload.quantity, resolved.unit_price),
        note=resolved.note,
    )


# --- quick add ---------------------------------------------------------------------


def _transaction_out(txn: Transaction, instrument: Instrument | None) -> TransactionOut:
    return TransactionOut(
        id=txn.id,
        user_id=txn.user_id,
        account_id=txn.account_id,
        instrument_id=txn.instrument_id,
        instrument_name=instrument.name if instrument else None,
        symbol=instrument.ticker if instrument else None,
        transaction_type=txn.transaction_type,
        trade_date=txn.trade_date,
        quantity=txn.quantity,
        unit_price=txn.unit_price,
        unit_price_source=txn.unit_price_source,
        unit_price_as_of=txn.unit_price_as_of,
        exchange=instrument.exchange if instrument else None,
        asset_class=instrument.asset_class if instrument else None,
        gross_amount=txn.gross_amount,
        fees_amount=txn.fees_amount,
        taxes_amount=txn.taxes_amount,
        net_amount=txn.net_amount,
        currency=txn.currency,
        provider_code=txn.provider_code,
        status=txn.status,
        supersedes_transaction_id=txn.supersedes_transaction_id,
        is_user_entered=txn.provider_code is None,
        created_at=txn.created_at,
    )


def _instrument_out(instrument: Instrument) -> InstrumentOut:
    return InstrumentOut(
        id=instrument.id,
        asset_class=instrument.asset_class,
        name=instrument.name,
        currency=instrument.currency,
        isin=instrument.isin,
        exchange=instrument.exchange,
        ticker=instrument.ticker,
        metadata=instrument.metadata_,
    )


def _get_default_portfolio(db: Session, user: User) -> Portfolio:
    portfolio = db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user.id)
        .order_by(Portfolio.is_default.desc(), Portfolio.created_at)
        .limit(1)
    )
    if portfolio is not None:
        return portfolio
    named = db.scalar(
        select(Portfolio).where(
            Portfolio.user_id == user.id, Portfolio.name == "My Portfolio"
        )
    )
    if named is not None:
        return named
    has_any = db.scalar(
        select(func.count(Portfolio.id)).where(Portfolio.user_id == user.id)
    )
    portfolio = Portfolio(
        user_id=user.id,
        name="My Portfolio",
        base_currency="INR",
        is_default=not has_any,
    )
    db.add(portfolio)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="quick_add",
        entity_type="portfolio",
        entity_id=portfolio.id,
        action="portfolio.created",
        after_state={
            "name": portfolio.name,
            "base_currency": portfolio.base_currency,
            "is_default": portfolio.is_default,
            "auto_provisioned": True,
        },
    )
    return portfolio


def _resolve_account(
    db: Session,
    user: User,
    portfolio: Portfolio,
    asset_class: str,
    account_id: uuid.UUID | None,
) -> Account:
    mapping = _ACCOUNT_FOR_ASSET_CLASS.get(asset_class)
    if mapping is None:
        raise AppError(
            422, "validation_error", f"Unsupported asset class {asset_class!r}"
        )
    expected_type, default_label, default_currency = mapping
    if account_id is not None:
        account = db.scalar(
            select(Account).where(Account.id == account_id, Account.user_id == user.id)
        )
        if account is None:
            raise AppError(404, "not_found", "Account not found")
        if account.entry_mode != "automatic":
            raise AppError(
                422,
                "invalid_account_entry_mode",
                "Quick-add requires an automatic-entry account",
            )
        if account.account_type != expected_type:
            raise AppError(
                422,
                "validation_error",
                f"Account type {account.account_type!r} is not compatible with "
                f"asset class {asset_class!r} (expected {expected_type!r})",
            )
        return account
    account = db.scalar(
        select(Account)
        .where(
            Account.user_id == user.id,
            Account.portfolio_id == portfolio.id,
            Account.account_type == expected_type,
            Account.label == default_label,
            Account.currency == default_currency,
            Account.entry_mode == "automatic",
            Account.is_active.is_(True),
        )
        .order_by(Account.created_at)
        .limit(1)
    )
    if account is not None:
        return account
    account = Account(
        user_id=user.id,
        portfolio_id=portfolio.id,
        account_type=expected_type,
        label=default_label,
        currency=default_currency,
        entry_mode="automatic",
        is_active=True,
    )
    db.add(account)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="quick_add",
        entity_type="account",
        entity_id=account.id,
        action="account.created",
        after_state={
            "portfolio_id": str(account.portfolio_id),
            "account_type": account.account_type,
            "label": account.label,
            "currency": account.currency,
            "entry_mode": account.entry_mode,
            "auto_provisioned": True,
        },
    )
    return account


def _attach_provider_ref(
    db: Session,
    user: User,
    instrument: Instrument,
    provider_code: str,
    external_symbol: str,
) -> str | None:
    """Attach (or reuse) a provider reference; return a warning when skipped."""
    existing = db.scalar(
        select(InstrumentProviderRef).where(
            InstrumentProviderRef.instrument_id == instrument.id,
            InstrumentProviderRef.provider_code == provider_code,
            InstrumentProviderRef.external_symbol == external_symbol,
        )
    )
    if existing is not None:
        return None
    conflict = db.scalar(
        select(InstrumentProviderRef).where(
            InstrumentProviderRef.provider_code == provider_code,
            InstrumentProviderRef.external_symbol == external_symbol,
        )
    )
    if conflict is not None:
        return (
            f"Provider reference {provider_code}:{external_symbol} is already linked "
            "to a different instrument; skipped"
        )
    db.add(
        InstrumentProviderRef(
            instrument_id=instrument.id,
            provider_code=provider_code,
            external_symbol=external_symbol,
        )
    )
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="quick_add",
        entity_type="instrument_provider_ref",
        entity_id=instrument.id,
        action="instrument_provider_ref.created",
        after_state={
            "instrument_id": str(instrument.id),
            "provider_code": provider_code,
            "external_symbol": external_symbol,
        },
    )
    return None


def _resolve_instrument(
    db: Session,
    user: User,
    *,
    resolved: ResolvedPrice | None,
    payload: QuickAddRequest,
    isin: str | None,
    name: str,
) -> Instrument:
    exchange = (payload.exchange or "").strip().upper() or None
    symbol = payload.symbol.strip().upper()
    instrument: Instrument | None = None
    if isin:
        instrument = db.scalar(select(Instrument).where(Instrument.isin == isin))
    if instrument is None:
        instrument = db.scalar(
            select(Instrument).where(
                Instrument.exchange == exchange, Instrument.ticker == symbol
            )
        )
    if instrument is not None:
        return instrument
    instrument = Instrument(
        asset_class=payload.asset_class,
        name=(name or symbol)[:300],
        currency=payload.currency,
        isin=isin,
        exchange=exchange,
        ticker=symbol,
        metadata_={
            "entry_origin": "quick_add",
            "provider_code": payload.provider_code,
        },
    )
    db.add(instrument)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="quick_add",
        entity_type="instrument",
        entity_id=instrument.id,
        action="instrument.registered",
        after_state={
            "asset_class": instrument.asset_class,
            "name": instrument.name,
            "currency": instrument.currency,
            "isin": instrument.isin,
            "exchange": instrument.exchange,
            "ticker": instrument.ticker,
            "provider_code": payload.provider_code,
        },
    )
    return instrument


def _provider_refs_for(
    resolved: ResolvedPrice | None, payload: QuickAddRequest, settings: Settings
) -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    symbol = payload.symbol.strip().upper()
    exchange = (payload.exchange or "").strip().upper()
    if payload.provider_code == TEJHQ_PROVIDER:
        refs.append((TEJHQ_PROVIDER, f"{exchange}:{symbol}"))
    elif payload.provider_code == AMFI_PROVIDER:
        refs.append((AMFI_PROVIDER, symbol))
    elif payload.provider_code == TWELVEDATA_PROVIDER:
        refs.append((TWELVEDATA_PROVIDER, symbol))
        if resolved is not None and resolved.quote_provider == FINNHUB_PROVIDER:
            refs.append((FINNHUB_PROVIDER, symbol))
    elif payload.provider_code == FINNHUB_PROVIDER:
        refs.append((FINNHUB_PROVIDER, symbol))
        if market_registry.market_provider_configured(TWELVEDATA_PROVIDER, settings):
            refs.append((TWELVEDATA_PROVIDER, symbol))
    elif payload.provider_code == COINGECKO_PROVIDER:
        # CoinGecko uses the provider_id (CoinGecko ID) as external symbol; fallback to symbol
        refs.append(
            (COINGECKO_PROVIDER, payload.provider_id if payload.provider_id else symbol)
        )
    return refs


def quick_add(
    db: Session, settings: Settings, user: User, payload: QuickAddRequest
) -> QuickAddOut:
    _validate_market_request(
        payload.provider_code, payload.asset_class, payload.currency
    )
    if payload.quantity <= Decimal("0"):
        raise AppError(422, "validation_error", "Quantity must be greater than zero")
    if payload.purchase_date > _utcnow().date():
        raise AppError(
            422, "validation_error", "purchase_date must not be in the future"
        )

    exchange = (payload.exchange or "").strip().upper()
    symbol = payload.symbol.strip().upper()
    if payload.provider_code == TEJHQ_PROVIDER:
        exchange, symbol = _require_tejhq_identity(exchange, symbol)
    warnings: list[str] = []

    # 1. Price resolution first (no user-data side effects when it fails).
    resolved: ResolvedPrice | None = None
    effective_symbol = symbol
    if payload.unit_price is not None:
        unit_price = validate_numeric(payload.unit_price, "price", field="unit_price")
        unit_price_source = "user"
        # Provenance CHECK: user-entered prices never carry a provider as_of.
        unit_price_as_of = None
        price_note = "User-entered unit price."
        auto_priced = False
        # Still validate the candidate server-side for provenance/ISIN metadata.
        candidate = _validate_candidate(db, settings, payload, exchange, symbol)
        effective_symbol = candidate.symbol
        isin = candidate.isin
        name = candidate.name or effective_symbol
    else:
        resolved = resolve_unit_price(
            db,
            settings,
            provider_code=payload.provider_code,
            exchange=exchange,
            symbol=symbol,
            asset_class=payload.asset_class,
            currency=payload.currency,
            purchase_date=payload.purchase_date,
            provider_id=payload.provider_id,
        )
        effective_symbol = resolved.symbol
        unit_price = resolved.unit_price
        unit_price_source = resolved.unit_price_source
        unit_price_as_of = resolved.price_date
        price_note = resolved.note
        auto_priced = True
        isin = resolved.isin
        name = resolved.name
    effective_payload = (
        payload
        if effective_symbol == symbol
        else payload.model_copy(
            update={"symbol": effective_symbol, "exchange": exchange}
        )
    )

    # 2. Portfolio / account (auto-provision or validate explicit IDs).
    if payload.portfolio_id is not None:
        portfolio = db.scalar(
            select(Portfolio).where(
                Portfolio.id == payload.portfolio_id, Portfolio.user_id == user.id
            )
        )
        if portfolio is None:
            raise AppError(404, "not_found", "Portfolio not found")
    else:
        portfolio = _get_default_portfolio(db, user)
    account = _resolve_account(
        db, user, portfolio, payload.asset_class, payload.account_id
    )
    if payload.account_id is not None and account.portfolio_id != portfolio.id:
        raise AppError(
            422,
            "validation_error",
            "Account does not belong to the given portfolio",
        )

    # 3. Instrument + provider references (use the resolved current symbol).
    instrument = _resolve_instrument(
        db, user, resolved=resolved, payload=effective_payload, isin=isin, name=name
    )
    for provider_code, external_symbol in _provider_refs_for(
        resolved, effective_payload, settings
    ):
        try:
            # Savepoint so a reference conflict never rolls back the pending
            # portfolio/account/instrument/transaction writes above.
            with db.begin_nested():
                warning = _attach_provider_ref(
                    db, user, instrument, provider_code, external_symbol
                )
            if warning:
                warnings.append(warning)
        except IntegrityError:
            warnings.append(
                f"Provider reference {provider_code}:{external_symbol} could not be attached"
            )

    # 4. Transaction (existing manual/buy semantics + provenance).
    fees = validate_numeric(payload.fees_amount, "money", field="fees_amount")
    taxes = validate_numeric(payload.taxes_amount, "money", field="taxes_amount")
    quantity = validate_numeric(payload.quantity, "quantity", field="quantity")
    gross = quantize_for_storage(quantity * unit_price, "money", field="gross_amount")
    net = quantize_for_storage(-(gross + fees + taxes), "money", field="net_amount")
    txn = Transaction(
        user_id=user.id,
        account_id=account.id,
        instrument_id=instrument.id,
        transaction_type="buy",
        trade_date=payload.purchase_date,
        quantity=quantity,
        unit_price=unit_price,
        gross_amount=gross,
        fees_amount=fees,
        taxes_amount=taxes,
        net_amount=net,
        currency=payload.currency,
        provider_code=None,
        external_id=None,
        status="posted",
        unit_price_source=unit_price_source,
        unit_price_as_of=unit_price_as_of,
    )
    db.add(txn)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor=user.email,
        entity_type="transaction",
        entity_id=txn.id,
        action="transaction.quick_added",
        after_state={
            "account_id": str(account.id),
            "instrument_id": str(instrument.id),
            "transaction_type": txn.transaction_type,
            "trade_date": txn.trade_date.isoformat(),
            "quantity": str(txn.quantity),
            "unit_price": str(txn.unit_price),
            "unit_price_source": txn.unit_price_source,
            "unit_price_as_of": txn.unit_price_as_of.isoformat()
            if txn.unit_price_as_of
            else None,
            "gross_amount": str(txn.gross_amount),
            "currency": txn.currency,
            "auto_priced": auto_priced,
        },
    )
    db.commit()

    # 5. Best-effort post-commit backfill; failures become warnings only and
    #    must never roll back the committed transaction.
    warnings.extend(
        _backfill_for_provider(
            db,
            settings,
            instrument=instrument,
            provider_code=payload.provider_code,
            exchange=exchange,
            symbol=effective_symbol,
            purchase_date=payload.purchase_date,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        warnings.append("Some backfilled market data could not be saved")

    return QuickAddOut(
        transaction=_transaction_out(txn, instrument),
        instrument=_instrument_out(instrument),
        account=AccountOut.model_validate(account),
        portfolio=PortfolioOut.model_validate(portfolio),
        auto_priced=auto_priced,
        price_note=price_note,
        market_data_warnings=warnings,
    )


def _validate_candidate(
    db: Session,
    settings: Settings,
    payload: QuickAddRequest,
    exchange: str,
    symbol: str,
) -> MarketCandidateOut:
    """Server-side candidate validation for user-priced quick-adds."""
    if payload.provider_code == TEJHQ_PROVIDER:
        exchange, symbol = _require_tejhq_identity(exchange, symbol)
        _ensure_in_catalog(db, settings)
        catalog = db.scalar(
            select(MarketInstrument).where(
                MarketInstrument.provider_code == TEJHQ_PROVIDER,
                MarketInstrument.exchange == exchange,
                MarketInstrument.symbol == symbol,
            )
        )
        if catalog is None:
            # The requested symbol may be a former symbol that TejHQ follows
            # through its rename metadata; resolve it and validate the current
            # symbol against the catalog.
            try:
                renamed = _resolve_in_price(
                    db,
                    settings,
                    exchange=exchange,
                    symbol=symbol,
                    asset_class=payload.asset_class,
                    purchase_date=payload.purchase_date,
                )
            except AppError as exc:
                if exc.code == "price_unavailable":
                    raise AppError(
                        422,
                        "instrument_not_found",
                        f"{exchange}:{symbol} is not in the TejHQ instrument catalog",
                    ) from exc
                raise
            return MarketCandidateOut(
                provider_code=TEJHQ_PROVIDER,
                market="IN",
                exchange=exchange,
                symbol=renamed.symbol,
                name=renamed.name,
                isin=renamed.isin,
                asset_class=_in_asset_class(renamed.symbol, renamed.name),
                currency="INR",
                latest_price=renamed.unit_price,
                latest_price_date=renamed.price_date,
                latest_price_source=renamed.source,
                latest_price_freshness=renamed.freshness,
                former_symbol=renamed.former_symbol,
            )
        return MarketCandidateOut(
            provider_code=TEJHQ_PROVIDER,
            market="IN",
            exchange=exchange,
            symbol=symbol,
            name=catalog.name or symbol,
            isin=catalog.isin,
            asset_class=_in_asset_class(symbol, catalog.name),
            currency="INR",
        )
    if payload.provider_code == AMFI_PROVIDER:
        scheme_rows = _ensure_mf_catalog(db, settings)
        match = next((row for row in scheme_rows if row.scheme_code == symbol), None)
        if match is None:
            raise AppError(
                422,
                "instrument_not_found",
                f"AMFI scheme {symbol} is not in the NAV catalog",
            )
        return MarketCandidateOut(
            provider_code=AMFI_PROVIDER,
            market="MF",
            exchange="AMFI",
            symbol=symbol,
            name=match.name,
            isin=match.isin_growth,
            asset_class="indian_mutual_fund",
            currency="INR",
        )
    if payload.provider_code == COINGECKO_PROVIDER:
        adapter = market_registry.get_market_provider(COINGECKO_PROVIDER, settings)
        coin_id, _warning = _resolve_crypto_coin_id(
            adapter, payload.provider_id, symbol
        )
        coin_name = coin_id.replace("-", " ").title() if coin_id else symbol
        try:
            coins = adapter.search_coins(coin_id, limit=5)
            match = next(
                (
                    c
                    for c in coins
                    if c.id == coin_id or c.symbol.upper() == symbol.upper()
                ),
                None,
            )
            if match is not None:
                coin_name = match.name
        except ProviderError:
            pass
        return MarketCandidateOut(
            provider_code=COINGECKO_PROVIDER,
            market="CR",
            exchange="COINGECKO",
            symbol=symbol,
            name=coin_name,
            isin=None,
            asset_class="cryptocurrency",
            currency="INR",
            provider_id=coin_id,
        )
    hits = _search_us(settings, symbol, limit=50)
    hit = next((item for item in hits if item.symbol == symbol), None)
    if hit is None:
        raise AppError(
            422,
            "instrument_not_found",
            f"{symbol} was not found in the Twelve Data US catalog",
        )
    return hit


# --- post-commit backfill ----------------------------------------------------------


def _existing_price_keys(db: Session, instrument_id: uuid.UUID) -> set:
    """Existing natural keys (price_kind, source, as_of) for one instrument."""
    rows = db.execute(
        select(Price.price_kind, Price.source, Price.as_of).where(
            Price.instrument_id == instrument_id
        )
    ).all()
    return {(row.price_kind, row.source, row.as_of) for row in rows}


def _insert_prices(
    db: Session,
    instrument_id: uuid.UUID,
    price_kind: str,
    source: str,
    currency: str,
    entries: list[tuple[datetime, Decimal, str | None, str]],
    existing: set,
) -> tuple[int, int]:
    """Idempotently insert price rows keyed by (instrument, kind, source, as_of).

    ``existing`` holds (price_kind, source, as_of) tuples and is updated in
    place so repeated calls within one request stay idempotent.
    """
    created = skipped = 0
    now = _utcnow()
    for as_of, value, provider_ref, row_freshness in entries:
        key = (price_kind, source, as_of)
        if key in existing:
            skipped += 1
            continue
        db.add(
            Price(
                instrument_id=instrument_id,
                price_kind=price_kind,
                value=validate_numeric(value, "price", field="price"),
                currency=currency,
                as_of=as_of,
                fetched_at=now,
                source=source,
                freshness=row_freshness or "eod",
                provider_ref=provider_ref,
            )
        )
        existing.add(key)
        created += 1
    return created, skipped


def _backfill_for_provider(
    db: Session,
    settings: Settings,
    *,
    instrument: Instrument,
    provider_code: str,
    exchange: str,
    symbol: str,
    purchase_date: date,
) -> list[str]:
    """Best-effort post-commit backfill; never raises to the caller."""
    warnings: list[str] = []
    try:
        if provider_code == TEJHQ_PROVIDER:
            warnings.extend(
                _backfill_instrument_prices(
                    db,
                    settings,
                    instrument=instrument,
                    purchase_date=purchase_date,
                    exchange=exchange or None,
                    symbol=symbol,
                )
            )
        elif provider_code == AMFI_PROVIDER:
            _backfill_mf_prices(
                db,
                settings,
                instrument=instrument,
                symbol=symbol,
                purchase_date=purchase_date,
                warnings=warnings,
            )
        elif provider_code == COINGECKO_PROVIDER:
            # CoinGecko historical backfill is performed on demand during
            # price lookup / refresh to stay within free-tier rate limits.
            pass
        else:
            _backfill_us_prices(
                db,
                settings,
                instrument=instrument,
                symbol=symbol,
                purchase_date=purchase_date,
                warnings=warnings,
            )
    except Exception as exc:  # noqa: BLE001 - backfill is best-effort by contract
        db.rollback()
        warnings.append(f"Market-data backfill incomplete: {safe_error_summary(exc)}")
    return warnings


def _backfill_instrument_prices(
    db: Session,
    settings: Settings,
    *,
    instrument: Instrument,
    purchase_date: date,
    exchange: str | None = None,
    symbol: str | None = None,
) -> list[str]:
    warnings: list[str] = []
    try:
        adapter = market_registry.get_market_provider(TEJHQ_PROVIDER, settings)
        if not isinstance(adapter, TejHQAdapter):  # pragma: no cover
            return warnings
        exch = exchange or instrument.exchange or "NSE"
        sym = symbol or instrument.ticker
        if not sym:
            return warnings
        today = _utcnow().date()
        rows = adapter.fetch_ohlcv(
            exch, sym, purchase_date - timedelta(days=_BACKFILL_WINDOW_DAYS), today
        )
        existing = _existing_price_keys(db, instrument.id)
        entries: list[tuple[datetime, Decimal, str | None, str]] = [
            (
                tejhq_eod_as_of(row.date),
                row.close,
                f"{TEJHQ_PROVIDER}:{exch}:{sym}:{row.date.isoformat()}",
                "eod",
            )
            for row in rows
        ]
        _insert_prices(
            db, instrument.id, "eod_close", TEJHQ_PROVIDER, "INR", entries, existing
        )
    except ProviderError as exc:
        warnings.append(
            f"TejHQ price backfill incomplete for {instrument.ticker}: "
            f"{safe_error_summary(exc)}"
        )
    return warnings


def _backfill_mf_prices(
    db: Session,
    settings: Settings,
    *,
    instrument: Instrument,
    symbol: str,
    purchase_date: date,
    warnings: list[str],
) -> None:
    adapter = market_registry.get_market_provider(AMFI_PROVIDER, settings)
    # MF backfill covers a narrow window around the purchase only.
    window_from = purchase_date - timedelta(days=30)
    history = adapter.fetch_nav_history(window_from, purchase_date)
    entries: list[tuple[datetime, Decimal, str | None, str]] = [
        (
            datetime.combine(row.nav_date, _AMFI_EOD_TIME, tzinfo=timezone.utc),
            row.nav,
            f"{AMFI_PROVIDER}:nav:{row.scheme_code}:{row.nav_date.isoformat()}",
            "eod",
        )
        for row in history
        if row.scheme_code == symbol
    ]
    if not entries:
        warnings.append(
            f"MF NAV backfill incomplete: no AMFI NAV found for {symbol} in "
            f"{window_from.isoformat()}..{purchase_date.isoformat()}"
        )
        return
    existing = _existing_price_keys(db, instrument.id)
    _insert_prices(db, instrument.id, "nav", AMFI_PROVIDER, "INR", entries, existing)


def _backfill_us_prices(
    db: Session,
    settings: Settings,
    *,
    instrument: Instrument,
    symbol: str,
    purchase_date: date,
    warnings: list[str],
) -> None:
    today = _utcnow().date()
    twelvedata = _us_adapter_or_none(settings, TWELVEDATA_PROVIDER)
    if twelvedata is not None:
        try:
            rows = twelvedata.fetch_daily_history(
                symbol, purchase_date - timedelta(days=_BACKFILL_WINDOW_DAYS), today
            )
        except ProviderError as exc:
            warnings.append(
                f"US price backfill incomplete for {symbol}: {safe_error_summary(exc)}"
            )
            rows = []
        entries: list[tuple[datetime, Decimal, str | None, str]] = [
            (
                datetime.combine(row.date, _US_EOD_TIME, tzinfo=timezone.utc),
                row.close,
                f"{TWELVEDATA_PROVIDER}:{symbol}:{row.date.isoformat()}",
                "eod",
            )
            for row in rows
        ]
        existing = _existing_price_keys(db, instrument.id)
        _insert_prices(
            db,
            instrument.id,
            "eod_close",
            TWELVEDATA_PROVIDER,
            "USD",
            entries,
            existing,
        )
    # Current quote for honest "last" provenance.
    finnhub = _us_adapter_or_none(settings, FINNHUB_PROVIDER)
    if isinstance(finnhub, FinnhubAdapter):
        try:
            quote = finnhub.fetch_quote(symbol)
        except ProviderError as exc:
            warnings.append(
                f"US current quote unavailable for {symbol}: {safe_error_summary(exc)}"
            )
            quote = None
        if quote is not None:
            existing = _existing_price_keys(db, instrument.id)
            _insert_prices(
                db,
                instrument.id,
                quote.price_kind,
                quote.source,
                quote.currency,
                [(quote.as_of, quote.value, quote.provider_ref, quote.freshness)],
                existing,
            )
    # USD/INR reference FX for the backfill window.
    frankfurter = _us_adapter_or_none(settings, FRANKFURTER_PROVIDER)
    if frankfurter is not None:
        try:
            fx_rows = frankfurter.fetch_rate_range(
                base_currency="USD",
                quote_currency="INR",
                from_date=purchase_date - timedelta(days=_BACKFILL_WINDOW_DAYS),
                to_date=today,
            )
        except ProviderError as exc:
            warnings.append(
                f"USD/INR FX backfill incomplete: {safe_error_summary(exc)}"
            )
            fx_rows = []
        existing_fx = set(
            db.scalars(
                select(FxRate.as_of).where(
                    FxRate.base_currency == "USD",
                    FxRate.quote_currency == "INR",
                    FxRate.source == FRANKFURTER_PROVIDER,
                )
            ).all()
        )
        now = _utcnow()
        for fx in fx_rows:
            if fx.as_of in existing_fx:
                continue
            db.add(
                FxRate(
                    base_currency=fx.base_currency,
                    quote_currency=fx.quote_currency,
                    rate=validate_numeric(fx.rate, "fx", field="fx_rate"),
                    as_of=fx.as_of,
                    fetched_at=now,
                    source=fx.source,
                    freshness=fx.freshness,
                    provider_ref=fx.provider_ref,
                )
            )
            existing_fx.add(fx.as_of)


# --- refresh -------------------------------------------------------------------------


def _held_instruments(db: Session, user: User) -> list[Instrument]:
    stmt = (
        select(Instrument)
        .join(Transaction, Transaction.instrument_id == Instrument.id)
        .where(
            Transaction.user_id == user.id,
            Transaction.status == "posted",
            Transaction.instrument_id.isnot(None),
        )
        .distinct()
        .order_by(Instrument.id)
    )
    return list(db.scalars(stmt).all())


def _provider_refs_map(
    db: Session, instrument_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[str, str]]]:
    if not instrument_ids:
        return {}
    rows = db.scalars(
        select(InstrumentProviderRef).where(
            InstrumentProviderRef.instrument_id.in_(instrument_ids)
        )
    ).all()
    result: dict[uuid.UUID, list[tuple[str, str]]] = {}
    for ref in rows:
        result.setdefault(ref.instrument_id, []).append(
            (ref.provider_code, ref.external_symbol)
        )
    return result


def _refresh_one_instrument(
    db: Session,
    settings: Settings,
    instrument: Instrument,
    refs: list[tuple[str, str]],
    amfi_rows: list | None,
) -> str:
    """Refresh one held instrument; return 'created', 'skipped' or 'failed'."""
    existing = _existing_price_keys(db, instrument.id)
    provider_code: str | None = None
    external = ""
    for code, sym in refs:
        if code in (
            TEJHQ_PROVIDER,
            AMFI_PROVIDER,
            TWELVEDATA_PROVIDER,
            FINNHUB_PROVIDER,
            COINGECKO_PROVIDER,
        ):
            provider_code, external = code, sym
            break
    if provider_code is None:
        asset = instrument.asset_class
        if asset in ("indian_equity", "gold_etf", "sgb"):
            provider_code = TEJHQ_PROVIDER
            external = f"{instrument.exchange or 'NSE'}:{instrument.ticker or ''}"
        elif asset == "indian_mutual_fund":
            provider_code = AMFI_PROVIDER
            external = instrument.ticker or ""
        elif asset == "cryptocurrency":
            provider_code = COINGECKO_PROVIDER
            external = instrument.ticker or ""
        elif asset in ("us_equity", "etf"):
            provider_code = TWELVEDATA_PROVIDER
            external = instrument.ticker or ""
    if provider_code is None or not external:
        return "skipped"

    if provider_code == TEJHQ_PROVIDER:
        exchange, _, sym = external.partition(":")
        if not sym:
            return "skipped"
        # Validate stored provider refs before any status/OHLCV provider I/O.
        exchange, sym = _require_tejhq_identity(exchange or "NSE", sym)
        adapter = market_registry.get_market_provider(TEJHQ_PROVIDER, settings)
        if not isinstance(adapter, TejHQAdapter):  # pragma: no cover
            return "failed"
        status = _get_tejhq_status(adapter)
        row = adapter.fetch_last_close_on_or_before(
            exchange, sym, status.trading_date, window_days=10
        )
        if row is None:
            raise ProviderError("No closing price returned for this holding")
        as_of = tejhq_eod_as_of(row.date)
        if ("eod_close", TEJHQ_PROVIDER, as_of) in existing:
            return "skipped"
        db.add(
            Price(
                instrument_id=instrument.id,
                price_kind="eod_close",
                value=validate_numeric(row.close, "price", field="price"),
                currency="INR",
                as_of=as_of,
                fetched_at=_utcnow(),
                source=TEJHQ_PROVIDER,
                freshness="eod",
                provider_ref=f"{TEJHQ_PROVIDER}:{exchange}:{sym}:{row.date.isoformat()}",
            )
        )
        return "created"

    if provider_code == AMFI_PROVIDER:
        rows = amfi_rows if amfi_rows is not None else _ensure_mf_catalog(db, settings)
        match = None
        for scheme in rows:
            if scheme.scheme_code == external:
                match = scheme
        if match is None:
            raise ProviderError("No NAV returned for this scheme")
        as_of = datetime.combine(match.nav_date, _AMFI_EOD_TIME, tzinfo=timezone.utc)
        if ("nav", AMFI_PROVIDER, as_of) in existing:
            return "skipped"
        db.add(
            Price(
                instrument_id=instrument.id,
                price_kind="nav",
                value=validate_numeric(match.nav, "price", field="price"),
                currency="INR",
                as_of=as_of,
                fetched_at=_utcnow(),
                source=AMFI_PROVIDER,
                freshness="eod",
                provider_ref=(
                    f"{AMFI_PROVIDER}:nav:{match.scheme_code}:{match.nav_date.isoformat()}"
                ),
            )
        )
        return "created"

    if provider_code == COINGECKO_PROVIDER:
        adapter = market_registry.get_market_provider(COINGECKO_PROVIDER, settings)
        coin_id, _warning = _resolve_crypto_coin_id(
            adapter, external, instrument.ticker or external
        )
        prices = adapter.fetch_simple_price([coin_id], vs_currencies=["inr"])
        inr_val = prices.get(coin_id, {}).get("inr")
        if inr_val is None or inr_val <= Decimal("0"):
            return "failed"
        now = _utcnow()
        # Quantize timestamp to the minute so rapid repeated refreshes are idempotent.
        as_of = now.replace(second=0, microsecond=0)
        if ("last", COINGECKO_PROVIDER, as_of) in existing:
            return "skipped"
        db.add(
            Price(
                instrument_id=instrument.id,
                price_kind="last",
                value=validate_numeric(inr_val, "price", field="price"),
                currency="INR",
                as_of=as_of,
                fetched_at=now,
                source=COINGECKO_PROVIDER,
                freshness="live",
                provider_ref=f"{COINGECKO_PROVIDER}:{coin_id}:{int(as_of.timestamp())}",
            )
        )
        return "created"

    # US quote providers.
    symbol = external
    finnhub = _us_adapter_or_none(settings, FINNHUB_PROVIDER)
    quote = None
    if isinstance(finnhub, FinnhubAdapter):
        try:
            quote = finnhub.fetch_quote(symbol)
        except ProviderError:
            quote = None
    if quote is None:
        twelvedata = _us_adapter_or_none(settings, TWELVEDATA_PROVIDER)
        if twelvedata is not None:
            try:
                quote = twelvedata.fetch_quote(symbol, default_currency="USD")
            except ProviderError:
                quote = None
    if quote is None:
        return "failed"
    if (quote.price_kind, quote.source, quote.as_of) in existing:
        return "skipped"
    db.add(
        Price(
            instrument_id=instrument.id,
            price_kind=quote.price_kind,
            value=validate_numeric(quote.value, "price", field="price"),
            currency=quote.currency,
            as_of=quote.as_of,
            fetched_at=_utcnow(),
            source=quote.source,
            freshness=quote.freshness,
            provider_ref=quote.provider_ref,
        )
    )
    return "created"


def _user_refresh_lock(user_id: uuid.UUID) -> Lock:
    with _refresh_lock_guard:
        lock = _refresh_locks_by_user.get(user_id)
        if lock is None:
            lock = Lock()
            _refresh_locks_by_user[user_id] = lock
        return lock


def refresh_market(db: Session, settings: Settings, user: User) -> MarketRefreshOut:
    lock = _user_refresh_lock(user.id)
    if not lock.acquire(blocking=False):
        raise AppError(
            409,
            "refresh_in_progress",
            "A market price refresh is already running for your account.",
        )
    try:
        return _refresh_market_inner(db, settings, user)
    finally:
        lock.release()


def _refresh_market_inner(db: Session, settings: Settings, user: User) -> MarketRefreshOut:
    refreshed_at = _utcnow()
    warnings: list[str] = []
    created_holdings: list[Instrument] = []
    failed_holdings: list[HoldingRefreshFailureOut] = []
    prices_skipped = 0
    fx_created = fx_skipped = 0

    instruments = _held_instruments(db, user)
    if len(instruments) > _MAX_REFRESH_INSTRUMENTS:
        instruments = instruments[:_MAX_REFRESH_INSTRUMENTS]
        warnings.append(
            f"Refresh truncated to {_MAX_REFRESH_INSTRUMENTS} held instruments "
            "to protect provider quotas"
        )
    refs_map = _provider_refs_map(db, [i.id for i in instruments])
    amfi_rows: list | None = None
    if any(
        code == AMFI_PROVIDER
        for instrument in instruments
        for code, _ in refs_map.get(instrument.id, [])
    ) or any(
        instrument.asset_class == "indian_mutual_fund" for instrument in instruments
    ):
        try:
            amfi_rows = _ensure_mf_catalog(db, settings)
        except (AppError, ProviderError) as exc:
            amfi_rows = []
            warnings.append(f"AMFI catalog unavailable: {safe_error_summary(exc)}")

    for instrument in instruments:
        try:
            # Isolate flush errors so a failed holding cannot discard its peers.
            with db.begin_nested():
                outcome = _refresh_one_instrument(
                    db, settings, instrument, refs_map.get(instrument.id, []), amfi_rows
                )
            if outcome == "created":
                created_holdings.append(instrument)
                continue
            if outcome == "skipped":
                prices_skipped += 1
                continue
            reason = "Provider did not return a usable quote"
        except (ProviderError, AppError) as exc:
            reason = safe_error_summary(exc)
        except Exception:  # isolate unexpected failures without exposing database details
            reason = "Could not record a new quote"

        failed_holdings.append(HoldingRefreshFailureOut(
            instrument_id=instrument.id, label=instrument.ticker or instrument.name, reason=reason,
        ))

    # USD/INR reference FX when the user holds USD assets.
    holds_usd = any(
        txn_currency == "USD"
        for txn_currency in db.scalars(
            select(Transaction.currency).where(
                Transaction.user_id == user.id, Transaction.status == "posted"
            )
        ).all()
    )
    if holds_usd:
        frankfurter = _us_adapter_or_none(settings, FRANKFURTER_PROVIDER)
        if frankfurter is None:
            warnings.append(
                "Frankfurter FX provider unavailable; USD/INR not refreshed"
            )
        else:
            try:
                with db.begin_nested():
                    rates = list(frankfurter.fetch_rates())
                    if not rates:
                        raise ProviderError("No USD/INR rate returned")
                    for fx in rates:
                        existing_fx = db.scalar(
                            select(FxRate.id).where(
                                FxRate.base_currency == fx.base_currency,
                                FxRate.quote_currency == fx.quote_currency,
                                FxRate.source == fx.source,
                                FxRate.as_of == fx.as_of,
                            )
                        )
                        if existing_fx is not None:
                            fx_skipped += 1
                            continue
                        db.add(
                            FxRate(
                                base_currency=fx.base_currency,
                                quote_currency=fx.quote_currency,
                                rate=validate_numeric(fx.rate, "fx", field="fx_rate"),
                                as_of=fx.as_of,
                                fetched_at=_utcnow(),
                                source=fx.source,
                                freshness=fx.freshness,
                                provider_ref=fx.provider_ref,
                            )
                        )
                        fx_created += 1
            except (ProviderError, PrecisionError, IntegrityError):
                fx_created = 0
                warnings.append("USD/INR FX refresh failed; recorded rates remain available")

    write_audit(
        db, user_id=user.id, actor="user", entity_type="market_refresh",
        entity_id=user.id, action="refresh", after_state={"refreshed_at": refreshed_at},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        for instrument in created_holdings:
            failed_holdings.append(HoldingRefreshFailureOut(
                instrument_id=instrument.id, label=instrument.ticker or instrument.name,
                reason="Could not save the refreshed quote",
            ))
        created_holdings.clear()
        fx_created = 0
        warnings.append("Refresh could not be saved")

    prices_created = len(created_holdings)
    if failed_holdings or warnings:
        status = "partial" if prices_created or prices_skipped or fx_created or fx_skipped else "failed"
    else:
        status = "succeeded"
    return MarketRefreshOut(
        status=status,  # type: ignore[arg-type]
        refreshed_at=refreshed_at,
        prices_created=prices_created,
        prices_skipped=prices_skipped,
        prices_failed=len(failed_holdings),
        failed_holdings=failed_holdings,
        fx_created=fx_created,
        fx_skipped=fx_skipped,
        warnings=warnings,
    )


# --- status ----------------------------------------------------------------------------


def market_status(db: Session, settings: Settings, user: User) -> MarketStatusOut:
    providers: list[MarketProviderStatusOut] = []

    tejhq_has_key = bool(
        settings.tejhq_api_key and settings.tejhq_api_key.get_secret_value().strip()
    )
    tejhq_data_as_of: datetime | None = None
    with _cache_lock:
        status_cached = _tejhq_status_cache
    if status_cached is not None:
        # EOD as_of for the last known trading date (10:00 UTC / 15:30 IST).
        tejhq_data_as_of = tejhq_eod_as_of(status_cached[1].trading_date)
    providers.append(
        MarketProviderStatusOut(
            code=TEJHQ_PROVIDER,
            name="TejHQ Indian EOD Equity Prices (NSE/BSE)",
            markets=["IN"],
            freshness="eod",
            configured=tejhq_has_key,
            status="available" if tejhq_has_key else "keyless",
            detail=(
                "Free API key configured"
                if tejhq_has_key
                else "Keyless tier: status/snapshot/ohlcv with shared daily quota"
            ),
            data_as_of=tejhq_data_as_of,
        )
    )

    providers.append(
        MarketProviderStatusOut(
            code=AMFI_PROVIDER,
            name="AMFI India Daily Mutual Fund NAV",
            markets=["MF"],
            freshness="eod",
            configured=True,
            status="available",
            detail="Official keyless AMFI NAV publication",
            data_as_of=None,
        )
    )

    for code, name, markets in (
        (TWELVEDATA_PROVIDER, "Twelve Data EOD/Delayed Quotes", ["US"]),
        (FINNHUB_PROVIDER, "Finnhub US Stock & ETF Quotes", ["US"]),
    ):
        configured = market_registry.market_provider_configured(code, settings)
        env_var = (
            "DWORTH_TWELVEDATA_API_KEY"
            if code == TWELVEDATA_PROVIDER
            else "DWORTH_FINNHUB_API_KEY"
        )
        providers.append(
            MarketProviderStatusOut(
                code=code,
                name=name,
                markets=markets,
                freshness="delayed",
                configured=configured,
                status="available" if configured else "unconfigured",
                detail=None if configured else f"{env_var} is not configured",
                data_as_of=None,
            )
        )

    providers.append(
        MarketProviderStatusOut(
            code=FRANKFURTER_PROVIDER,
            name="Frankfurter / ECB Daily FX Reference Rates",
            markets=["FX"],
            freshness="eod",
            configured=True,
            status="available",
            detail="Official keyless ECB reference rates",
            data_as_of=None,
        )
    )

    coingecko_has_key = bool(
        settings.coingecko_api_key and settings.coingecko_api_key.get_secret_value().strip()
    )
    providers.append(
        MarketProviderStatusOut(
            code=COINGECKO_PROVIDER,
            name="CoinGecko Crypto Prices (INR)",
            markets=["CR"],
            freshness="live",
            configured=True,
            status="available" if coingecko_has_key else "keyless",
            detail=(
                "Demo API key configured"
                if coingecko_has_key
                else "Keyless public tier (rate-limited; optional Demo key raises quota)"
            ),
            data_as_of=None,
        )
    )

    in_as_of = db.scalar(
        select(func.max(MarketInstrument.updated_at)).where(
            MarketInstrument.provider_code == TEJHQ_PROVIDER
        )
    )
    mf_as_of = db.scalar(
        select(func.max(MarketInstrument.updated_at)).where(
            MarketInstrument.provider_code == AMFI_PROVIDER
        )
    )
    in_count = db.scalar(
        select(func.count(MarketInstrument.id)).where(
            MarketInstrument.provider_code == TEJHQ_PROVIDER
        )
    )
    mf_count = db.scalar(
        select(func.count(MarketInstrument.id)).where(
            MarketInstrument.provider_code == AMFI_PROVIDER
        )
    )

    last_refresh = db.scalar(
        select(func.max(AuditLog.occurred_at)).where(
            AuditLog.user_id == user.id, AuditLog.entity_type == "market_refresh",
            AuditLog.action == "refresh",
        )
    )

    warnings: list[str] = []
    if not market_registry.market_provider_configured(TWELVEDATA_PROVIDER, settings):
        warnings.append(
            "Twelve Data is not configured; US symbol search and history are unavailable"
        )
    if not market_registry.market_provider_configured(FINNHUB_PROVIDER, settings):
        warnings.append("Finnhub is not configured; US current quotes are unavailable")
    if not tejhq_has_key:
        warnings.append(
            "TejHQ runs keyless; set DWORTH_TEJHQ_API_KEY for a higher free quota"
        )

    return MarketStatusOut(
        generated_at=_utcnow(),
        providers=providers,
        catalog=MarketCatalogStatusOut(
            in_as_of=in_as_of,
            mf_as_of=mf_as_of,
            in_count=int(in_count or 0),
            mf_count=int(mf_count or 0),
        ),
        last_refresh_at=last_refresh,
        warnings=warnings,
    )
