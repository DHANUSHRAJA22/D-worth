"""Market-data API contracts (D-023 free stack: search/preview/quick-add/
refresh/status). Decimals serialize as strings; floats are rejected on input.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.market_symbols import is_valid_indian_symbol, normalize_indian_exchange
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr
from app.schemas.portfolio import AccountOut, InstrumentOut, PortfolioOut
from app.schemas.transactions import TransactionOut

MarketCode = Literal["IN", "US", "MF", "CR"]


def _has_control_or_space(value: str) -> bool:
    return any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _upper_currency(v: str) -> str:
    v = v.strip().upper()
    if len(v) != 3 or not v.isalpha():
        raise ValueError("Currency must be a 3-letter ISO 4217 code")
    return v


def _upper_symbol(v: str) -> str:
    v = v.strip().upper()
    if not v:
        raise ValueError("Symbol must not be empty")
    if _has_control_or_space(v):
        raise ValueError("Symbol must not contain whitespace or control characters")
    return v


def _upper_opt(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip().upper()
    if not v:
        return None
    if _has_control_or_space(v):
        raise ValueError("Exchange must not contain whitespace or control characters")
    return v


def _validate_provider_identity(provider_code: str, exchange: str, symbol: str) -> None:
    """Reject hostile/unsupported identity values before any provider I/O."""
    if provider_code != "tejhq":
        return
    if normalize_indian_exchange(exchange) is None:
        raise ValueError("Exchange must be NSE or BSE for TejHQ instruments")
    if not is_valid_indian_symbol(symbol):
        raise ValueError("Invalid NSE/BSE symbol")


class MarketCandidateOut(BaseModel):
    """One search result / instrument identity for the market APIs."""
    provider_code: str
    market: MarketCode
    exchange: str
    symbol: str
    name: str
    isin: str | None = None
    asset_class: str
    currency: str
    latest_price: OptionalDecimalStr = None
    latest_price_date: date | None = None
    latest_price_source: str | None = None
    latest_price_freshness: str | None = None
    former_symbol: str | None = None
    provider_id: str | None = None  # Provider-specific identifier (e.g., CoinGecko ID)


class PricePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider_code: str = Field(min_length=1, max_length=64)
    exchange: str = Field(min_length=1, max_length=32)
    symbol: str = Field(min_length=1, max_length=64)
    asset_class: str = Field(min_length=1, max_length=32)
    currency: str = Field(min_length=3, max_length=3)
    purchase_date: date
    quantity: DecimalInput | None = Field(default=None, gt=0)
    provider_id: str | None = Field(default=None, max_length=64)  # Provider-specific ID (e.g., CoinGecko ID)

    _check_currency = field_validator("currency")(_upper_currency)
    _check_symbol = field_validator("symbol")(_upper_symbol)
    _check_exchange = field_validator("exchange")(_upper_opt)

    @field_validator("purchase_date")
    @classmethod
    def _check_purchase_date(cls, v: date) -> date:
        if v > datetime.now(timezone.utc).date():
            raise ValueError("purchase_date must not be in the future")
        return v

    @field_validator("quantity", mode="after")
    @classmethod
    def _check_qty(cls, v: Decimal | None) -> Decimal | None:
        from app.core.decimals import PrecisionError, validate_numeric

        if v is None:
            return None
        try:
            return validate_numeric(v, "quantity")
        except PrecisionError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def _check_provider_identity(self) -> "PricePreviewRequest":
        _validate_provider_identity(self.provider_code, self.exchange, self.symbol)
        return self


class PricePreviewOut(BaseModel):
    instrument: MarketCandidateOut
    purchase_date: date
    price_date: date
    unit_price: DecimalStr
    price_kind: str  # eod_close | nav | last
    source: str
    freshness: str  # live | delayed | eod
    unit_price_source: str  # user | provider_eod | provider_quote
    is_auto: bool = True
    estimated_amount: OptionalDecimalStr = None
    note: str | None = None


class QuickAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider_code: str = Field(min_length=1, max_length=64)
    exchange: str = Field(min_length=1, max_length=32)
    symbol: str = Field(min_length=1, max_length=64)
    asset_class: str = Field(min_length=1, max_length=32)
    currency: str = Field(min_length=3, max_length=3)
    quantity: DecimalInput = Field(gt=0)
    purchase_date: date
    unit_price: DecimalInput | None = Field(default=None, gt=0)
    fees_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    taxes_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    portfolio_id: uuid.UUID | None = None
    account_id: uuid.UUID | None = None
    provider_id: str | None = Field(default=None, max_length=64)  # Provider-specific ID (e.g., CoinGecko ID)

    _check_currency = field_validator("currency")(_upper_currency)
    _check_symbol = field_validator("symbol")(_upper_symbol)
    _check_exchange = field_validator("exchange")(_upper_opt)

    @field_validator("purchase_date")
    @classmethod
    def _check_purchase_date(cls, v: date) -> date:
        if v > datetime.now(timezone.utc).date():
            raise ValueError("purchase_date must not be in the future")
        return v

    @field_validator("quantity", mode="after")
    @classmethod
    def _check_qty(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal(v, "quantity")

    @field_validator("unit_price", mode="after")
    @classmethod
    def _check_price(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal(v, "price")

    @field_validator("fees_amount", "taxes_amount", mode="after")
    @classmethod
    def _check_fee_tax(cls, v: Decimal) -> Decimal:
        out = _validate_decimal(v, "money")
        assert out is not None
        return out

    @model_validator(mode="after")
    def _check_provider_identity(self) -> "QuickAddRequest":
        _validate_provider_identity(self.provider_code, self.exchange, self.symbol)
        return self


def _validate_decimal(value: Decimal | None, kind: str) -> Decimal | None:
    from app.core.decimals import PrecisionError, validate_numeric

    if value is None:
        return None
    try:
        return validate_numeric(value, kind)
    except PrecisionError as exc:
        raise ValueError(str(exc)) from exc


class QuickAddOut(BaseModel):
    transaction: TransactionOut
    instrument: InstrumentOut
    account: AccountOut
    portfolio: PortfolioOut
    auto_priced: bool
    price_note: str | None = None
    market_data_warnings: list[str] = Field(default_factory=list)


class HoldingRefreshFailureOut(BaseModel):
    instrument_id: uuid.UUID
    label: str
    reason: str


class MarketRefreshOut(BaseModel):
    failed_holdings: list[HoldingRefreshFailureOut] = Field(default_factory=list)
    status: Literal["succeeded", "partial", "failed"]
    refreshed_at: datetime
    prices_created: int
    prices_skipped: int
    prices_failed: int
    fx_created: int
    fx_skipped: int
    warnings: list[str] = Field(default_factory=list)


class MarketProviderStatusOut(BaseModel):
    code: str
    name: str
    markets: list[str]
    freshness: str
    configured: bool
    status: Literal["available", "keyless", "unconfigured", "error"]
    detail: str | None = None
    data_as_of: datetime | None = None


class MarketCatalogStatusOut(BaseModel):
    in_as_of: datetime | None = None
    mf_as_of: datetime | None = None
    in_count: int = 0
    mf_count: int = 0


class MarketStatusOut(BaseModel):
    generated_at: datetime
    providers: list[MarketProviderStatusOut]
    catalog: MarketCatalogStatusOut
    last_refresh_at: datetime | None = None
    warnings: list[str] = Field(default_factory=list)





