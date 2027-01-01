"""Investment goal models (Phase 4).

Tracks user-defined financial goals with target amount, target date and an
assumed rate of return; progress and required-SIP maths live in
``app.services.goals`` using exact Decimal arithmetic.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("target_amount > 0", name="ck_goals_target_amount_positive"),
        CheckConstraint("current_value >= 0", name="ck_goals_current_value_non_negative"),
        Index("ix_goals_user_active", "user_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=False
    )
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    current_value: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    # Annual expected return as a decimal fraction (e.g. 0.08 = 8%).
    assumed_return: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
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

# ---------------------------------------------------------------------------
# Phase 5: financial goals (versioned goal tracking)
# ---------------------------------------------------------------------------

class FinancialGoal(Base):
    """A user-owned financial goal with a target amount and target date."""

    __tablename__ = "financial_goals"
    __table_args__ = (
        CheckConstraint(
            "target_amount > 0",
            name="ck_financial_goals_target_positive",
        ),
        CheckConstraint(
            "current_amount >= 0",
            name="ck_financial_goals_current_non_negative",
        ),
        CheckConstraint(
            "goal_type IN ('retirement','house','education','emergency','other')",
            name="ck_financial_goals_goal_type",
        ),
        CheckConstraint(
            "status IN ('active','achieved','paused','abandoned')",
            name="ck_financial_goals_status",
        ),
        Index("ix_financial_goals_user_status", "user_id", "status"),
        Index("ix_financial_goals_user_created", "user_id", "created_at"),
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
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=False
    )
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    current_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    goal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    monthly_contribution: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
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


class GoalContribution(Base):
    """A contribution toward a financial goal."""

    __tablename__ = "goal_contributions"
    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_goal_contributions_amount_positive",
        ),
        Index("ix_goal_contributions_goal_date", "goal_id", "contribution_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    goal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("financial_goals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=False
    )
    contribution_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
