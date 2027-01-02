"""Centralized Financial Command Calendar aggregation & intelligence engine."""

from __future__ import annotations

import calendar as py_calendar
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.calendar import CalendarPreference, FinancialCalendarEvent
from app.models.cards import BankCard
from app.models.liabilities import Liability
from app.models.recurring import RecurringExecution, RecurringRule
from app.schemas.calendar import (
    BankDayStatusOut,
    CalendarBadgeOut,
    CalendarEventCreate,
    CalendarEventOut,
    CalendarEventUpdate,
    CalendarInsightOut,
    CalendarPreferenceOut,
    CalendarPreferenceUpdate,
    CalendarResponseOut,
    CalendarSummaryOut,
    OccurrenceStatusUpdate,
)
from app.services.bank_holidays import SUPPORTED_INDIAN_STATES, evaluate_bank_days

DEFAULT_REMINDERS: dict[str, list[int]] = {
    "card_due": [3, 1],
    "emi": [3],
    "sip": [1],
    "insurance": [7],
    "fd_maturity": [15],
}

ZERO = Decimal("0.00")


def _clamp_day(year: int, month: int, day: int) -> date:
    last_day = py_calendar.monthrange(year, month)[1]
    return date(year, month, min(max(day, 1), last_day))


def _month_iter(start_date: date, end_date: date):
    y, m = start_date.year, start_date.month
    while (y, m) <= (end_date.year, end_date.month):
        yield y, m
        if m == 12:
            y, m = y + 1, 1
        else:
            m += 1


def _add_months(d: date, months: int, preferred_day: int | None = None) -> date:
    total = (d.year * 12 + (d.month - 1)) + months
    y, m = divmod(total, 12)
    m += 1
    return _clamp_day(y, m, preferred_day or d.day)


def _compute_status(
    event_date: date,
    today: date,
    override_status: str | None = None,
) -> str:
    if override_status in ("paid", "skipped", "cancelled"):
        return override_status
    if event_date < today:
        return "overdue"
    if event_date == today:
        return "due_today"
    if event_date <= today + timedelta(days=3):
        return "due_soon"
    return "upcoming"


