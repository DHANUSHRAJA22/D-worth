"""Pydantic schemas for the Financial Command Calendar."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CalendarEventType = Literal[
    "sip",
    "emi",
    "card_statement",
    "card_due",
    "fd_maturity",
    "rd_installment",
    "salary_income",
    "insurance",
    "tax",
    "custom",
]

CalendarEventStatus = Literal[
    "upcoming",
    "due_today",
    "due_soon",
    "overdue",
    "paid",
    "skipped",
    "cancelled",
]

CalendarFrequency = Literal["once", "weekly", "monthly", "quarterly", "yearly"]

DayBankingStatusKind = Literal[
    "working",
    "sunday",
    "second_saturday",
    "fourth_saturday",
    "bank_holiday",
    "public_holiday",
]


class BankDayStatusOut(BaseModel):
    date: date
    is_bank_working: bool
    is_trading_day: bool
    kind: DayBankingStatusKind
    label: str
    holiday_names: list[str] = Field(default_factory=list)
    trading_holiday_names: list[str] = Field(default_factory=list)


class CalendarEventOut(BaseModel):
    occurrence_key: str
    stored_event_id: uuid.UUID | None = None
    source_type: str | None = None
    source_record_id: uuid.UUID | None = None
    source_route: str | None = None
    event_type: CalendarEventType
    title: str
    institution: str | None = None
    description: str | None = None
    event_date: date
    amount: Decimal | None = None
    currency: str = "INR"
    is_income: bool = False
    is_investment: bool = False
    frequency: str | None = None
    status: CalendarEventStatus
    is_auto_generated: bool = True
    reminder_days_before: list[int] = Field(default_factory=list)
    notes: str | None = None
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class CalendarSummaryOut(BaseModel):
    horizon_days: int
    upcoming_payments_count: int
    overdue_count: int
    due_today_count: int
    total_upcoming_outflow: Decimal
    upcoming_sip_investments: Decimal
    upcoming_emis: Decimal
    credit_card_bills_due: Decimal
    upcoming_income: Decimal


class CalendarInsightOut(BaseModel):
    id: str
    tone: Literal["info", "warning", "alert", "positive"]
    message: str


class CalendarResponseOut(BaseModel):
    start_date: date
    end_date: date
    banking_state: str
    events: list[CalendarEventOut]
    bank_days: list[BankDayStatusOut]
    summary: CalendarSummaryOut
    insights: list[CalendarInsightOut]


class CalendarEventCreate(BaseModel):
    event_type: CalendarEventType = "custom"
    title: str = Field(min_length=1, max_length=200)
    institution: str | None = Field(default=None, max_length=140)
    description: str | None = None
    event_date: date
    amount: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    is_income: bool = False
    frequency: CalendarFrequency = "once"
    reminder_days_before: list[int] | None = None
    notes: str | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be blank")
        return s

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, v: str) -> str:
        return v.strip().upper()


class CalendarEventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    institution: str | None = Field(default=None, max_length=140)
    description: str | None = None
    event_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    is_income: bool | None = None
    frequency: CalendarFrequency | None = None
    status: CalendarEventStatus | None = None
    reminder_days_before: list[int] | None = None
    notes: str | None = None


class OccurrenceStatusUpdate(BaseModel):
    source_type: str | None = None
    source_record_id: uuid.UUID | None = None
    event_type: CalendarEventType
    title: str
    institution: str | None = None
    event_date: date
    amount: Decimal | None = Field(default=None, ge=0)
    currency: str = "INR"
    is_income: bool = False
    status: Literal["paid", "skipped", "cancelled", "upcoming"]
    notes: str | None = None
    reminder_days_before: list[int] | None = None


class CalendarPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    banking_state: str
    reminder_defaults: dict[str, list[int]]
    available_states: list[str] = Field(default_factory=list)
    updated_at: datetime | None = None


class CalendarPreferenceUpdate(BaseModel):
    banking_state: str | None = Field(default=None, min_length=2, max_length=64)
    reminder_defaults: dict[str, list[int]] | None = None


class CalendarBadgeOut(BaseModel):
    attention_count: int
    overdue_count: int
    due_soon_count: int
