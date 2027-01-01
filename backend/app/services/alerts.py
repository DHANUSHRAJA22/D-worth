"""In-app alert engine (Phase 4).

Price threshold, percentage change, drawdown, allocation drift and maturity
reminder alerts. Delivery is in-app only (AlertNotification); email/
Telegram/WhatsApp is deferred by product decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Sequence

from app.core.decimals import ensure_decimal
from app.core.errors import AppError
from app.models.alerts import Alert, AlertNotification
from app.models.identity import User
from app.services.audit import write_audit

ZERO = Decimal("0")
HUNDRED = Decimal("100")


@dataclass(frozen=True)
class TriggeredAlert:
    """An alert that breached its threshold on the latest check."""

    alert: Alert
    current_value: Decimal
    message: str


def _price_for(alert: Alert, current_prices: dict) -> Decimal | None:
    if alert.instrument_id is None:
        return None
    key = str(alert.instrument_id)
    raw = current_prices.get(key)
    if raw is None:
        return None
    return ensure_decimal(raw)


def check_price_alerts(
    alerts: Sequence[Alert], current_prices: dict
) -> list[TriggeredAlert]:
    """Check price threshold breaches (price at or above the threshold)."""
    triggered: list[TriggeredAlert] = []
    for alert in alerts:
        if not alert.is_active or alert.alert_type != "price_threshold":
            continue
        price = _price_for(alert, current_prices)
        if price is None:
            continue
        if price >= alert.threshold_value:
            triggered.append(
                TriggeredAlert(
                    alert=alert,
                    current_value=price,
                    message=(
                        f"Price alert for instrument {alert.instrument_id}: "
                        f"current {price} reached threshold {alert.threshold_value}"
                    ),
                )
            )
    return triggered


def check_pct_change_alerts(
    alerts: Sequence[Alert],
    current_prices: dict,
    previous_prices: dict,
) -> list[TriggeredAlert]:
    """Check percentage-change breaches vs the previous price."""
    triggered: list[TriggeredAlert] = []
    for alert in alerts:
        if not alert.is_active or alert.alert_type != "pct_change":
            continue
        if alert.instrument_id is None:
            continue
        key = str(alert.instrument_id)
        previous = ensure_decimal(previous_prices.get(key)) if key in previous_prices else None
        current = _price_for(alert, current_prices)
        if previous is None or current is None or previous <= ZERO:
            continue
        change = (current - previous) / previous * HUNDRED
        if abs(change) >= alert.threshold_value:
            triggered.append(
                TriggeredAlert(
                    alert=alert,
                    current_value=change,
                    message=(
                        f"pct change alert for instrument {alert.instrument_id}: "
                        f"{change}% vs threshold {alert.threshold_value}%"
                    ),
                )
            )
    return triggered


def check_allocation_drift(
    alerts: Sequence[Alert],
    current_allocation: dict,
    target_allocation: dict,
) -> list[TriggeredAlert]:
    """Check allocation drift: ``|current - target| >= threshold``."""
    triggered: list[TriggeredAlert] = []
    for alert in alerts:
        if not alert.is_active or alert.alert_type != "allocation_drift":
            continue
        key = str(alert.instrument_id) if alert.instrument_id is not None else "portfolio"
        current = ensure_decimal(current_allocation.get(key, ZERO))
        target = ensure_decimal(target_allocation.get(key, ZERO))
        drift = abs(current - target)
        if drift >= alert.threshold_value:
            triggered.append(
                TriggeredAlert(
                    alert=alert,
                    current_value=drift,
                    message=(
                        f"Allocation drift alert for {key}: drift {drift} "
                        f">= threshold {alert.threshold_value}"
                    ),
                )
            )
    return triggered


def create_alert(
    db,
    user: User,
    instrument_id,
    alert_type: str,
    threshold_value: Decimal | int | str,
) -> Alert:
    """Create a user-scoped in-app alert. Price thresholds require a positive
    threshold (also enforced by the database CHECK constraint)."""
    alert_type = str(alert_type)
    if alert_type not in (
        "price_threshold",
        "pct_change",
        "drawdown",
        "allocation_drift",
        "maturity_reminder",
    ):
        raise AppError(422, "validation_error", f"Unknown alert type: {alert_type}")
    threshold_value = ensure_decimal(threshold_value)
    if alert_type == "price_threshold" and threshold_value <= ZERO:
        raise AppError(
            422, "validation_error", "Price threshold must be greater than zero"
        )

    alert = Alert(
        user_id=user.id,
        instrument_id=instrument_id,
        alert_type=alert_type,
        threshold_value=threshold_value,
        current_value=None,
        is_active=True,
    )
    db.add(alert)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor=user.email,
        action="alert.created",
        entity_type="alert",
        entity_id=alert.id,
        after_state={
            "instrument_id": str(instrument_id) if instrument_id is not None else None,
            "alert_type": alert_type,
            "threshold_value": str(threshold_value),
        },
    )
    return alert


def dismiss_alert(db, alert_id, user_id) -> None:
    """Dismiss (deactivate) a user-owned alert."""
    from sqlalchemy import select

    from app.models.alerts import Alert as _Alert

    alert = db.scalar(
        select(_Alert).where(_Alert.id == alert_id, _Alert.user_id == user_id)
    )
    if alert is None:
        raise AppError(404, "not_found", "Alert not found")
    alert.is_active = False
    alert.triggered_at = datetime.now(timezone.utc)
    write_audit(
        db,
        user_id=user_id,
        actor="system",
        action="alert.dismissed",
        entity_type="alert",
        entity_id=alert_id,
        after_state={"is_active": False},
    )


def record_notifications(
    db, triggered: Sequence[TriggeredAlert]
) -> list[AlertNotification]:
    """Persist in-app notifications for triggered alerts (no external channels)."""
    notifications: list[AlertNotification] = []
    for item in triggered:
        notification = AlertNotification(
            alert_id=item.alert.id,
            notification_type="in_app",
            message=item.message,
            is_read=False,
        )
        db.add(notification)
        notifications.append(notification)
    return notifications
