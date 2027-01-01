"""Alerts API routes (Phase 4). In-app notifications only."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Path as RoutePath, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.errors import AppError
from app.models.alerts import Alert, AlertNotification
from app.models.identity import User
from app.schemas.alerts import (
    AlertCheckRequest,
    AlertCheckResponse,
    AlertCreate,
    AlertDismiss,
    AlertNotificationOut,
    AlertOut,
    AlertUpdate,
    NotificationRead,
    TriggeredAlertOut,
)
from app.services.alerts import (
    check_allocation_drift,
    check_pct_change_alerts,
    check_price_alerts,
    create_alert,
    dismiss_alert,
    record_notifications,
)

router = APIRouter(
    prefix="/alerts", tags=["alerts"], dependencies=[Depends(enforce_csrf)]
)


class AlertList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alerts: list[AlertOut]


class NotificationList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notifications: list[AlertNotificationOut]


def _to_alert_out(alert: Alert) -> AlertOut:
    return AlertOut(
        id=str(alert.id),
        user_id=str(alert.user_id),
        instrument_id=str(alert.instrument_id) if alert.instrument_id is not None else None,
        alert_type=alert.alert_type,
        threshold_value=alert.threshold_value,
        current_value=alert.current_value,
        is_active=alert.is_active,
        created_at=alert.created_at,
        triggered_at=alert.triggered_at,
    )


@router.post("", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
def create_alert_endpoint(
    payload: AlertCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertOut:
    """Create a user-scoped in-app alert."""
    alert = create_alert(
        db,
        user=user,
        instrument_id=UUID(payload.instrument_id) if payload.instrument_id else None,
        alert_type=payload.alert_type,
        threshold_value=payload.threshold_value,
    )
    db.commit()
    db.refresh(alert)
    return _to_alert_out(alert)


@router.get("", response_model=AlertList)
def list_alerts(
    instrument_id: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertList:
    """List the current user's alerts."""
    stmt = select(Alert).where(Alert.user_id == user.id)
    if instrument_id is not None:
        stmt = stmt.where(Alert.instrument_id == UUID(instrument_id))
    if alert_type is not None:
        stmt = stmt.where(Alert.alert_type == alert_type)
    if is_active is not None:
        stmt = stmt.where(Alert.is_active == is_active)  # noqa: E712
    alerts = list(db.scalars(stmt.order_by(Alert.created_at.desc())).all())
    return AlertList(alerts=[_to_alert_out(a) for a in alerts])


@router.patch("/{alert_id}", response_model=AlertOut)
def update_alert_endpoint(
    alert_id: str = RoutePath(...),
    payload: AlertUpdate = ...,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertOut:
    """Update an alert (threshold, type, active flag)."""
    try:
        alert_uuid = UUID(alert_id)
    except (ValueError, AttributeError) as exc:
        raise AppError(422, "validation_error", "Invalid alert_id") from exc
    alert = db.scalar(select(Alert).where(Alert.id == alert_uuid, Alert.user_id == user.id))
    if alert is None:
        raise AppError(404, "not_found", "Alert not found")
    if payload.instrument_id is not None:
        alert.instrument_id = UUID(payload.instrument_id)
    if payload.alert_type is not None:
        alert.alert_type = payload.alert_type
    if payload.threshold_value is not None:
        if payload.alert_type == "price_threshold" and payload.threshold_value <= Decimal("0"):
            raise AppError(422, "validation_error", "Price threshold must be greater than zero")
        alert.threshold_value = payload.threshold_value
    if payload.is_active is not None:
        alert.is_active = payload.is_active
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return _to_alert_out(alert)


@router.post("/{alert_id}/dismiss", response_model=AlertDismiss)
def dismiss_alert_endpoint(
    alert_id: str = RoutePath(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertDismiss:
    """Dismiss (deactivate) a user-owned alert."""
    try:
        alert_uuid = UUID(alert_id)
    except (ValueError, AttributeError) as exc:
        raise AppError(422, "validation_error", "Invalid alert_id") from exc
    dismiss_alert(db, alert_uuid, user.id)
    db.commit()
    return AlertDismiss(id=alert_id, is_active=False)


@router.post("/check", response_model=AlertCheckResponse)
def check_alerts_endpoint(
    payload: AlertCheckRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertCheckResponse:
    """Run alert checks against latest prices and persist in-app notifications."""
    current_prices = {
        key: value for key, value in payload.current_prices.items()
    }
    previous_prices = {
        key: value for key, value in payload.previous_prices.items()
    }
    alerts = list(
        db.scalars(
            select(Alert).where(Alert.user_id == user.id, Alert.is_(True))
        ).all()
    )
    triggered: list = []
    triggered += check_price_alerts(alerts, current_prices)
    triggered += check_pct_change_alerts(alerts, current_prices, previous_prices)
    triggered += check_allocation_drift(
        alerts, payload.current_allocation, payload.target_allocation
    )
    notifications = record_notifications(db, triggered)
    db.commit()
    return AlertCheckResponse(
        triggered=[
            TriggeredAlertOut(
                alert_id=str(item.alert.id),
                current_value=item.current_value,
                message=item.message,
            )
            for item in triggered
        ]
    )


@router.get("/notifications", response_model=NotificationList)
def list_notifications(
    unread_only: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationList:
    """List the current user's in-app alert notifications."""
    stmt = (
        select(AlertNotification)
        .join(Alert, AlertNotification.alert_id == Alert.id)
        .where(Alert.user_id == user.id)
    )
    if unread_only:
        stmt = stmt.where(AlertNotification.is_read.is_(False))
    notifications = list(
        db.scalars(stmt.order_by(AlertNotification.sent_at.desc())).all()
    )
    return NotificationList(
        notifications=[
            AlertNotificationOut(
                id=str(n.id),
                alert_id=str(n.alert_id),
                notification_type=n.notification_type,
                message=n.message,
                sent_at=n.sent_at,
                is_read=n.is_read,
            )
            for n in notifications
        ]
    )


@router.patch(
    "/notifications/{notification_id}/read", response_model=NotificationRead
)
def mark_notification_read(
    notification_id: str = RoutePath(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationRead:
    """Mark an in-app notification read."""
    try:
        notification_uuid = UUID(notification_id)
    except (ValueError, AttributeError) as exc:
        raise AppError(422, "validation_error", "Invalid notification_id") from exc
    notification = db.scalar(
        select(AlertNotification)
        .join(Alert, AlertNotification.alert_id == Alert.id)
        .where(AlertNotification.id == notification_uuid, Alert.user_id == user.id)
    )
    if notification is None:
        raise AppError(404, "not_found", "Notification not found")
    notification.is_read = True
    db.add(notification)
    db.commit()
    return NotificationRead(id=notification_id, is_read=True)
