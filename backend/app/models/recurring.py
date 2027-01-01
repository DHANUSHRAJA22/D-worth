"""Automated recurring engine models (Phase 6).

Tracks recurring rules (SIPs, RDs, subscriptions, daily investments) and
their executions. Executions are idempotent via a unique (rule_id, due_date)
constraint, enabling catch-up execution without duplicates.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    Uuid,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RecurringRule(Base):
    """A recurring investment / payment rule owned by a user."""

    __tablename__ = "recurring_rules"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('sip','recurring_deposit','subscription','daily_investment')",
            name="ck_recurring_rules_kind",
        ),
        CheckConstraint(
            "frequency IN ('daily','weekly','monthly','quarterly','yearly')",
            name="ck_recurring_rules_frequency",
        ),
        CheckConstraint("amount > 0", name="ck_recurring_rules_amount_positive"),
        CheckConstraint(
            "status IN ('active','paused','completed')",
            name="ck_recurring_rules_status",
        ),
        CheckConstraint(
            "currency ~ '^[A-Z]{3}$'", name="ck_recurring_rules_currency_format"
        ),
        CheckConstraint(
            "day_of_month IS NULL OR day_of_month BETWEEN 1 AND 31",
            name="ck_recurring_rules_day_of_month_range",
        ),
        CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="ck_recurring_rules_end_date_after_start",
        ),
        CheckConstraint(
            "next_run_date >= start_date",
            name="ck_recurring_rules_next_run_date_after_start",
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
    kind: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # sip | recurring_deposit | subscription | daily_investment
    frequency: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # daily | weekly | monthly | quarterly | yearly
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    day_of_month: Mapped[int | None] = mapped_column(nullable=True)
    next_run_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active"
    )  # active | paused | completed
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("instruments.id", ondelete="SET NULL"),
        nullable=True,
    )
    symbol: Mapped[str | None] = mapped_column(String(40), nullable=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "accounts.id",
            ondelete="SET NULL",
            name="fk_recurring_rules_account_id_accounts",
        ),
        nullable=True,
    )
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class RecurringExecution(Base):
    """One executed occurrence of a recurring rule. Idempotent per (rule, due_date)."""

    __tablename__ = "recurring_executions"

    __table_args__ = (
        UniqueConstraint(
            "rule_id", "due_date", name="uq_recurring_execution_rule_due_date"
        ),
        CheckConstraint("amount > 0", name="ck_recurring_executions_amount_positive"),
        CheckConstraint(
            "currency ~ '^[A-Z]{3}$'",
            name="ck_recurring_executions_currency_format",
        ),
        CheckConstraint(
            "status IN ('executed','tracked','skipped','failed')",
            name="ck_recurring_executions_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("recurring_rules.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="executed"
    )  # executed | tracked | skipped | failed
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    manual_valuation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "manual_valuations.id",
            ondelete="SET NULL",
            name="fk_recurring_executions_manual_valuation_id_manual_valuations",
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
