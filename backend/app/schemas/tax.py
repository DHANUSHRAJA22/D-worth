"""Pydantic contracts for the Phase 5 tax rules engine.

All monetary values are serialized as decimal strings (never floats).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.decimals import ensure_decimal
from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr


def _validate_financial_year(value: str) -> str:
    import re

    v = value.strip()
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", v):
        raise ValueError("financial_year must be in YYYY-YY format (e.g. 2025-26)")
    return v


RuleTypeLiteral = Literal[
    "stcg_ltcg_threshold",
    "stcg_rate",
    "ltcg_rate",
    "ltcg_exemption",
    "dividend_tax_rate",
    "surcharge_rate",
    "cess_rate",
]

RuleTypeEnumLiteral = Literal["threshold", "rate", "exemption_amount"]


class TaxRuleVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    financial_year: str
    effective_from: date
    effective_to: date | None = None
    asset_class: str
    rule_type: str
    rule_value: DecimalStr
    rule_type_enum: str
    is_active: bool
    created_at: str


class TaxRuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str
    effective_from: date
    effective_to: date | None = None
    asset_class: str
    rule_type: RuleTypeLiteral
    rule_value: DecimalInput = Field(ge=0)
    rule_type_enum: RuleTypeEnumLiteral

    _check_fy = field_validator("financial_year")(_validate_financial_year)

    @field_validator("rule_value", mode="after")
    @classmethod
    def _check_value(cls, v: Decimal) -> Decimal:
        ensure_decimal(v)
        if v < 0:
            raise ValueError("rule_value must be >= 0")
        return v


class TaxRuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_from: date | None = None
    effective_to: date | None = None
    asset_class: str | None = None
    rule_type: RuleTypeLiteral | None = None
    rule_value: DecimalInput | None = Field(default=None, ge=0)
    rule_type_enum: RuleTypeEnumLiteral | None = None
    is_active: bool | None = None


class StcgLtcgRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gain_amount: DecimalInput
    asset_class: str
    holding_period_days: int = Field(ge=0)
    financial_year: str

    _check_fy = field_validator("financial_year")(_validate_financial_year)


class StcgLtcgResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str
    asset_class: str
    holding_period_days: int
    threshold_days: int | None
    classification: Literal["stcg", "ltcg", "unclassified"]
    gain_amount: DecimalStr
    is_estimate: bool = True


class CapitalGainsTaxRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gain_amount: DecimalInput
    asset_class: str
    holding_period_days: int = Field(ge=0)
    financial_year: str

    _check_fy = field_validator("financial_year")(_validate_financial_year)


class CapitalGainsTaxResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str
    asset_class: str
    holding_period_days: int
    classification: Literal["stcg", "ltcg"]
    threshold_days: int | None
    taxable_gain: DecimalStr
    rate: DecimalStr
    tax_before_cess: DecimalStr
    surcharge: DecimalStr
    cess: DecimalStr
    tax_payable: DecimalStr
    is_estimate: bool = True
    disclaimer: str


class DividendTaxRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dividend_amount: DecimalInput
    financial_year: str

    _check_fy = field_validator("financial_year")(_validate_financial_year)


class DividendTaxResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str
    dividend_amount: DecimalStr
    rate: DecimalStr
    tax_payable: DecimalStr
    is_estimate: bool = True
    disclaimer: str


class TaxReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_date: date
    to_date: date
    financial_year: str
    portfolio_id: str | None = Field(default=None, description="UUID of portfolio")

    _check_fy = field_validator("financial_year")(_validate_financial_year)

    @field_validator("to_date")
    @classmethod
    def _check_dates(cls, v: date, info) -> date:
        from_date = info.data.get("from_date") if info.data else None
        if from_date is not None and v < from_date:
            raise ValueError("to_date must be on or after from_date")
        return v


class TaxLineItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_date: date
    instrument_id: str | None = None
    symbol: str | None = None
    asset_class: str | None = None
    transaction_type: str
    gain_amount: OptionalDecimalStr
    holding_period_days: int | None
    classification: Literal["stcg", "ltcg", "dividend", "unclassified"] | None = None
    tax_payable: OptionalDecimalStr


class TaxReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str
    from_date: date
    to_date: date
    total_stcg_gain: DecimalStr
    total_ltcg_gain: DecimalStr
    total_dividend: DecimalStr
    total_stcg_tax: DecimalStr
    total_ltcg_tax: DecimalStr
    total_dividend_tax: DecimalStr
    total_tax_payable: DecimalStr
    line_items: list[TaxLineItemOut]
    is_estimate: bool = True
    disclaimer: str