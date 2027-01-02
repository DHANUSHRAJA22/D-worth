"""Financial Command Calendar models.

Stores manually created financial calendar events (FD maturity, insurance,
tax, salary/income), user payment-status overrides for auto-generated
occurrences (SIPs, EMIs, credit card dues), user banking state preferences,
and cached Indian RBI/state bank holidays.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class FinancialCalendarEvent(Base):
    """Manual financial event or completion/reminder state for a source occurrence."""

    __tablename__ = "financial_calendar_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('sip','emi','card_statement','card_due','fd_maturity',"
            "'rd_installment','salary_income','insurance','tax','custom')",
            name="ck_fin_cal_events_event_type",
        ),
        CheckConstraint(
            "status IN ('upcoming','due_today','due_soon','overdue','paid','skipped','cancelled')",
            name="ck_fin_cal_events_status",
        ),
        CheckConstraint(
            "amount IS NULL OR amount >= 0",
            name="ck_fin_cal_events_amount_non_negative",
        ),
        CheckConstraint(
            "frequency IS NULL OR frequency IN ('once','weekly','monthly','quarterly','yearly')",
            name="ck_fin_cal_events_frequency",
        ),
        UniqueConstraint(
            "user_id",
            "source_type",
            "source_record_id",
            "event_date",
            name="uq_fin_cal_events_source_occurrence",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    institution: Mapped[str | None] = mapped_column(String(140), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    is_income: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    frequency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="upcoming", server_default="upcoming"
    )
    is_auto_generated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    reminder_days_before: Mapped[list[int] | None] = mapped_column(
        JSON, nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class BankHoliday(Base):
    """Cached Indian RBI / State bank holidays and market closures."""

    __tablename__ = "bank_holidays"
    __table_args__ = (
        CheckConstraint(
            "holiday_type IN ('bank_holiday','public_holiday','trading_holiday')",
            name="ck_bank_holidays_holiday_type",
        ),
        UniqueConstraint(
            "holiday_date", "state", "name", name="uq_bank_holidays_date_state_name"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[str] = mapped_column(
        String(64), nullable=False, default="ALL", server_default="ALL", index=True
    )
    holiday_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="bank_holiday"
    )
    source_url: Mapped[str | None] = mapped_column(String(400), nullable=True)
    last_verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CalendarPreference(Base):
    """Per-user banking state and reminder preferences."""

    __tablename__ = "calendar_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    banking_state: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Tamil Nadu", server_default="Tamil Nadu"
    )
    reminder_defaults: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {
            "card_due": [3, 1],
            "emi": [3],
            "sip": [1],
            "insurance": [7],
            "fd_maturity": [15],
        },
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
