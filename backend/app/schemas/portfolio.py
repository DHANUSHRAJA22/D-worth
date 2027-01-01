from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ACCOUNT_TYPE_VALUES = (
    "indian_broker",
    "us_broker",
    "mutual_fund_folio",
    "gold_physical",
    "cash",
    "cash_wallet",
    "fixed_deposit",
    "other",
)
ASSET_CLASS_VALUES = (
    "indian_equity",
    "indian_mutual_fund",
    "us_equity",
    "etf",
    "gold_etf",
    "sgb",
    "physical_gold",
    "cash",
    "fixed_deposit",
    "other",
)


def _upper_currency(v: str) -> str:
    v = v.strip().upper()
    if len(v) != 3 or not v.isalpha():
        raise ValueError("Currency must be a 3-letter ISO 4217 code")
    return v


class PortfolioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    base_currency: str = Field(default="INR", min_length=3, max_length=3)
    is_default: bool = False

    _check_currency = field_validator("base_currency")(_upper_currency)


class PortfolioUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    is_default: bool | None = None


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    base_currency: str
    is_default: bool
    created_at: datetime
    updated_at: datetime


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    portfolio_id: uuid.UUID
    account_type: Literal[
        "indian_broker",
        "us_broker",
        "mutual_fund_folio",
        "gold_physical",
        "cash",
        "cash_wallet",
        "fixed_deposit",
        "other",
    ]
    label: str = Field(min_length=1, max_length=200)
    institution_name: str | None = Field(default=None, max_length=200)
    currency: str = Field(min_length=3, max_length=3)
    entry_mode: Literal["automatic", "manual"]

    _check_currency = field_validator("currency")(_upper_currency)


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=200)
    institution_name: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    portfolio_id: uuid.UUID
    account_type: str
    label: str
    institution_name: str | None
    currency: str
    entry_mode: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class InstrumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    asset_class: str
    name: str
    currency: str
    isin: str | None
    exchange: str | None
    ticker: str | None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_")


class DataProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    kind: str
    status: str


class InstrumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_class: Literal["physical_gold", "cash", "fixed_deposit", "other"]
    name: str = Field(min_length=1, max_length=300)
    currency: str = Field(min_length=3, max_length=3)

    _check_currency = field_validator("currency")(_upper_currency)


class ProviderAccountLinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_code: str = Field(min_length=1, max_length=64)
    account_id: uuid.UUID
    external_account_ref: str = Field(min_length=1, max_length=200)


class ProviderAccountLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    provider_code: str
    account_id: uuid.UUID
    external_account_ref: str
    status: str
    created_at: datetime
    updated_at: datetime


class InstrumentProviderRefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instrument_id: uuid.UUID
    provider_code: str
    external_symbol: str
