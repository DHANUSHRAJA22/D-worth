"""Pydantic contracts for Phase 5 report generation and export.

All monetary values are serialized as decimal strings (never floats).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr

ReportFormatLiteral = Literal["csv", "xlsx", "pdf"]


# ---------------------------------------------------------------------------
# Common report request
# ---------------------------------------------------------------------------


class ReportRangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_date: date
    to_date: date
    portfolio_id: str | None = Field(default=None, description="UUID of portfolio")

    @field_validator("to_date")
    @classmethod
    def _check_dates(cls, v: date, info) -> date:
        from_date = info.data.get("from_date") if info.data else None
        if from_date is not None and v < from_date:
            raise ValueError("to_date must be on or after from_date")
        return v


class ReportFormatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: ReportFormatLiteral = Field(default="csv")


# ---------------------------------------------------------------------------
# Report result metadata (shared shape)
# ---------------------------------------------------------------------------


class ReportSummaryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: str
    generated_at: str
    from_date: date | None = None
    to_date: date | None = None
    portfolio_id: str | None = None
    financial_year: str | None = None
    is_estimate: bool = True
    disclaimer: str | None = None


# ---------------------------------------------------------------------------
# Holdings report
# ---------------------------------------------------------------------------


class HoldingLineOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: str | None = None
    account_label: str | None = None
    instrument_id: str | None = None
    instrument_name: str | None = None
    symbol: str | None = None
    asset_class: str | None = None
    quantity: OptionalDecimalStr
    currency: str | None = None
    native_value: OptionalDecimalStr
    value_inr: OptionalDecimalStr
    cost_basis_inr: OptionalDecimalStr
    unrealized_pnl_inr: OptionalDecimalStr
    status: str | None = None
    is_stale: bool = False


class HoldingsReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    total_value_inr: DecimalStr
    holdings: list[HoldingLineOut]


# ---------------------------------------------------------------------------
# Transaction report
# ---------------------------------------------------------------------------


class TransactionLineOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_date: date
    transaction_type: str
    instrument_name: str | None = None
    symbol: str | None = None
    asset_class: str | None = None
    quantity: OptionalDecimalStr
    unit_price: OptionalDecimalStr
    gross_amount: OptionalDecimalStr
    fees_amount: DecimalStr
    taxes_amount: DecimalStr
    net_amount: OptionalDecimalStr
    currency: str | None = None
    status: str


class TransactionReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    total_transactions: int
    total_gross: DecimalStr
    total_fees: DecimalStr
    total_taxes: DecimalStr
    transactions: list[TransactionLineOut]


# ---------------------------------------------------------------------------
# Realized / unrealized P&L reports
# ---------------------------------------------------------------------------


class PnlReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    realized_pnl_inr: DecimalStr
    unrealized_pnl_inr: DecimalStr
    dividends_inr: DecimalStr
    total_return_inr: DecimalStr
    invested_inr: DecimalStr
    current_value_inr: DecimalStr


# ---------------------------------------------------------------------------
# XIRR / TWR report
# ---------------------------------------------------------------------------


class XirrTwrReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    xirr: OptionalDecimalStr
    xirr_percent: OptionalDecimalStr
    twr: OptionalDecimalStr
    twr_percent: OptionalDecimalStr
    date_range_days: int | None = None


# ---------------------------------------------------------------------------
# Dividend income report
# ---------------------------------------------------------------------------


class DividendIncomeReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    total_dividend_income_inr: DecimalStr
    by_asset_class: list[dict]


# ---------------------------------------------------------------------------
# Asset allocation report
# ---------------------------------------------------------------------------


class AssetAllocationLineOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_class: str
    total_inr: DecimalStr
    allocation_pct: OptionalDecimalStr
    position_count: int


class AssetAllocationReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    total_inr: DecimalStr
    allocation: list[AssetAllocationLineOut]


# ---------------------------------------------------------------------------
# Benchmark report
# ---------------------------------------------------------------------------


class BenchmarkReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    benchmark_code: str | None = None
    portfolio_return_pct: OptionalDecimalStr
    benchmark_return_pct: OptionalDecimalStr
    relative_performance_pct: OptionalDecimalStr
    growth_pairs: list[dict] = []


# ---------------------------------------------------------------------------
# Tax report
# ---------------------------------------------------------------------------


class TaxReportLineOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_date: date
    instrument_id: str | None = None
    symbol: str | None = None
    asset_class: str | None = None
    transaction_type: str
    gain_amount: OptionalDecimalStr
    holding_period_days: int | None = None
    classification: Literal["stcg", "ltcg", "dividend", "unclassified"] | None = None
    tax_payable: OptionalDecimalStr


class TaxReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: ReportSummaryOut
    total_stcg_gain: DecimalStr
    total_ltcg_gain: DecimalStr
    total_dividend: DecimalStr
    total_stcg_tax: DecimalStr
    total_ltcg_tax: DecimalStr
    total_dividend_tax: DecimalStr
    total_tax_payable: DecimalStr
    line_items: list[TaxReportLineOut]


# ---------------------------------------------------------------------------
# Export response
# ---------------------------------------------------------------------------


class ExportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: str
    filename: str
    content_type: str
    size_bytes: int
    note: str | None = None
