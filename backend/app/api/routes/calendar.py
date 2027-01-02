"""API routes for the Financial Command Calendar."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.calendar import (
    CalendarBadgeOut,
    CalendarEventCreate,
    CalendarEventOut,
    CalendarEventUpdate,
    CalendarPreferenceOut,
    CalendarPreferenceUpdate,
    CalendarResponseOut,
    OccurrenceStatusUpdate,
)
from app.services import calendar as calendar_service

router = APIRouter(prefix="/calendar", tags=["financial-calendar"])


@router.get("", response_model=CalendarResponseOut)
def get_calendar(
    start_date: date = Query(...),
    end_date: date = Query(...),
    horizon_days: int = Query(default=30, ge=7, le=90),
    event_types: str | None = Query(default=None),
    statuses: str | None = Query(default=None),
    search: str | None = Query(default=None),
    institution: str | None = Query(default=None),
    min_amount: Decimal | None = Query(default=None, ge=0),
    max_amount: Decimal | None = Query(default=None, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalendarResponseOut:
    types_list = [t.strip() for t in event_types.split(",") if t.strip()] if event_types else None
    statuses_list = [s.strip() for s in statuses.split(",") if s.strip()] if statuses else None
    return calendar_service.get_calendar_view(
        db,
        user.id,
        start_date=start_date,
        end_date=end_date,
        horizon_days=horizon_days,
        event_types=types_list,
        statuses=statuses_list,
        search=search,
        institution=institution,
        min_amount=min_amount,
        max_amount=max_amount,
    )


@router.get("/badge", response_model=CalendarBadgeOut)
def get_calendar_badge(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalendarBadgeOut:
    return calendar_service.get_badge_counts(db, user.id)


@router.post("/events", response_model=CalendarEventOut, status_code=status.HTTP_201_CREATED)
def create_calendar_event(
    payload: CalendarEventCreate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CalendarEventOut:
    return calendar_service.create_manual_event(db, ctx.user.id, payload)


@router.patch("/events/{event_id}", response_model=CalendarEventOut)
def update_calendar_event(
    event_id: uuid.UUID,
    payload: CalendarEventUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CalendarEventOut:
    return calendar_service.update_manual_event(db, ctx.user.id, event_id, payload)


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_calendar_event(
    event_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    calendar_service.delete_manual_event(db, ctx.user.id, event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/occurrences/status", response_model=CalendarEventOut)
def update_occurrence_status(
    payload: OccurrenceStatusUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CalendarEventOut:
    return calendar_service.set_occurrence_status(db, ctx.user.id, payload)


@router.get("/preferences", response_model=CalendarPreferenceOut)
def get_calendar_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalendarPreferenceOut:
    return calendar_service.get_preferences_out(db, user.id)


@router.patch("/preferences", response_model=CalendarPreferenceOut)
def update_calendar_preferences(
    payload: CalendarPreferenceUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CalendarPreferenceOut:
    return calendar_service.update_preferences(db, ctx.user.id, payload)
