from __future__ import annotations

import uuid
from datetime import date, datetime

from decimal import Decimal

from pydantic import BaseModel

from app.schemas.common import DecimalStr, OptionalDecimalStr


class PriceProvenanceOut(BaseModel):
    value: DecimalStr
    price_kind: str
    source: str
    as_of: datetime
    fetched_at: datetime
    freshness: str


class FxProvenanceOut(BaseModel):
    source: str
    rate: DecimalStr
    as_of: date
    freshness: str
    base_currency: str
    quote_currency: str


class PositionValuationOut(BaseModel):
    account_id: uuid.UUID
    account_label: str
    account_type: str
    entry_mode: str
    holding_source: str  # ledger | snapshot | manual
    holding_as_of: date | None = None
    instrument_id: uuid.UUID | None
    instrument_name: str | None
    symbol: str | None = None
    asset_class: str | None
    quantity: OptionalDecimalStr
    quantity_unit: str | None
    currency: str
    native_value: OptionalDecimalStr
    value_inr: OptionalDecimalStr
    status: str  # priced | unpriced | unconvertible
    is_manual: bool
    is_user_entered: bool = False
    is_stale: bool = False
    average_buy_price: OptionalDecimalStr = None
    cost_basis_inr: OptionalDecimalStr = None
    unrealized_pnl_inr: OptionalDecimalStr = None
    unrealized_pnl_pct: OptionalDecimalStr = None
    realized_pnl_inr: OptionalDecimalStr = None
    dividends_inr: OptionalDecimalStr = None
    manual_valuation_id: uuid.UUID | None = None
    manual_valuation_date: date | None = None
    price: PriceProvenanceOut | None = None
    fx: FxProvenanceOut | None = None
    warning: str | None = None


class AssetClassBreakdownOut(BaseModel):
    asset_class: str
    total_inr: DecimalStr
    allocation_pct: OptionalDecimalStr = None
    total_is_partial: bool
    position_count: int
    manual_count: int
    stale_count: int
    unpriced_count: int
    unconvertible_count: int


class AccountBreakdownOut(BaseModel):
    account_id: uuid.UUID
    account_label: str
    account_type: str
    entry_mode: str
    total_inr: DecimalStr
    allocation_pct: OptionalDecimalStr = None
    total_is_partial: bool
    position_count: int
    manual_count: int
    stale_count: int
    unpriced_count: int
    unconvertible_count: int


class UnconvertedReturnOut(BaseModel):
    account_id: uuid.UUID
    instrument_id: uuid.UUID
    currency: str
    realized_pnl_native: DecimalStr
    dividends_native: DecimalStr


class ValuationOut(BaseModel):
    generated_at: datetime
    valuation_date: date
    reporting_currency: str = "INR"
    total_inr: DecimalStr
    invested_inr: DecimalStr = Decimal("0.0000")
    unrealized_pnl_inr: DecimalStr = Decimal("0.0000")
    unrealized_pnl_pct: OptionalDecimalStr = None
    realized_pnl_inr: DecimalStr = Decimal("0.0000")
    dividends_inr: DecimalStr = Decimal("0.0000")
    total_return_inr: DecimalStr = Decimal("0.0000")
    return_is_partial: bool = False
    unconverted_returns: list[UnconvertedReturnOut] = []
    total_is_partial: bool
    stale_count: int = 0
    unpriced_count: int
    unconvertible_count: int
    warnings: list[str]
    positions: list[PositionValuationOut]
    by_asset_class: list[AssetClassBreakdownOut] = []
    by_account: list[AccountBreakdownOut] = []


class ValuationHistoryPointOut(BaseModel):
    valuation_date: date
    total_inr: DecimalStr
    total_is_partial: bool
    stale_count: int
    unpriced_count: int
    unconvertible_count: int


class ValuationHistoryOut(BaseModel):
    reporting_currency: str = "INR"
    from_date: date
    to_date: date
    points: list[ValuationHistoryPointOut]
