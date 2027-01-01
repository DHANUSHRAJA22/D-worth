"""Multi-broker portfolio importer for Zerodha, Groww, INDmoney, Binance & Generic.

- Zero floating-point math: every numeric column is parsed directly into ``Decimal``.
- Zero external calls or brokerage credentials.
- Supports ``.csv`` and ``.xlsx`` (including preamble metadata rows and PAN-protected
  Groww workbooks decrypted strictly in memory).
- Two-step workflow: preview (zero DB writes) -> commit (idempotent via SHA-256 fingerprint).
- Distinguishes Tradebook (ledger fills) from Holdings Statements (aggregate snapshots)
  and emits an explicit double-counting warning for snapshots.
- Resolves Indian stocks & mutual funds via ISIN against ``market_instruments`` when present
  and attaches ``InstrumentProviderRef`` rows on commit so ``refresh_market()`` fetches prices.
- Every imported trade is tagged ``unit_price_source='user'`` and audited atomically.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.decimals import PrecisionError, quantize_for_storage, validate_numeric
from app.core.errors import AppError
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.market import MarketInstrument
from app.models.portfolio import Account, Instrument, InstrumentProviderRef, Portfolio
from app.providers.amfi import AMFI_PROVIDER
from app.providers.coingecko import COINGECKO_PROVIDER
from app.providers.tejhq import TEJHQ_PROVIDER
from app.providers.twelvedata import TWELVEDATA_PROVIDER
from app.schemas.imports import (
    ImportCommitOut,
    ImportFormat,
    ImportPreviewOut,
    ImportRowOut,
    StatementKind,
)
from app.services.audit import write_audit
from app.services.import_readers import TabularDataset, read_csv_text, read_import_file
from app.services.market import _ACCOUNT_FOR_ASSET_CLASS, _get_default_portfolio

MAX_IMPORT_ROWS = 500
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
)

_NON_EXECUTED_STATUSES = frozenset(
    {"cancelled", "canceled", "rejected", "pending", "failed", "open", "expired"}
)


def _clean_decimal_str(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip().replace(",", "")
    # Strip leading currency symbols if exported from Excel/brokers.
    s = re.sub(r"^[₹$€£\s]+", "", s)
    return s.strip()


def _parse_decimal(raw: str | None, *, default: Decimal | None = None) -> Decimal | None:
    cleaned = _clean_decimal_str(raw)
    if not cleaned:
        return default
    # Handle Binance values like "0.005BTC" or "1.25USDT" by taking the leading numeric token.
    match = re.match(r"^-?\d+(?:\.\d+)?", cleaned)
    if not match:
        raise ValueError(f"Invalid numeric value: {raw!r}")
    try:
        dec = Decimal(match.group(0))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric value: {raw!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite numeric value: {raw!r}")
    return dec


def _parse_date(raw: str | None, *, fallback: date) -> date:
    if not raw or not raw.strip():
        return fallback
    text = raw.strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    elif " " in text and len(text.split(" ", 1)[0]) >= 8 and not re.match(r"^\d{1,2}\s+[A-Za-z]{3}", text):
        text = text.split(" ", 1)[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {raw!r}")


def _detect_format(headers: set[str], requested: ImportFormat) -> str:
    if requested != "auto":
        return requested
    if "pair" in headers and ("executed" in headers or "amount" in headers) and "side" in headers:
        return "binance"
    if "tradingsymbol" in headers and (
        "trade_type" in headers
        or "average_price" in headers
        or "qty" in headers
        or "quantity_available" in headers
    ):
        return "zerodha"
    if "symbol" in headers and "isin" in headers and "quantity_available" in headers:
        return "zerodha"
    if "scheme_name" in headers and ("units" in headers or "average_nav" in headers or "current_nav" in headers):
        return "groww"
    if "stock_name" in headers and (
        "execution_date_and_time" in headers
        or "order_status" in headers
        or "average_buy_price" in headers
        or "quantity" in headers
    ):
        return "groww"
    if "us_stock" in headers or ("ticker" in headers and "avg_cost_usd" in headers):
        return "indmoney"
    if "company_name" in headers and "action" in headers and "exchange_rate" in headers:
        return "indmoney"
    return "generic"


def _detect_statement_kind(headers: set[str], fmt: str) -> StatementKind:
    if fmt == "binance":
        return "tradebook"
    trade_markers = {
        "trade_date",
        "execution_date_and_time",
        "execution_date",
        "order_execution_time",
        "trade_type",
        "order_id",
        "trade_id",
        "side",
        "action",
        "date_utc",
        "transaction_date",
    }
    if headers & trade_markers:
        return "tradebook"
    snapshot_markers = {
        "average_buy_price",
        "avg_buy_price",
        "avg_cost",
        "average_nav",
        "quantity_available",
        "invested_value",
        "closing_price",
        "previous_closing_price",
        "current_value",
        "current_nav",
        "unrealized_p_l",
        "unrealized_pnl",
        "pnl",
    }
    if headers & snapshot_markers:
        return "holdings_snapshot"
    return "tradebook"


def _pick(row: dict[str, str], *keys: str) -> str:
    for key in keys:
        val = row.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _infer_asset_class(raw_asset: str, fmt: str, currency: str, headers: set[str]) -> str:
    text = raw_asset.strip().lower()
    if text in (
        "indian_equity",
        "indian_mutual_fund",
        "us_equity",
        "etf",
        "gold_etf",
        "sgb",
        "cryptocurrency",
        "other",
    ):
        return text
    if fmt == "binance" or "crypto" in text:
        return "cryptocurrency"
    if fmt == "indmoney" or "us" in text or currency == "USD":
        return "us_equity"
    if "scheme_name" in headers or "average_nav" in headers or "mutual" in text or "mf" in text or "fund" in text:
        return "indian_mutual_fund"
    if "sgb" in text or "bond" in text:
        return "sgb"
    if "gold" in text and "etf" in text:
        return "gold_etf"
    if "etf" in text:
        return "etf"
    return "indian_equity"


def _infer_exchange(raw_exchange: str, asset_class: str, fmt: str) -> str:
    if raw_exchange:
        return raw_exchange.strip().upper()[:32]
    if asset_class == "cryptocurrency" or fmt == "binance":
        return "COINGECKO"
    if asset_class == "indian_mutual_fund":
        return "AMFI"
    if asset_class in ("us_equity", "etf"):
        return "NASDAQ"
    return "NSE"


def _infer_txn_type(raw_type: str) -> str:
    t = raw_type.strip().lower()
    if t in ("sell", "s", "redemption", "redeem"):
        return "sell"
    if t in ("dividend", "div"):
        return "dividend"
    if t in ("bonus",):
        return "bonus"
    return "buy"


def _normalize_isin(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().upper()
    if len(cleaned) == 12 and cleaned.isalnum():
        return cleaned
    return None


def _row_fingerprint(
    user_id_str: str,
    fmt: str,
    symbol: str,
    exchange: str,
    txn_type: str,
    trade_date: date,
    qty: Decimal,
    unit_price: Decimal,
    currency: str,
) -> str:
    raw = "|".join(
        [
            user_id_str,
            fmt,
            symbol,
            exchange,
            txn_type,
            trade_date.isoformat(),
            format(qty.normalize(), "f"),
            format(unit_price.normalize(), "f"),
            currency,
        ]
    )
    return "imp:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _lookup_isin_map(db: Session, isins: set[str]) -> dict[str, MarketInstrument]:
    if not isins:
        return {}
    rows = db.scalars(
        select(MarketInstrument).where(MarketInstrument.isin.in_(list(isins)))
    ).all()
    # Prefer NSE over BSE when both share an ISIN.
    result: dict[str, MarketInstrument] = {}
    for row in rows:
        if not row.isin:
            continue
        existing = result.get(row.isin)
        if existing is None or (existing.exchange != "NSE" and row.exchange == "NSE"):
            result[row.isin] = row
    return result


def _is_summary_row(symbol: str, name: str | None) -> bool:
    s = symbol.strip().upper()
    n = (name or "").strip().upper()
    return s in ("TOTAL", "GRAND TOTAL", "SUMMARY") or n in ("TOTAL", "GRAND TOTAL", "SUMMARY")


def _extract_row_fields(
    row: dict[str, str],
    headers: set[str],
    fmt: str,
    statement_kind: StatementKind,
    fallback_date: date,
) -> tuple[str, str | None, str | None, str, str, str, date, Decimal | None, Decimal | None, Decimal, str, str | None]:
    """Return (symbol, name, isin, asset_class, exchange, txn_type, trade_date, qty, unit_price, fees, currency, skip_reason)."""
    order_status = _pick(row, "order_status", "status").lower()
    if order_status and order_status in _NON_EXECUTED_STATUSES:
        sym = _pick(row, "symbol", "tradingsymbol", "stock_name", "pair", "ticker") or "UNKNOWN"
        return sym.upper(), None, None, "other", "NSE", "buy", fallback_date, None, None, Decimal("0"), "INR", f"Skipped non-executed order ({order_status})"

    if fmt == "binance":
        pair = _pick(row, "pair", "symbol").upper()
        symbol = re.sub(r"(USDT|USDC|BUSD|FDUSD|INR|USD)$", "", pair) or pair
        currency = "INR" if pair.endswith("INR") else "USD"
        txn_type = _infer_txn_type(_pick(row, "side", "type"))
        trade_date = _parse_date(_pick(row, "date_utc", "date", "time"), fallback=fallback_date)
        qty = _parse_decimal(_pick(row, "executed", "amount", "quantity", "qty"))
        unit_price = _parse_decimal(_pick(row, "price", "avg_price", "unit_price"))
        fees = Decimal("0")
        fee_raw = _pick(row, "fee", "fees")
        if fee_raw:
            # Only apply fee directly when fee currency matches the quote currency.
            fee_upper = fee_raw.upper()
            if (currency == "INR" and "INR" in fee_upper) or (
                currency == "USD" and any(tok in fee_upper for tok in ("USDT", "USDC", "USD", "BUSD", "FDUSD"))
            ) or fee_upper.replace(".", "").isdigit():
                fees = _parse_decimal(fee_raw, default=Decimal("0")) or Decimal("0")
        return symbol, None, None, "cryptocurrency", "COINGECKO", txn_type, trade_date, qty, unit_price, fees, currency, None

    if fmt == "zerodha":
        symbol = _pick(row, "tradingsymbol", "symbol", "instrument").upper()
        isin = _normalize_isin(_pick(row, "isin"))
        exchange = _pick(row, "exchange") or "NSE"
        txn_type = "buy" if statement_kind == "holdings_snapshot" else _infer_txn_type(_pick(row, "trade_type", "type", "side"))
        trade_date = fallback_date if statement_kind == "holdings_snapshot" else _parse_date(
            _pick(row, "trade_date", "order_execution_time", "date"), fallback=fallback_date
        )
        qty = _parse_decimal(_pick(row, "quantity", "qty", "quantity_available"))
        unit_price = _parse_decimal(
            _pick(row, "average_price", "avg_price", "price", "buy_price")
        )
        fees = _parse_decimal(_pick(row, "fees", "charges", "brokerage"), default=Decimal("0")) or Decimal("0")
        asset_class = _infer_asset_class(_pick(row, "asset_class", "segment"), fmt, "INR", headers)
        return symbol, None, isin, asset_class, exchange.upper(), txn_type, trade_date, qty, unit_price, fees, "INR", None

    if fmt == "groww":
        raw_name = _pick(row, "scheme_name", "stock_name", "name")
        isin = _normalize_isin(_pick(row, "isin"))
        raw_symbol = _pick(row, "symbol", "stock_symbol", "amfi_code", "scheme_code")
        is_mf = "scheme_name" in headers or "average_nav" in headers
        asset_class = "indian_mutual_fund" if is_mf else _infer_asset_class(
            _pick(row, "asset_class", "category"), fmt, "INR", headers
        )
        symbol = (raw_symbol or isin or raw_name.upper().replace(" ", "")[:16]).upper()
        txn_type = "buy" if statement_kind == "holdings_snapshot" else _infer_txn_type(
            _pick(row, "type", "transaction_type", "side")
        )
        trade_date = fallback_date if statement_kind == "holdings_snapshot" else _parse_date(
            _pick(row, "execution_date_and_time", "execution_date", "transaction_date", "date", "trade_date"),
            fallback=fallback_date,
        )
        qty = _parse_decimal(_pick(row, "units", "quantity", "qty"))
        price_raw = _pick(
            row,
            "average_buy_price",
            "avg_buy_price",
            "average_nav",
            "avg_price",
            "executed_price",
            "price",
            "unit_price",
            "nav",
        )
        value_raw = _pick(row, "invested_value", "value", "amount", "total")
        unit_price = _parse_decimal(price_raw) if price_raw else None
        if unit_price is None and qty and qty > 0 and value_raw:
            unit_price = (_parse_decimal(value_raw) or Decimal("0")) / qty
        fees = _parse_decimal(_pick(row, "fees", "charges"), default=Decimal("0")) or Decimal("0")
        exchange = _infer_exchange(_pick(row, "exchange"), asset_class, fmt)
        return symbol, raw_name or None, isin, asset_class, exchange, txn_type, trade_date, qty, unit_price, fees, "INR", None

    if fmt == "indmoney":
        symbol = _pick(row, "ticker", "symbol", "us_stock", "stock").upper()
        raw_name = _pick(row, "company_name", "name", "stock_name") or None
        isin = _normalize_isin(_pick(row, "isin"))
        txn_type = _infer_txn_type(_pick(row, "action", "type", "transaction_type", "side"))
        trade_date = _parse_date(_pick(row, "trade_date", "date", "buy_date"), fallback=fallback_date)
        qty = _parse_decimal(_pick(row, "quantity", "qty", "shares"))
        price_raw = _pick(row, "avg_cost_usd", "execution_price", "buy_price", "price", "avg_price", "unit_price")
        value_raw = _pick(row, "total_amount", "value", "amount")
        unit_price = _parse_decimal(price_raw) if price_raw else None
        if unit_price is None and qty and qty > 0 and value_raw:
            unit_price = (_parse_decimal(value_raw) or Decimal("0")) / qty
        fees = _parse_decimal(_pick(row, "fees", "charges"), default=Decimal("0")) or Decimal("0")
        currency = (_pick(row, "currency") or "USD").upper()[:3]
        asset_class = _infer_asset_class(_pick(row, "asset_class"), fmt, currency, headers)
        exchange = _infer_exchange(_pick(row, "exchange"), asset_class, fmt)
        return symbol, raw_name, isin, asset_class, exchange, txn_type, trade_date, qty, unit_price, fees, currency, None

    # Generic format
    symbol = _pick(row, "symbol", "ticker", "tradingsymbol", "code", "asset").upper()
    raw_name = _pick(row, "name", "instrument_name", "stock_name", "scheme_name") or None
    isin = _normalize_isin(_pick(row, "isin"))
    currency = (_pick(row, "currency") or "INR").upper()[:3]
    asset_class = _infer_asset_class(_pick(row, "asset_class", "category", "type_of_asset"), fmt, currency, headers)
    exchange = _infer_exchange(_pick(row, "exchange"), asset_class, fmt)
    txn_type = _infer_txn_type(_pick(row, "transaction_type", "side", "action", "type") or "buy")
    trade_date = _parse_date(_pick(row, "trade_date", "purchase_date", "date"), fallback=fallback_date)
    qty = _parse_decimal(_pick(row, "quantity", "qty", "units", "shares"))
    unit_price = _parse_decimal(_pick(row, "unit_price", "buy_price", "price", "avg_price", "average_price", "nav"))
    fees = _parse_decimal(_pick(row, "fees", "fees_amount", "charges", "brokerage"), default=Decimal("0")) or Decimal("0")
    return symbol, raw_name, isin, asset_class, exchange, txn_type, trade_date, qty, unit_price, fees, currency, None


def _existing_fingerprints(db: Session, user_id) -> set[str]:
    rows = db.scalars(
        select(Transaction.external_id).where(
            Transaction.user_id == user_id,
            Transaction.external_id.isnot(None),
            Transaction.external_id.like("imp:%"),
        )
    ).all()
    return set(rows)


def preview_import_dataset(
    db: Session,
    user: User,
    dataset: TabularDataset,
    *,
    source_format: ImportFormat = "auto",
    default_trade_date: date | None = None,
) -> ImportPreviewOut:
    header_set = set(dataset.headers)
    detected_format = _detect_format(header_set, source_format)
    statement_kind = _detect_statement_kind(header_set, detected_format)
    fallback_date = default_trade_date or datetime.now(timezone.utc).date()

    if len(dataset.rows) > MAX_IMPORT_ROWS:
        raise AppError(
            422,
            "validation_error",
            f"File exceeds maximum of {MAX_IMPORT_ROWS} rows per import",
        )

    # Pre-fetch ISIN matches in one query to resolve tickers/AMFI codes.
    isins_in_file: set[str] = set()
    for _, norm_row in dataset.rows:
        isin = _normalize_isin(_pick(norm_row, "isin"))
        if isin:
            isins_in_file.add(isin)
    isin_map = _lookup_isin_map(db, isins_in_file)

    existing = _existing_fingerprints(db, user.id)
    seen_in_file: set[str] = set()

    out_rows: list[ImportRowOut] = []
    warnings: list[str] = []
    ready_count = duplicate_count = skipped_count = error_count = 0

    if statement_kind == "holdings_snapshot":
        warnings.append(
            "Detected a Holdings Statement snapshot. Rows will be recorded as opening buy entries "
            "on the statement date. Do not import both a Tradebook and a Holdings Statement for the "
            "same broker account, or holdings will be double-counted."
        )

    for row_number, norm_row in dataset.rows:
        try:
            (
                symbol,
                name,
                isin,
                asset_class,
                exchange,
                txn_type,
                trade_date,
                qty,
                unit_price,
                fees,
                currency,
                skip_reason,
            ) = _extract_row_fields(norm_row, header_set, detected_format, statement_kind, fallback_date)

            if skip_reason:
                skipped_count += 1
                out_rows.append(
                    ImportRowOut(
                        row_number=row_number,
                        symbol=symbol,
                        name=name,
                        isin=isin,
                        asset_class=asset_class,
                        exchange=exchange,
                        transaction_type=txn_type,
                        trade_date=trade_date,
                        quantity=Decimal("0"),
                        unit_price=Decimal("0"),
                        fees_amount=Decimal("0"),
                        currency=currency,
                        fingerprint="",
                        status="skipped",
                        resolution=skip_reason,
                    )
                )
                continue

            if _is_summary_row(symbol, name):
                skipped_count += 1
                continue

            resolution: str | None = None
            if isin and isin in isin_map:
                cat = isin_map[isin]
                symbol = cat.symbol
                exchange = cat.exchange
                asset_class = cat.asset_class
                name = name or cat.name
                resolution = f"ISIN matched ({cat.provider_code}:{cat.symbol})"

            if not symbol:
                raise ValueError("Missing symbol/ticker")
            if qty is None or qty <= Decimal("0"):
                raise ValueError("Quantity must be greater than zero")
            if unit_price is None or unit_price < Decimal("0"):
                raise ValueError("Unit price is required")

            qty = validate_numeric(qty, "quantity", field="quantity")
            unit_price = validate_numeric(unit_price, "price", field="unit_price")
            fees = validate_numeric(fees, "money", field="fees")
            fp = _row_fingerprint(
                str(user.id),
                detected_format,
                symbol,
                exchange,
                txn_type,
                trade_date,
                qty,
                unit_price,
                currency,
            )
            if fp in existing or fp in seen_in_file:
                status = "duplicate"
                duplicate_count += 1
            else:
                status = "ready"
                ready_count += 1
                seen_in_file.add(fp)
            out_rows.append(
                ImportRowOut(
                    row_number=row_number,
                    symbol=symbol,
                    name=name,
                    isin=isin,
                    asset_class=asset_class,
                    exchange=exchange,
                    transaction_type=txn_type,
                    trade_date=trade_date,
                    quantity=qty,
                    unit_price=unit_price,
                    fees_amount=fees,
                    currency=currency,
                    fingerprint=fp,
                    status=status,
                    resolution=resolution,
                )
            )
        except (ValueError, PrecisionError) as exc:
            error_count += 1
            out_rows.append(
                ImportRowOut(
                    row_number=row_number,
                    symbol=(_pick(norm_row, "symbol", "ticker", "tradingsymbol", "pair", "stock_name", "scheme_name") or "UNKNOWN").upper()[:64],
                    asset_class="other",
                    transaction_type="buy",
                    trade_date=fallback_date,
                    quantity=Decimal("0"),
                    unit_price=Decimal("0"),
                    fees_amount=Decimal("0"),
                    currency="INR",
                    fingerprint="",
                    status="error",
                    error=str(exc),
                )
            )

    return ImportPreviewOut(
        detected_format=detected_format,
        statement_kind=statement_kind,
        file_kind=dataset.file_kind,
        sheet_name=dataset.sheet_name,
        total_rows=len(out_rows),
        ready_count=ready_count,
        duplicate_count=duplicate_count,
        skipped_count=skipped_count,
        error_count=error_count,
        warnings=warnings,
        rows=out_rows,
    )


def _attach_import_provider_ref(db: Session, instrument: Instrument) -> bool:
    """Attach a default provider reference so refresh_market() fetches prices."""
    if instrument.asset_class in ("indian_equity", "gold_etf", "sgb"):
        provider_code = TEJHQ_PROVIDER
        external = f"{instrument.exchange or 'NSE'}:{instrument.ticker}"
    elif instrument.asset_class == "indian_mutual_fund":
        provider_code = AMFI_PROVIDER
        external = instrument.ticker or ""
    elif instrument.asset_class == "cryptocurrency":
        provider_code = COINGECKO_PROVIDER
        external = instrument.ticker or ""
    elif instrument.asset_class in ("us_equity", "etf"):
        provider_code = TWELVEDATA_PROVIDER
        external = instrument.ticker or ""
    else:
        return False

    if not external:
        return False

    existing = db.scalar(
        select(InstrumentProviderRef).where(
            InstrumentProviderRef.instrument_id == instrument.id,
            InstrumentProviderRef.provider_code == provider_code,
        )
    )
    if existing is not None:
        return False
    conflict = db.scalar(
        select(InstrumentProviderRef).where(
            InstrumentProviderRef.provider_code == provider_code,
            InstrumentProviderRef.external_symbol == external,
        )
    )
    if conflict is not None:
        return False
    try:
        with db.begin_nested():
            db.add(
                InstrumentProviderRef(
                    instrument_id=instrument.id,
                    provider_code=provider_code,
                    external_symbol=external,
                )
            )
            db.flush()
        return True
    except IntegrityError:
        return False


def commit_import_dataset(
    db: Session,
    user: User,
    dataset: TabularDataset,
    *,
    source_format: ImportFormat = "auto",
    default_trade_date: date | None = None,
) -> ImportCommitOut:
    preview = preview_import_dataset(
        db,
        user,
        dataset,
        source_format=source_format,
        default_trade_date=default_trade_date,
    )
    portfolio: Portfolio = _get_default_portfolio(db, user)
    imported = 0
    accounts_created = 0
    instruments_created = 0
    provider_refs_attached = 0
    sample_errors: list[str] = []

    for row in preview.rows:
        if row.status == "error":
            if len(sample_errors) < 10:
                sample_errors.append(f"Row {row.row_number}: {row.error}")
            continue
        if row.status in ("duplicate", "skipped"):
            continue

        expected_type, default_label, default_currency = _ACCOUNT_FOR_ASSET_CLASS.get(
            row.asset_class, ("indian_broker", "Indian Equities", row.currency)
        )
        account = db.scalar(
            select(Account).where(
                Account.user_id == user.id,
                Account.portfolio_id == portfolio.id,
                Account.account_type == expected_type,
                Account.label == default_label,
                Account.currency == default_currency,
                Account.entry_mode == "automatic",
                Account.is_active.is_(True),
            )
        )
        if account is None:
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
            accounts_created += 1

        instrument: Instrument | None = None
        if row.isin:
            instrument = db.scalar(select(Instrument).where(Instrument.isin == row.isin))
        if instrument is None:
            instrument = db.scalar(
                select(Instrument).where(
                    Instrument.exchange == row.exchange,
                    Instrument.ticker == row.symbol,
                )
            )
        if instrument is None:
            instrument = Instrument(
                asset_class=row.asset_class,
                name=(row.name or row.symbol)[:300],
                currency=row.currency,
                isin=row.isin,
                exchange=row.exchange,
                ticker=row.symbol,
                metadata_={
                    "entry_origin": "holdings_import" if preview.statement_kind == "holdings_snapshot" else "csv_import",
                    "import_format": preview.detected_format,
                },
            )
            db.add(instrument)
            db.flush()
            instruments_created += 1

        if _attach_import_provider_ref(db, instrument):
            provider_refs_attached += 1

        gross = quantize_for_storage(row.quantity * row.unit_price, "money", field="gross_amount")
        net = (
            quantize_for_storage(-(gross + row.fees_amount), "money", field="net_amount")
            if row.transaction_type == "buy"
            else quantize_for_storage(gross - row.fees_amount, "money", field="net_amount")
        )
        txn = Transaction(
            user_id=user.id,
            account_id=account.id,
            instrument_id=instrument.id,
            transaction_type=row.transaction_type,
            trade_date=row.trade_date,
            quantity=row.quantity,
            unit_price=row.unit_price,
            gross_amount=gross,
            fees_amount=row.fees_amount,
            taxes_amount=Decimal("0"),
            net_amount=net,
            currency=row.currency,
            provider_code=None,
            external_id=row.fingerprint,
            status="posted",
            unit_price_source="user",
            unit_price_as_of=None,
        )
        db.add(txn)
        db.flush()
        write_audit(
            db,
            user_id=user.id,
            actor=user.email,
            entity_type="transaction",
            entity_id=txn.id,
            action="transaction.csv_imported",
            after_state={
                "format": preview.detected_format,
                "statement_kind": preview.statement_kind,
                "symbol": row.symbol,
                "isin": row.isin,
                "asset_class": row.asset_class,
                "trade_date": row.trade_date.isoformat(),
                "quantity": str(row.quantity),
                "unit_price": str(row.unit_price),
                "currency": row.currency,
            },
        )
        imported += 1

    db.commit()
    warnings = list(preview.warnings)
    if imported > 0:
        warnings.append(
            "Click 'Refresh prices' to fetch latest live/EOD prices and FX rates for imported holdings."
        )
    return ImportCommitOut(
        detected_format=preview.detected_format,
        statement_kind=preview.statement_kind,
        imported_count=imported,
        skipped_duplicates=preview.duplicate_count,
        skipped_count=preview.skipped_count,
        error_count=preview.error_count,
        accounts_created=accounts_created,
        instruments_created=instruments_created,
        provider_refs_attached=provider_refs_attached,
        sample_errors=sample_errors,
        warnings=warnings,
    )


# --- Backward-compatible JSON helpers -----------------------------------------


def parse_csv_preview(
    db: Session,
    user: User,
    *,
    csv_text: str,
    source_format: ImportFormat = "auto",
    default_trade_date: date | None = None,
) -> ImportPreviewOut:
    dataset = read_csv_text(csv_text)
    return preview_import_dataset(
        db, user, dataset, source_format=source_format, default_trade_date=default_trade_date
    )


def commit_csv_import(
    db: Session,
    user: User,
    *,
    csv_text: str,
    source_format: ImportFormat = "auto",
    default_trade_date: date | None = None,
) -> ImportCommitOut:
    dataset = read_csv_text(csv_text)
    return commit_import_dataset(
        db, user, dataset, source_format=source_format, default_trade_date=default_trade_date
    )


def preview_uploaded_file(
    db: Session,
    user: User,
    *,
    data: bytes,
    filename: str | None,
    source_format: ImportFormat = "auto",
    password: str | None = None,
    default_trade_date: date | None = None,
) -> ImportPreviewOut:
    dataset = read_import_file(data, filename=filename, password=password)
    return preview_import_dataset(
        db, user, dataset, source_format=source_format, default_trade_date=default_trade_date
    )


def commit_uploaded_file(
    db: Session,
    user: User,
    *,
    data: bytes,
    filename: str | None,
    source_format: ImportFormat = "auto",
    password: str | None = None,
    default_trade_date: date | None = None,
) -> ImportCommitOut:
    dataset = read_import_file(data, filename=filename, password=password)
    return commit_import_dataset(
        db, user, dataset, source_format=source_format, default_trade_date=default_trade_date
    )
