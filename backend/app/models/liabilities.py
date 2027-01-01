"""Liability / loan models (Phase 6).

Tracks loans and credit liabilities so true Net Worth can be computed as
Total Assets − Total Liabilities, with EMI outflow and payoff progress.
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
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Liability(Base):
    """A loan, credit card or other liability held by the user."""

    __tablename__ = "liabilities"
    __table_args__ = (
        CheckConstraint(
            "liability_type IN ('home_loan','car_loan','personal_loan',"
            "'education_loan','credit_card','other')",
            name="ck_liabilities_liability_type",
        ),
        CheckConstraint("status IN ('active','closed')", name="ck_liabilities_status"),
        CheckConstraint(
            "principal_outstanding > 0",
            name="ck_liabilities_principal_outstanding_positive",
        ),
        CheckConstraint(
            "interest_rate_annual >= 0",
            name="ck_liabilities_interest_rate_non_negative",
        ),
        CheckConstraint(
            "emi_amount >= 0", name="ck_liabilities_emi_amount_non_negative"
        ),
        CheckConstraint(
            "emi_day_of_month IS NULL OR emi_day_of_month BETWEEN 1 AND 31",
            name="ck_liabilities_emi_day_of_month_range",
        ),
        CheckConstraint(
            "remaining_months IS NULL OR remaining_months > 0",
            name="ck_liabilities_remaining_months_positive",
        ),
        CheckConstraint(
            "currency ~ '^[A-Z]{3}$'", name="ck_liabilities_currency_format"
        ),
        CheckConstraint(
            "original_principal IS NULL OR "
            "(original_principal > 0 AND original_principal >= principal_outstanding)",
            name="ck_liabilities_original_principal_valid",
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
    liability_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # home_loan | car_loan | personal_loan | education_loan | credit_card | other
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    principal_outstanding: Mapped[Decimal] = mapped_column(
        Numeric(20, 4), nullable=False
    )
    original_principal: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4), nullable=True
    )
    interest_rate_annual: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), nullable=False, default=0
    )
    emi_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4), nullable=False, default=0
    )
    emi_day_of_month: Mapped[int | None] = mapped_column(nullable=True)
    remaining_months: Mapped[int | None] = mapped_column(nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active"
    )  # active | closed
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