def get_or_create_preferences(db: Session, user_id: uuid.UUID) -> CalendarPreference:
    pref = (
        db.execute(
            select(CalendarPreference).where(CalendarPreference.user_id == user_id)
        )
        .scalars()
        .first()
    )
    if pref is None:
        pref = CalendarPreference(
            user_id=user_id,
            banking_state="Tamil Nadu",
            reminder_defaults=dict(DEFAULT_REMINDERS),
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def get_preferences_out(db: Session, user_id: uuid.UUID) -> CalendarPreferenceOut:
    pref = get_or_create_preferences(db, user_id)
    return CalendarPreferenceOut(
        banking_state=pref.banking_state,
        reminder_defaults=pref.reminder_defaults or dict(DEFAULT_REMINDERS),
        available_states=SUPPORTED_INDIAN_STATES,
        updated_at=pref.updated_at,
    )


def update_preferences(
    db: Session, user_id: uuid.UUID, payload: CalendarPreferenceUpdate
) -> CalendarPreferenceOut:
    pref = get_or_create_preferences(db, user_id)
    if payload.banking_state is not None:
        if payload.banking_state not in SUPPORTED_INDIAN_STATES:
            raise AppError(
                400,
                "invalid_state",
                f"Unsupported banking state: {payload.banking_state}",
            )
        pref.banking_state = payload.banking_state
    if payload.reminder_defaults is not None:
        merged = dict(pref.reminder_defaults or DEFAULT_REMINDERS)
        for k, vals in payload.reminder_defaults.items():
            merged[k] = sorted({int(v) for v in vals if 0 <= int(v) <= 60}, reverse=True)
        pref.reminder_defaults = merged
    db.commit()
    db.refresh(pref)
    return get_preferences_out(db, user_id)


def _expand_recurring_dates(
    rule: RecurringRule, start_date: date, end_date: date
) -> list[date]:
    if rule.status != "active":
        return []
    effective_start = max(start_date, rule.start_date)
    effective_end = min(end_date, rule.end_date) if rule.end_date else end_date
    if effective_start > effective_end:
        return []

    dates: list[date] = []
    if rule.frequency == "daily":
        cur = effective_start
        while cur <= effective_end:
            dates.append(cur)
            cur += timedelta(days=1)
    elif rule.frequency == "weekly":
        cur = rule.start_date
        if cur < effective_start:
            delta_weeks = (effective_start - cur).days // 7
            cur = cur + timedelta(days=delta_weeks * 7)
            if cur < effective_start:
                cur += timedelta(days=7)
        while cur <= effective_end:
            dates.append(cur)
            cur += timedelta(days=7)
    elif rule.frequency == "monthly":
        pref_day = rule.day_of_month or rule.start_date.day
        for y, m in _month_iter(effective_start, effective_end):
            occ = _clamp_day(y, m, pref_day)
            if effective_start <= occ <= effective_end:
                dates.append(occ)
    elif rule.frequency == "quarterly":
        pref_day = rule.day_of_month or rule.start_date.day
        cur = _clamp_day(rule.start_date.year, rule.start_date.month, pref_day)
        if cur < rule.start_date:
            cur = _add_months(cur, 3, pref_day)
        while cur <= effective_end:
            if cur >= effective_start:
                dates.append(cur)
            cur = _add_months(cur, 3, pref_day)
    elif rule.frequency == "yearly":
        pref_day = rule.day_of_month or rule.start_date.day
        for y in range(effective_start.year, effective_end.year + 1):
            occ = _clamp_day(y, rule.start_date.month, pref_day)
            if effective_start <= occ <= effective_end:
                dates.append(occ)
    return dates


def _expand_manual_event_dates(
    ev: FinancialCalendarEvent, start_date: date, end_date: date
) -> list[date]:
    freq = ev.frequency or "once"
    if freq == "once":
        return [ev.event_date] if start_date <= ev.event_date <= end_date else []
    if ev.event_date > end_date:
        return []
    dates: list[date] = []
    if freq == "weekly":
        cur = ev.event_date
        if cur < start_date:
            w = (start_date - cur).days // 7
            cur += timedelta(days=w * 7)
            if cur < start_date:
                cur += timedelta(days=7)
        while cur <= end_date:
            dates.append(cur)
            cur += timedelta(days=7)
    elif freq == "monthly":
        for y, m in _month_iter(max(start_date, ev.event_date), end_date):
            occ = _clamp_day(y, m, ev.event_date.day)
            if max(start_date, ev.event_date) <= occ <= end_date:
                dates.append(occ)
    elif freq == "quarterly":
        cur = ev.event_date
        while cur <= end_date:
            if cur >= start_date:
                dates.append(cur)
            cur = _add_months(cur, 3, ev.event_date.day)
    elif freq == "yearly":
        for y in range(max(start_date.year, ev.event_date.year), end_date.year + 1):
            occ = _clamp_day(y, ev.event_date.month, ev.event_date.day)
            if max(start_date, ev.event_date) <= occ <= end_date:
                dates.append(occ)
    return dates


def _aggregate_events(
    db: Session,
    user_id: uuid.UUID,
    start_date: date,
    end_date: date,
    reminder_defaults: dict[str, list[int]],
) -> list[CalendarEventOut]:
    today = date.today()
    events: list[CalendarEventOut] = []
    seen_keys: set[str] = set()

    # Load all stored FinancialCalendarEvent records (overrides + manual events).
    stored_rows = (
        db.execute(
            select(FinancialCalendarEvent).where(
                FinancialCalendarEvent.user_id == user_id
            )
        )
        .scalars()
        .all()
    )
    overrides: dict[tuple[str, uuid.UUID, date], FinancialCalendarEvent] = {}
    manual_rows: list[FinancialCalendarEvent] = []
    for row in stored_rows:
        if row.is_auto_generated and row.source_type and row.source_record_id:
            overrides[(row.source_type, row.source_record_id, row.event_date)] = row
        else:
            manual_rows.append(row)

    # 1. Recurring rules (SIPs, RDs, subscriptions, daily investments)
    rules = (
        db.execute(
            select(RecurringRule).where(
                RecurringRule.user_id == user_id,
                RecurringRule.status == "active",
            )
        )
        .scalars()
        .all()
    )
    exec_rows = (
        db.execute(
            select(RecurringExecution).where(
                RecurringExecution.rule_id.in_([r.id for r in rules]) if rules else False,
                RecurringExecution.due_date >= start_date,
                RecurringExecution.due_date <= end_date,
            )
        )
        .scalars()
        .all()
    )
    exec_by_key = {(e.rule_id, e.due_date): e for e in exec_rows}

    for rule in rules:
        ev_type = (
            "rd_installment"
            if rule.kind == "recurring_deposit"
            else ("sip" if rule.kind in ("sip", "daily_investment") else "custom")
        )
        for occ_date in _expand_recurring_dates(rule, start_date, end_date):
            occ_key = f"recurring_rule:{rule.id}:{occ_date.isoformat()}"
            if occ_key in seen_keys:
                continue
            seen_keys.add(occ_key)

            ovr = overrides.get(("recurring_rule", rule.id, occ_date))
            exe = exec_by_key.get((rule.id, occ_date))
            ovr_status = ovr.status if ovr else None
            if ovr_status is None and exe is not None:
                if exe.status in ("executed", "tracked"):
                    ovr_status = "paid"
                elif exe.status == "skipped":
                    ovr_status = "skipped"

            events.append(
                CalendarEventOut(
                    occurrence_key=occ_key,
                    stored_event_id=ovr.id if ovr else None,
                    source_type="recurring_rule",
                    source_record_id=rule.id,
                    source_route="/dashboard/recurring",
                    event_type=ev_type,  # type: ignore[arg-type]
                    title=rule.label,
                    institution=rule.symbol or "Recurring rule",
                    description=rule.note,
                    event_date=occ_date,
                    amount=Decimal(rule.amount).quantize(Decimal("0.01")),
                    currency=rule.currency,
                    is_income=False,
                    is_investment=rule.kind in ("sip", "recurring_deposit", "daily_investment"),
                    frequency=rule.frequency,
                    status=_compute_status(occ_date, today, ovr_status),  # type: ignore[arg-type]
                    is_auto_generated=True,
                    reminder_days_before=(
                        ovr.reminder_days_before
                        if ovr and ovr.reminder_days_before is not None
                        else reminder_defaults.get("sip", [1])
                    ),
                    notes=ovr.notes if ovr else rule.note,
                    metadata={
                        "kind": rule.kind,
                        "symbol": rule.symbol,
                        "next_run_date": rule.next_run_date.isoformat(),
                        "rule_status": rule.status,
                    },
                )
            )

    # 2. Active Loan EMIs
    liabilities = (
        db.execute(
            select(Liability).where(
                Liability.user_id == user_id,
                Liability.status == "active",
            )
        )
        .scalars()
        .all()
    )
    for loan in liabilities:
        if loan.emi_amount <= 0:
            continue
        emi_day = loan.emi_day_of_month or 5
        for y, m in _month_iter(start_date, end_date):
            occ_date = _clamp_day(y, m, emi_day)
            if occ_date < loan.created_at.date():
                continue
            if not (start_date <= occ_date <= end_date):
                continue
            occ_key = f"liability:{loan.id}:{occ_date.isoformat()}"
            if occ_key in seen_keys:
                continue
            seen_keys.add(occ_key)
            ovr = overrides.get(("liability", loan.id, occ_date))
            events.append(
                CalendarEventOut(
                    occurrence_key=occ_key,
                    stored_event_id=ovr.id if ovr else None,
                    source_type="liability",
                    source_record_id=loan.id,
                    source_route="/dashboard/liabilities",
                    event_type="emi",
                    title=f"{loan.label} EMI",
                    institution=loan.liability_type.replace("_", " ").title(),
                    event_date=occ_date,
                    amount=Decimal(loan.emi_amount).quantize(Decimal("0.01")),
                    currency=loan.currency,
                    is_income=False,
                    is_investment=False,
                    frequency="monthly",
                    status=_compute_status(occ_date, today, ovr.status if ovr else None),  # type: ignore[arg-type]
                    is_auto_generated=True,
                    reminder_days_before=(
                        ovr.reminder_days_before
                        if ovr and ovr.reminder_days_before is not None
                        else reminder_defaults.get("emi", [3])
                    ),
                    notes=ovr.notes if ovr else None,
                    metadata={
                        "loan_type": loan.liability_type,
                        "outstanding": str(loan.principal_outstanding),
                        "remaining_months": loan.remaining_months,
                    },
                )
            )

    # 3. Credit Card Billing Cycles (Card Catcher integration)
    cards = (
        db.execute(
            select(BankCard).where(
                BankCard.user_id == user_id,
                BankCard.card_type == "credit",
                BankCard.status == "active",
            )
        )
        .scalars()
        .all()
    )
    for card in cards:
        if card.ownership_type != "mine":
            continue
        for y, m in _month_iter(start_date, end_date):
            # Statement generation date (separate event from payment due!)
            if card.statement_day is not None:
                stmt_date = _clamp_day(y, m, card.statement_day)
                if stmt_date >= card.created_at.date() and start_date <= stmt_date <= end_date:
                    occ_key = f"card_statement:{card.id}:{stmt_date.isoformat()}"
                    if occ_key not in seen_keys:
                        seen_keys.add(occ_key)
                        ovr = overrides.get(("card_statement", card.id, stmt_date))
                        events.append(
                            CalendarEventOut(
                                occurrence_key=occ_key,
                                stored_event_id=ovr.id if ovr else None,
                                source_type="card_statement",
                                source_record_id=card.id,
                                source_route=f"/dashboard/cards/{card.id}",
                                event_type="card_statement",
                                title=f"{card.card_name} statement",
                                institution=card.bank_name,
                                event_date=stmt_date,
                                amount=card.outstanding_amount,
                                currency="INR",
                                is_income=False,
                                is_investment=False,
                                frequency="monthly",
                                status=_compute_status(
                                    stmt_date, today, ovr.status if ovr else None
                                ),  # type: ignore[arg-type]
                                is_auto_generated=True,
                                reminder_days_before=[],
                                notes=ovr.notes if ovr else None,
                                metadata={
                                    "last_four": card.last_four,
                                    "statement_day": card.statement_day,
                                    "due_day": card.due_day,
                                },
                            )
                        )

            # Payment due date (separate event from statement generation!)
            if card.due_day is not None:
                due_date = _clamp_day(y, m, card.due_day)
                if due_date >= card.created_at.date() and start_date <= due_date <= end_date:
                    occ_key = f"card_due:{card.id}:{due_date.isoformat()}"
                    if occ_key not in seen_keys:
                        seen_keys.add(occ_key)
                        ovr = overrides.get(("card_due", card.id, due_date))
                        events.append(
                            CalendarEventOut(
                                occurrence_key=occ_key,
                                stored_event_id=ovr.id if ovr else None,
                                source_type="card_due",
                                source_record_id=card.id,
                                source_route=f"/dashboard/cards/{card.id}",
                                event_type="card_due",
                                title=f"{card.card_name} bill due",
                                institution=card.bank_name,
                                event_date=due_date,
                                amount=card.outstanding_amount,
                                currency="INR",
                                is_income=False,
                                is_investment=False,
                                frequency="monthly",
                                status=_compute_status(
                                    due_date, today, ovr.status if ovr else None
                                ),  # type: ignore[arg-type]
                                is_auto_generated=True,
                                reminder_days_before=(
                                    ovr.reminder_days_before
                                    if ovr and ovr.reminder_days_before is not None
                                    else reminder_defaults.get("card_due", [3, 1])
                                ),
                                notes=ovr.notes if ovr else None,
                                metadata={
                                    "last_four": card.last_four,
                                    "minimum_due": (
                                        str(card.minimum_due_amount)
                                        if card.minimum_due_amount is not None
                                        else None
                                    ),
                                    "statement_day": card.statement_day,
                                    "due_day": card.due_day,
                                },
                            )
                        )

    # 4. Manual Financial Calendar Events (FD Maturity, Salary/Income, Insurance, Tax, Custom)
    for ev in manual_rows:
        for occ_date in _expand_manual_event_dates(ev, start_date, end_date):
            occ_key = f"manual:{ev.id}:{occ_date.isoformat()}"
            if occ_key in seen_keys:
                continue
            seen_keys.add(occ_key)
            ovr = overrides.get(("manual", ev.id, occ_date)) if occ_date != ev.event_date else ev
            events.append(
                CalendarEventOut(
                    occurrence_key=occ_key,
                    stored_event_id=ev.id,
                    source_type="manual",
                    source_record_id=ev.id,
                    source_route=None,
                    event_type=ev.event_type,  # type: ignore[arg-type]
                    title=ev.title,
                    institution=ev.institution,
                    description=ev.description,
                    event_date=occ_date,
                    amount=ev.amount,
                    currency=ev.currency,
                    is_income=ev.is_income,
                    is_investment=ev.event_type in ("sip", "fd_maturity", "rd_installment"),
                    frequency=ev.frequency,
                    status=_compute_status(occ_date, today, ovr.status if ovr else ev.status),  # type: ignore[arg-type]
                    is_auto_generated=False,
                    reminder_days_before=(
                        ev.reminder_days_before
                        if ev.reminder_days_before is not None
                        else reminder_defaults.get(ev.event_type, [])
                    ),
                    notes=(ovr.notes if ovr else ev.notes),
                )
            )

    events.sort(key=lambda e: (e.event_date, e.event_type, e.title.lower()))
    return events


def _build_insights(
    events: list[CalendarEventOut],
    bank_days: list[BankDayStatusOut],
    today: date,
) -> list[CalendarInsightOut]:
    insights: list[CalendarInsightOut] = []
    week_end = today + timedelta(days=7)

    overdue = [e for e in events if e.status == "overdue" and not e.is_income and e.event_type != "card_statement"]
    if overdue:
        insights.append(
            CalendarInsightOut(
                id="overdue",
                tone="alert",
                message=f"You have {len(overdue)} overdue financial {'item' if len(overdue) == 1 else 'items'} requiring review.",
            )
        )

    due_week = [
        e
        for e in events
        if today <= e.event_date <= week_end
        and e.status not in ("paid", "skipped", "cancelled")
        and not e.is_income
        and e.event_type != "card_statement"
    ]
    if due_week:
        insights.append(
            CalendarInsightOut(
                id="due-week",
                tone="warning",
                message=f"You have {len(due_week)} upcoming {'commitment' if len(due_week) == 1 else 'commitments'} scheduled over the next 7 days.",
            )
        )

    card_dues = [
        e
        for e in events
        if e.event_type == "card_due"
        and e.event_date >= today
        and e.status not in ("paid", "skipped", "cancelled")
    ]
    if card_dues:
        nearest = card_dues[0]
        days = (nearest.event_date - today).days
        when = "today" if days == 0 else ("tomorrow" if days == 1 else f"in {days} days")
        insights.append(
            CalendarInsightOut(
                id="card-due",
                tone="warning" if days <= 3 else "info",
                message=f"{nearest.institution or ''} {nearest.title} is due {when}.".strip(),
            )
        )

    sips_week = [
        e
        for e in events
        if e.event_type == "sip"
        and today <= e.event_date <= week_end
        and e.status not in ("paid", "skipped", "cancelled")
    ]
    if sips_week:
        insights.append(
            CalendarInsightOut(
                id="sips-week",
                tone="positive",
                message=f"{len(sips_week)} SIP {'installment' if len(sips_week) == 1 else 'installments'} scheduled this week.",
            )
        )

    tomorrow = today + timedelta(days=1)
    for b in bank_days:
        if b.date == tomorrow and not b.is_bank_working:
            insights.append(
                CalendarInsightOut(
                    id="bank-holiday-tomorrow",
                    tone="info",
                    message=f"Tomorrow ({b.label}) is a bank holiday — NEFT/branch settlements may move to the next working day.",
                )
            )
            break

    month_outflow = sum(
        (
            e.amount or ZERO
            for e in events
            if e.event_date.year == today.year
            and e.event_date.month == today.month
            and not e.is_income
            and e.event_type != "card_statement"
            and e.status not in ("skipped", "cancelled")
        ),
        ZERO,
    )
    if month_outflow > 0:
        insights.append(
            CalendarInsightOut(
                id="month-outflow",
                tone="info",
                message=f"Total scheduled outflow & investments for {today.strftime('%B')} is ₹{month_outflow:,.0f}.",
            )
        )

    if not insights:
        insights.append(
            CalendarInsightOut(
                id="clean-slate",
                tone="info",
                message="No pending commitments found in this range. Add SIPs, EMIs, card billing days, or manual events.",
            )
        )

    return insights[:5]


def get_calendar_view(
    db: Session,
    user_id: uuid.UUID,
    *,
    start_date: date,
    end_date: date,
    horizon_days: int = 30,
    event_types: list[str] | None = None,
    statuses: list[str] | None = None,
    search: str | None = None,
    institution: str | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
) -> CalendarResponseOut:
    pref = get_or_create_preferences(db, user_id)
    today = date.today()

    # Ensure summary horizon & insights always cover at least [today, today + horizon_days]
    agg_start = min(start_date, today - timedelta(days=7))
    agg_end = max(end_date, today + timedelta(days=horizon_days))

    all_events = _aggregate_events(
        db, user_id, agg_start, agg_end, pref.reminder_defaults or DEFAULT_REMINDERS
    )
    bank_days = evaluate_bank_days(db, agg_start, agg_end, pref.banking_state)

    # Summary over [today, today + horizon_days] without double-counting
    horizon_end = today + timedelta(days=horizon_days)
    unpaid_active = [
        e
        for e in all_events
        if today <= e.event_date <= horizon_end
        and e.status not in ("paid", "skipped", "cancelled")
        and e.event_type != "card_statement"
    ]
    summary = CalendarSummaryOut(
        horizon_days=horizon_days,
        upcoming_payments_count=sum(1 for e in unpaid_active if not e.is_income),
        overdue_count=sum(
            1
            for e in all_events
            if e.status == "overdue" and not e.is_income and e.event_type != "card_statement"
        ),
        due_today_count=sum(
            1
            for e in all_events
            if e.status == "due_today" and not e.is_income and e.event_type != "card_statement"
        ),
        total_upcoming_outflow=sum(
            ((e.amount or ZERO) for e in unpaid_active if not e.is_income), ZERO
        ).quantize(Decimal("0.01")),
        upcoming_sip_investments=sum(
            ((e.amount or ZERO) for e in unpaid_active if e.event_type == "sip"), ZERO
        ).quantize(Decimal("0.01")),
        upcoming_emis=sum(
            ((e.amount or ZERO) for e in unpaid_active if e.event_type == "emi"), ZERO
        ).quantize(Decimal("0.01")),
        credit_card_bills_due=sum(
            ((e.amount or ZERO) for e in unpaid_active if e.event_type == "card_due"), ZERO
        ).quantize(Decimal("0.01")),
        upcoming_income=sum(
            ((e.amount or ZERO) for e in unpaid_active if e.is_income), ZERO
        ).quantize(Decimal("0.01")),
    )

    insights = _build_insights(all_events, bank_days, today)

    # Filter events to requested calendar window + user filters
    filtered: list[CalendarEventOut] = []
    q_l = search.strip().lower() if search and search.strip() else None
    inst_l = institution.strip().lower() if institution and institution.strip() else None

    for e in all_events:
        if not (start_date <= e.event_date <= end_date):
            continue
        if event_types and e.event_type not in event_types:
            continue
        if statuses and e.status not in statuses:
            continue
        if inst_l and inst_l not in (e.institution or "").lower():
            continue
        if min_amount is not None and (e.amount is None or e.amount < min_amount):
            continue
        if max_amount is not None and (e.amount is None or e.amount > max_amount):
            continue
        if q_l:
            hay = " ".join(
                filter(None, [e.title, e.institution, e.description, e.notes, e.event_type])
            ).lower()
            if q_l not in hay:
                continue
        filtered.append(e)

    visible_bank_days = [b for b in bank_days if start_date <= b.date <= end_date]

    return CalendarResponseOut(
        start_date=start_date,
        end_date=end_date,
        banking_state=pref.banking_state,
        events=filtered,
        bank_days=visible_bank_days,
        summary=summary,
        insights=insights,
    )


def get_badge_counts(db: Session, user_id: uuid.UUID) -> CalendarBadgeOut:
    today = date.today()
    pref = get_or_create_preferences(db, user_id)
    events = _aggregate_events(
        db,
        user_id,
        today - timedelta(days=30),
        today + timedelta(days=3),
        pref.reminder_defaults or DEFAULT_REMINDERS,
    )
    overdue = sum(
        1
        for e in events
        if e.status == "overdue" and not e.is_income and e.event_type != "card_statement"
    )
    due_soon = sum(
        1
        for e in events
        if e.status in ("due_today", "due_soon")
        and not e.is_income
        and e.event_type != "card_statement"
    )
    return CalendarBadgeOut(
        attention_count=overdue + due_soon,
        overdue_count=overdue,
        due_soon_count=due_soon,
    )


def create_manual_event(
    db: Session, user_id: uuid.UUID, payload: CalendarEventCreate
) -> CalendarEventOut:
    today = date.today()
    ev = FinancialCalendarEvent(
        user_id=user_id,
        source_type="manual",
        event_type=payload.event_type,
        title=payload.title,
        institution=payload.institution,
        description=payload.description,
        event_date=payload.event_date,
        amount=payload.amount,
        currency=payload.currency,
        is_income=payload.is_income or payload.event_type == "salary_income",
        frequency=payload.frequency,
        status=_compute_status(payload.event_date, today),
        is_auto_generated=False,
        reminder_days_before=payload.reminder_days_before,
        notes=payload.notes,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return CalendarEventOut(
        occurrence_key=f"manual:{ev.id}:{ev.event_date.isoformat()}",
        stored_event_id=ev.id,
        source_type="manual",
        source_record_id=ev.id,
        event_type=ev.event_type,  # type: ignore[arg-type]
        title=ev.title,
        institution=ev.institution,
        description=ev.description,
        event_date=ev.event_date,
        amount=ev.amount,
        currency=ev.currency,
        is_income=ev.is_income,
        is_investment=ev.event_type in ("sip", "fd_maturity", "rd_installment"),
        frequency=ev.frequency,
        status=ev.status,  # type: ignore[arg-type]
        is_auto_generated=False,
        reminder_days_before=ev.reminder_days_before or [],
        notes=ev.notes,
    )


def update_manual_event(
    db: Session, user_id: uuid.UUID, event_id: uuid.UUID, payload: CalendarEventUpdate
) -> CalendarEventOut:
    ev = (
        db.execute(
            select(FinancialCalendarEvent).where(
                FinancialCalendarEvent.id == event_id,
                FinancialCalendarEvent.user_id == user_id,
            )
        )
        .scalars()
        .first()
    )
    if ev is None:
        raise AppError(404, "not_found", "Calendar event not found")
    if ev.is_auto_generated:
        raise AppError(
            400,
            "source_managed",
            "Auto-generated events must be edited in their source module.",
        )

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(ev, field, val)
    if payload.status == "paid":
        ev.completed_at = datetime.now(timezone.utc)
    elif payload.status in ("upcoming", "skipped", "cancelled"):
        ev.completed_at = None

    db.commit()
    db.refresh(ev)
    return CalendarEventOut(
        occurrence_key=f"manual:{ev.id}:{ev.event_date.isoformat()}",
        stored_event_id=ev.id,
        source_type="manual",
        source_record_id=ev.id,
        event_type=ev.event_type,  # type: ignore[arg-type]
        title=ev.title,
        institution=ev.institution,
        description=ev.description,
        event_date=ev.event_date,
        amount=ev.amount,
        currency=ev.currency,
        is_income=ev.is_income,
        is_investment=ev.event_type in ("sip", "fd_maturity", "rd_installment"),
        frequency=ev.frequency,
        status=_compute_status(ev.event_date, date.today(), ev.status),  # type: ignore[arg-type]
        is_auto_generated=False,
        reminder_days_before=ev.reminder_days_before or [],
        notes=ev.notes,
    )


def delete_manual_event(db: Session, user_id: uuid.UUID, event_id: uuid.UUID) -> None:
    ev = (
        db.execute(
            select(FinancialCalendarEvent).where(
                FinancialCalendarEvent.id == event_id,
                FinancialCalendarEvent.user_id == user_id,
            )
        )
        .scalars()
        .first()
    )
    if ev is None:
        raise AppError(404, "not_found", "Calendar event not found")
    db.delete(ev)
    db.commit()


def set_occurrence_status(
    db: Session, user_id: uuid.UUID, payload: OccurrenceStatusUpdate
) -> CalendarEventOut:
    """Record paid/skipped/cancelled/upcoming status for any occurrence without modifying source SIP/loan config."""
    source_type = payload.source_type or "manual"
    source_record_id = payload.source_record_id

    row = None
    if source_record_id is not None:
        row = (
            db.execute(
                select(FinancialCalendarEvent).where(
                    FinancialCalendarEvent.user_id == user_id,
                    FinancialCalendarEvent.source_type == source_type,
                    FinancialCalendarEvent.source_record_id == source_record_id,
                    FinancialCalendarEvent.event_date == payload.event_date,
                )
            )
            .scalars()
            .first()
        )
        # If it is a single-occurrence manual event itself:
        if row is None and source_type == "manual":
            direct = (
                db.execute(
                    select(FinancialCalendarEvent).where(
                        FinancialCalendarEvent.id == source_record_id,
                        FinancialCalendarEvent.user_id == user_id,
                    )
                )
                .scalars()
                .first()
            )
            if direct is not None and direct.event_date == payload.event_date:
                row = direct

    now = datetime.now(timezone.utc)
    if row is None:
        row = FinancialCalendarEvent(
            user_id=user_id,
            source_type=source_type,
            source_record_id=source_record_id,
            event_type=payload.event_type,
            title=payload.title,
            institution=payload.institution,
            event_date=payload.event_date,
            amount=payload.amount,
            currency=payload.currency,
            is_income=payload.is_income,
            status=payload.status,
            is_auto_generated=(source_type != "manual"),
            reminder_days_before=payload.reminder_days_before,
            notes=payload.notes,
            completed_at=now if payload.status == "paid" else None,
        )
        db.add(row)
    else:
        row.status = payload.status
        if payload.notes is not None:
            row.notes = payload.notes
        if payload.reminder_days_before is not None:
            row.reminder_days_before = payload.reminder_days_before
        row.completed_at = now if payload.status == "paid" else None

    db.commit()
    db.refresh(row)

    return CalendarEventOut(
        occurrence_key=f"{source_type}:{source_record_id or row.id}:{row.event_date.isoformat()}",
        stored_event_id=row.id,
        source_type=row.source_type,
        source_record_id=row.source_record_id,
        event_type=row.event_type,  # type: ignore[arg-type]
        title=row.title,
        institution=row.institution,
        event_date=row.event_date,
        amount=row.amount,
        currency=row.currency,
        is_income=row.is_income,
        is_investment=row.event_type in ("sip", "fd_maturity", "rd_installment"),
        status=_compute_status(row.event_date, date.today(), row.status),  # type: ignore[arg-type]
        is_auto_generated=row.is_auto_generated,
        reminder_days_before=row.reminder_days_before or [],
        notes=row.notes,
    )
