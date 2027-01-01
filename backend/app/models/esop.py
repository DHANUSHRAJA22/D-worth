"""ESOP grant models (Phase 6).

Tracks employee stock option / RSU grants, distinguishing vested shares
(which contribute to Net Worth) from unvested shares (shown separately so
Net Worth is never overstated).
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


class EsopGrant(Base):
    """An employee stock option or RSU grant (e.g. Qualcomm QCOM)."""

    __tablename__ = "esop_grants"
    __table_args__ = (
        CheckConstraint(
            "grant_type IN ('rsu','option')",
            name="ck_esop_grants_grant_type",
        ),
        CheckConstraint(
            "total_shares > 0", name="ck_esop_grants_total_shares_positive"
        ),
        CheckConstraint(
            "vested_shares >= 0",
            name="ck_esop_grants_vested_shares_non_negative",
        ),
        CheckConstraint(
            "vested_shares <= total_shares",
            name="ck_esop_grants_vested_shares_le_total",
        ),
        CheckConstraint(
            "exercise_price_usd IS NULL OR exercise_price_usd >= 0",
            name="ck_esop_grants_exercise_price_non_negative",
        ),
        CheckConstraint(
            "(grant_type = 'option' AND exercise_price_usd IS NOT NULL) "
            "OR grant_type = 'rsu'",
            name="ck_esop_grants_option_exercise_price_required",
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
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    grant_type: Mapped[str] = mapped_column(String(20), nullable=False)
    total_shares: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    vested_shares: Mapped[Decimal] = mapped_column(
        Numeric(20, 4), nullable=False, default=0
    )
    exercise_price_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4), nullable=True
    )
    grant_date: Mapped[date] = mapped_column(Date, nullable=False)
    vest_schedule_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
