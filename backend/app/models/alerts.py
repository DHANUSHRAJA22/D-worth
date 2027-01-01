"""Alert models for in-app price, pct-change, drawdown, allocation-drift and maturity reminders (Phase 4).

Notifications are in-app only; email/Telegram/WhatsApp delivery is deferred
by product decision. Every alert is user-scoped.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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

ALERT_TYPES = (
    "price_threshold",
    "pct_change",
    "drawdown",
    "allocation_drift",
    "maturity_reminder",
)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "alert_type IN ('price_threshold','pct_change','drawdown','allocation_drift','maturity_reminder')",
            name="ck_alerts_alert_type",
        ),
        # Price thresholds must carry a positive threshold value.
        CheckConstraint(
            "alert_type <> 'price_threshold' OR threshold_value > 0",
            name="ck_alerts_price_threshold_positive",
        ),
        Index("ix_alerts_user_active", "user_id", "is_active"),
        Index("ix_alerts_instrument", "instrument_id"),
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
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    alert_type: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold_value: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=False
    )
    current_value: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AlertNotification(Base):
    __tablename__ = "alert_notifications"
    __table_args__ = (
        # In-app only per product decision; no email/Telegram/WhatsApp channels.
        CheckConstraint(
            "notification_type = 'in_app'", name="ck_alert_notifications_type_in_app"
        ),
        Index("ix_alert_notifications_alert_unread", "alert_id", "is_read"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    alert_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("alerts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    notification_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="in_app", server_default="in_app"
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_read: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
