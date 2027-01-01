from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.decimals import PrecisionError, validate_numeric
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr

ManualTxnType = Literal[
    "buy", "sell", "dividend", "interest", "bonus", "transfer_in", "transfer_out"
]
ManualAssetClass = Literal[
    "indian_equity",
    "indian_mutual_fund",
    "us_equity",
    "etf",
    "gold_etf",
    "sgb",
    "other",
]


def _upper_currency(v: str) -> str:
    v = v.strip().upper()
    if len(v) != 3 or not v.isalpha():
        raise ValueError("Currency must be a 3-letter ISO 4217 code")
    return v


def _upper_opt(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip().upper()
    return v or None


def _normalize_symbol(v: str) -> str:
    v = v.strip().upper()
    if not v:
        raise ValueError("Symbol must not be empty")
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in v):
        raise ValueError("Symbol must not contain whitespace or control characters")
    return v


def _not_future_date(v: date) -> date:
    if v > datetime.now(timezone.utc).date():
        raise ValueError("trade_date must not be in the future")
    return v


def _validate_decimal_field(
    value: Decimal | None, cls_name: str, field_name: str
) -> Decimal | None:
    if value is None:
        return None
    try:
        return validate_numeric(value, cls_name, field=field_name)
    except PrecisionError as exc:
        raise ValueError(str(exc)) from exc


class ManualTransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID
    symbol: str = Field(min_length=1, max_length=64)
    instrument_name: str | None = Field(default=None, max_length=300)
    asset_class: ManualAssetClass
    exchange: str | None = Field(default=None, max_length=32)
    transaction_type: ManualTxnType
    trade_date: date
    quantity: DecimalInput | None = Field(default=None, ge=0)
    unit_price: DecimalInput | None = Field(default=None, ge=0)
    gross_amount: DecimalInput | None = Field(default=None, ge=0)
    fees_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    taxes_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    currency: str = Field(min_length=3, max_length=3)

    _check_currency = field_validator("currency")(_upper_currency)
    _check_symbol = field_validator("symbol")(_normalize_symbol)
    _check_exchange = field_validator("exchange")(_upper_opt)
    _check_trade_date = field_validator("trade_date")(_not_future_date)

    @field_validator("quantity", mode="after")
    @classmethod
    def _check_qty(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal_field(v, "quantity", "quantity")

    @field_validator("unit_price", mode="after")
    @classmethod
    def _check_price(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal_field(v, "price", "unit_price")

    @field_validator("gross_amount", mode="after")
    @classmethod
    def _check_gross(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal_field(v, "money", "gross_amount")

    @field_validator("fees_amount", "taxes_amount", mode="after")
    @classmethod
    def _check_fee_tax(cls, v: Decimal) -> Decimal:
        out = _validate_decimal_field(v, "money", "fees_amount")
        assert out is not None
        return out


class ManualTransactionSupersede(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_date: date | None = None
    quantity: DecimalInput | None = Field(default=None, ge=0)
    unit_price: DecimalInput | None = Field(default=None, ge=0)
    gross_amount: DecimalInput | None = Field(default=None, ge=0)
    fees_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    taxes_amount: DecimalInput = Field(default=Decimal("0"), ge=0)

    @field_validator("trade_date")
    @classmethod
    def _check_trade_date(cls, v: date | None) -> date | None:
        return _not_future_date(v) if v is not None else None

    @field_validator("quantity", mode="after")
    @classmethod
    def _check_qty(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal_field(v, "quantity", "quantity")

    @field_validator("unit_price", mode="after")
    @classmethod
    def _check_price(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal_field(v, "price", "unit_price")

    @field_validator("gross_amount", mode="after")
    @classmethod
    def _check_gross(cls, v: Decimal | None) -> Decimal | None:
        return _validate_decimal_field(v, "money", "gross_amount")

    @field_validator("fees_amount", "taxes_amount", mode="after")
    @classmethod
    def _check_fee_tax(cls, v: Decimal) -> Decimal:
        out = _validate_decimal_field(v, "money", "fees_amount")
        assert out is not None
        return out


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    account_id: uuid.UUID
    instrument_id: uuid.UUID | None
    instrument_name: str | None = None
    symbol: str | None = None
    transaction_type: str
    trade_date: date
    quantity: OptionalDecimalStr
    unit_price: OptionalDecimalStr
    unit_price_source: str | None = None
    unit_price_as_of: date | None = None
    exchange: str | None = None
    asset_class: str | None = None
    gross_amount: OptionalDecimalStr
    fees_amount: DecimalStr
    taxes_amount: DecimalStr
    net_amount: OptionalDecimalStr
    currency: str
    provider_code: str | None
    status: str
    supersedes_transaction_id: uuid.UUID | None
    is_user_entered: bool = False
    created_at: datetime
