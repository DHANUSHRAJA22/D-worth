"""Analytics request/response schemas (Phase 4).

All financial quantities are accepted as decimal strings and serialized as
strings (see app.schemas.common.DecimalInput / DecimalStr) so no binary float
ever crosses the API boundary.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr
from app.schemas.transactions import TransactionOut


class SipFlowItem(BaseModel):
    """One dated SIP cash flow (installments negative, proceeds positive)."""

    model_config = ConfigDict(extra="forbid")

    flow_date: date = Field(..., description="Cash flow date (ISO 8601)")
    amount: DecimalInput = Field(
        ..., description="Signed amount: negative = outflow, positive = inflow"
    )


class SipXirrRequest(BaseModel):
    """Request to compute SIP XIRR from dated installments."""

    model_config = ConfigDict(extra="forbid")

    flows: list[SipFlowItem] = Field(..., min_length=2, max_length=10000)
    guess: DecimalInput | None = Field(
        default=Decimal("0.1"), ge=-Decimal("0.99"), le=Decimal("10")
    )


class SipXirrResponse(BaseModel):
    """SIP XIRR computation result."""

    model_config = ConfigDict(extra="forbid")

    xirr: DecimalStr = Field(
        ..., description="Effective annual rate as decimal fraction (e.g. 0.10 = 10%)"
    )
    xirr_percent: DecimalStr = Field(
        ..., description="Effective annual rate as percentage"
    )


class SipLumpsumEquivalentRequest(BaseModel):
    """Request for the lumpsum equivalent of a SIP program."""

    model_config = ConfigDict(extra="forbid")

    sip_flows: list[SipFlowItem] = Field(..., min_length=2, max_length=10000)
    lumpsum_amount: DecimalInput = Field(
        default=Decimal("0"), ge=0, description="Comparison lumpsum invested at start_date"
    )
    start_date: date = Field(..., description="SIP start / lumpsum date (ISO 8601)")
    end_date: date = Field(..., description="Comparison valuation date (ISO 8601)")


class SipLumpsumEquivalentResponse(BaseModel):
    """SIP lumpsum equivalence result."""

    model_config = ConfigDict(extra="forbid")

    equivalent_lumpsum: DecimalStr = Field(
        ..., description="Lumpsum at start_date with the same terminal value as the SIP"
    )
    sip_terminal_value: DecimalStr
    lumpsum_terminal_value: DecimalStr
    difference: DecimalStr = Field(
        ..., description="sip_terminal_value - lumpsum_terminal_value"
    )


class MfHoldingItem(BaseModel):
    """One MF holding with a category and value."""

    model_config = ConfigDict(extra="forbid")

    category: str = Field(..., min_length=1, max_length=64, description="MF category (e.g. equity, debt, hybrid)")
    value: DecimalInput = Field(..., ge=0, description="Holding value")


class MfAllocationEntryOut(BaseModel):
    """One category line of an MF allocation."""

    model_config = ConfigDict(extra="forbid")

    category: str
    value: DecimalStr
    percent_of_total: DecimalStr


class MfAllocationRequest(BaseModel):
    """Request for category-wise MF allocation."""

    model_config = ConfigDict(extra="forbid")

    holdings: list[MfHoldingItem] = Field(..., max_length=10000)


class MfAllocationResponse(BaseModel):
    """Category-wise MF allocation response."""

    model_config = ConfigDict(extra="forbid")

    total: DecimalStr
    allocations: list[MfAllocationEntryOut]


class CategoryAllocationRequest(BaseModel):
    """Request to group positions by MF category."""

    model_config = ConfigDict(extra="forbid")

    positions: list[MfHoldingItem] = Field(..., max_length=10000)


class CategoryAllocationResponse(BaseModel):
    """Category allocation: category -> total value."""

    model_config = ConfigDict(extra="forbid")

    allocation: dict[str, DecimalStr]


class DividendTransactionItem(BaseModel):
    """One dividend/interest income item."""

    model_config = ConfigDict(extra="forbid")

    trade_date: date
    transaction_type: Literal["dividend", "interest"]
    instrument_id: str | None = Field(
        default=None, description="Instrument id or symbol key for grouping"
    )
    gross_amount: DecimalInput | None = Field(default=None, ge=0)
    net_amount: DecimalInput | None = Field(default=None, ge=0)
    fees_amount: DecimalInput = Field(default=Decimal("0"), ge=0)
    taxes_amount: DecimalInput = Field(default=Decimal("0"), ge=0)


class DividendIncomeRequest(BaseModel):
    """Request for dividend income over a date range."""

    model_config = ConfigDict(extra="forbid")

    transactions: list[DividendTransactionItem] = Field(default_factory=list)
    from_date: date
    to_date: date
    estimated: list[DividendTransactionItem] = Field(
        default_factory=list,
        description="Declared-but-not-received dividends, kept separate from confirmed",
    )


class DividendIncomeResponse(BaseModel):
    """Dividend income split into confirmed vs estimated."""

    model_config = ConfigDict(extra="forbid")

    confirmed: DecimalStr
    estimated: DecimalStr
    total: DecimalStr


class IncomeByAssetEntry(BaseModel):
    """Income grouped by asset/instrument."""

    model_config = ConfigDict(extra="forbid")

    instrument_key: str
    income: DecimalStr


class IncomeByAssetResponse(BaseModel):
    """Dividend/interest income grouped by asset."""

    model_config = ConfigDict(extra="forbid")

    by_asset: list[IncomeByAssetEntry]


class DividendYieldOnCostRequest(BaseModel):
    """Request for dividend yield on cost."""

    model_config = ConfigDict(extra="forbid")

    cost_basis: DecimalInput = Field(..., gt=0, description="Total cost invested")
    dividends: list[DecimalInput] = Field(
        default_factory=list, description="Dividend amounts received"
    )


class DividendYieldOnCostResponse(BaseModel):
    """Dividend yield on cost result."""

    model_config = ConfigDict(extra="forbid")

    yield_on_cost: DecimalStr = Field(..., description="Yield as decimal fraction")
    yield_on_cost_percent: DecimalStr
    total_dividends: DecimalStr
    cost_basis: DecimalStr


class FifoSummaryInput(BaseModel):
    """FIFO lot state input for stock P&L."""

    model_config = ConfigDict(extra="forbid")

    remaining_quantity: DecimalInput = Field(..., ge=0)
    cost_basis_native: DecimalInput = Field(..., ge=0)
    realized_pnl_native: DecimalInput
    average_buy_price: DecimalInput | None = Field(default=None, ge=0)


class StockPositionInput(BaseModel):
    """One stock position for P&L computation."""

    model_config = ConfigDict(extra="forbid")

    instrument_id: str | None = None
    instrument: str | None = None
    quantity: DecimalInput = Field(..., ge=0)
    current_price: DecimalInput = Field(..., ge=0)


class StockPnlRequest(BaseModel):
    """Request for stock-level P&L."""

    model_config = ConfigDict(extra="forbid")

    position: StockPositionInput
    fifo_summary: FifoSummaryInput


class StockPnlResponse(BaseModel):
    """Stock-level P&L result."""

    model_config = ConfigDict(extra="forbid")

    instrument_id: str | None
    instrument: str | None
    quantity: DecimalStr
    cost_basis: DecimalStr
    average_buy_price: OptionalDecimalStr
    market_value: DecimalStr
    unrealized_pnl: DecimalStr
    realized_pnl: DecimalStr
    total_pnl: DecimalStr
    unrealized_pnl_percent: DecimalStr
    total_pnl_percent: DecimalStr


class CorporateActionApplyRequest(BaseModel):
    """Request to apply a corporate action to posted transactions."""

    model_config = ConfigDict(extra="forbid")

    transaction_ids: list[str] = Field(..., min_length=1, max_length=1000)
    ratio: DecimalInput = Field(..., gt=0)
    ex_date: date


class CorporateActionApplyResponse(BaseModel):
    """Corporate action application result."""

    model_config = ConfigDict(extra="forbid")

    replacements: int = Field(..., description="Number of transactions adjusted")
    instrument_id: str | None
    replacement_ids: list[str] = Field(default_factory=list)
