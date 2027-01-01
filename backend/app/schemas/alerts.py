"""Alert schemas (Phase 4). In-app notifications only."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalInput, DecimalStr


ALERT_TYPE_VALUES = Literal[
    "price_threshold", "pct_change", "drawdown", "allocation_drift", "maturity_reminder"
]


class AlertOut(BaseModel):
    """Alert output."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    instrument_id: str | None
    alert_type: ALERT_TYPE_VALUES
    threshold_value: DecimalStr
    current_value: DecimalStr | None
    is_active: bool
    created_at: datetime
    triggered_at: datetime | None


class AlertCreate(BaseModel):
    """Request to create an in-app alert."""

    model_config = ConfigDict(extra="forbid")

    instrument_id: str | None = None
    alert_type: ALERT_TYPE_VALUES
    threshold_value: DecimalInput = Field(..., gt=0)


class AlertUpdate(BaseModel):
    """Request to update an alert (is_active / threshold)."""

    model_config = ConfigDict(extra="forbid")

    instrument_id: str | None = None
    alert_type: ALERT_TYPE_VALUES | None = None
    threshold_value: DecimalInput | None = Field(default=None, gt=0)
    is_active: bool | None = None


class AlertDismiss(BaseModel):
    """Alert dismissal response."""

    model_config = ConfigDict(extra="forbid")

    id: str
    is_active: bool


class AlertCheckRequest(BaseModel):
    """Request to run alert checks against latest prices."""

    model_config = ConfigDict(extra="forbid")

    current_prices: dict[str, DecimalInput] = Field(
        ..., description="Instrument id -> latest price"
    )
    previous_prices: dict[str, DecimalInput] = Field(
        default_factory=dict, description="Instrument id -> previous price (for pct_change alerts)"
    )
    current_allocation: dict[str, DecimalInput] = Field(
        default_factory=dict, description="Asset/allocation key -> current fraction"
    )
    target_allocation: dict[str, DecimalInput] = Field(
        default_factory=dict, description="Asset/allocation key -> target fraction"
    )


class TriggeredAlertOut(BaseModel):
    """One triggered alert with its check result."""

    model_config = ConfigDict(extra="forbid")

    alert_id: str
    current_value: DecimalStr
    message: str


class AlertCheckResponse(BaseModel):
    """Alert check result."""

    model_config = ConfigDict(extra="forbid")

    triggered: list[TriggeredAlertOut]


class AlertNotificationOut(BaseModel):
    """In-app alert notification output."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    alert_id: str
    notification_type: str
    message: str
    sent_at: datetime
    is_read: bool


class NotificationRead(BaseModel):
    """Mark notification read response."""

    model_config = ConfigDict(extra="forbid")

    id: str
    is_read: bool
