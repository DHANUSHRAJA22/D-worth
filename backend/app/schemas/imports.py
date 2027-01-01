"""Schemas for broker portfolio imports (Zerodha, Groww, INDmoney, Binance, Generic).

Supports both ``.csv`` text/file and ``.xlsx`` (including password-protected Groww exports).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr

ImportFormat = Literal["auto", "generic", "zerodha", "groww", "indmoney", "binance"]
StatementKind = Literal["tradebook", "holdings_snapshot"]


class ImportPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv_text: str = Field(min_length=1, max_length=2_000_000)
    source_format: ImportFormat = "auto"
    default_trade_date: date | None = None


class ImportRowOut(BaseModel):
    row_number: int
    symbol: str
    name: str | None = None
    isin: str | None = None
    asset_class: str
    exchange: str | None = None
    transaction_type: str
    trade_date: date
    quantity: DecimalStr
    unit_price: DecimalStr
    fees_amount: DecimalStr
    currency: str
    fingerprint: str
    status: Literal["ready", "duplicate", "skipped", "error"]
    resolution: str | None = None
    error: str | None = None


class ImportPreviewOut(BaseModel):
    detected_format: str
    statement_kind: StatementKind = "tradebook"
    file_kind: str = "csv"
    sheet_name: str | None = None
    total_rows: int
    ready_count: int
    duplicate_count: int
    skipped_count: int = 0
    error_count: int
    warnings: list[str] = Field(default_factory=list)
    rows: list[ImportRowOut]


class ImportCommitOut(BaseModel):
    detected_format: str
    statement_kind: StatementKind = "tradebook"
    imported_count: int
    skipped_duplicates: int
    skipped_count: int = 0
    error_count: int
    accounts_created: int
    instruments_created: int
    provider_refs_attached: int = 0
    sample_errors: list[str]
    warnings: list[str]
