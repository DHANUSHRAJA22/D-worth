from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DecimalInput, OptionalDecimalStr, DecimalStr


def _upper_currency(v: str) -> str:
    v = v.strip().upper()
    if len(v) != 3 or not v.isalpha():
        raise ValueError("Currency must be a 3-letter ISO 4217 code")
    return v


class ManualValuationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID
    instrument_id: uuid.UUID | None = None
    valuation_date: date
    value_amount: DecimalInput = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)
    quantity: DecimalInput | None = Field(default=None, ge=0)
    quantity_unit: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=1000)

    _check_currency = field_validator("currency")(_upper_currency)

    @field_validator("quantity_unit")
    @classmethod
    def _strip_unit(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class ManualValuationSupersede(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valuation_date: date
    value_amount: DecimalInput = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)
    quantity: DecimalInput | None = Field(default=None, ge=0)
    quantity_unit: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=1000)

    _check_currency = field_validator("currency")(_upper_currency)

    @field_validator("quantity_unit")
    @classmethod
    def _strip_unit(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class ManualValuationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    account_id: uuid.UUID
    instrument_id: uuid.UUID | None
    valuation_date: date
    value_amount: DecimalStr
    currency: str
    quantity: OptionalDecimalStr
    quantity_unit: str | None
    source_kind: str
    freshness: str
    entered_by: uuid.UUID
    note: str | None
    status: str
    supersedes_id: uuid.UUID | None
    created_at: datetime
