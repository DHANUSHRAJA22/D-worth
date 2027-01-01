"""Corporate action records (Phase 4).

Records splits, reverse splits, bonus issues, dividends, mergers, demergers,
rights issues and other corporate actions declared on instruments, with the
ex-date and ratio. The actions themselves are reference facts; quantity/price
corrections derived from them are applied through the audited supersede
pattern in ``app.services.corporate_actions`` - historical transaction rows
are never silently overwritten.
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
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

CORPORATE_ACTION_TYPES = (
    "split",
    "reverse_split",
    "bonus",
    "dividend",
    "merger",
    "demerger",
    "rights",
    "other",
)


class CorporateAction(Base):
    __tablename__ = "corporate_actions"
    __table_args__ = (
        CheckConstraint(
            "action_type IN ('split','reverse_split','bonus','dividend','merger','demerger','rights','other')",
            name="ck_corporate_actions_action_type",
        ),
        CheckConstraint("ratio IS NULL OR ratio > 0", name="ck_corporate_actions_ratio_positive"),
        Index("ix_corporate_actions_instrument_ex_date", "instrument_id", "ex_date"),
        Index("ix_corporate_actions_user_ex_date", "user_id", "ex_date"),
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
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    ratio: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    ex_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_applied: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
