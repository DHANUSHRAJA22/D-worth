"""Personal Money Manager calculation engine, sync service, and companion logic.

Accounting invariants (strictly enforced with Decimal arithmetic):
1. Received income ONLY enters ``total_income`` and ``remaining_available_balance``.
   Expected income is tracked separately.
2. Consumption ``total_expenses`` includes ONLY ``tx_type == 'expense'`` with
   ``commitment_kind IN (None, 'none')``.
3. SIPs, direct investments, FDs, RDs, and emergency fund contributions are
   ``tx_type == 'savings'`` — NEVER consumption expenses.
4. Insurance premiums, loan EMIs, and tax payments are ``financial_commitments``
   — NEVER double-counted inside consumption ``total_expenses``.
5. Credit card purchases count as expenses when recorded; credit card bill
   payments (``commitment_kind == 'card_bill_payment'``) and internal transfers
   (``tx_type == 'transfer'``) NEVER count as income or expense.
6. NO automatic carry-forward: each period starts from ``0.00`` unless the user
   explicitly sets an opening balance override for that ``period_key``.
   Savings/investment records are never reset or deleted at month-end.
"""

from __future__ import annotations

import calendar as pycal
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.calendar import FinancialCalendarEvent
from app.models.cards import BankCard
from app.models.goals import FinancialGoal, GoalContribution
from app.models.ledger import Transaction as LedgerTransaction
from app.models.liabilities import Liability
from app.models.money_manager import (
    MoneyAchievement,
    MoneyAllocationPlan,
    MoneyBudget,
    MoneyCategory,
    MoneyCompanionLog,
    MoneyPreference,
    MoneyTransaction,
)
from app.models.recurring import RecurringExecution, RecurringRule
from app.schemas.money_manager import (
    AchievementOut,
    AllocationItemIn,
    AllocationPlanOut,
    AllocationPlanSave,
    AllocationSlice,
    BudgetAlertOut,
    BudgetListOut,
    BudgetUpsert,
    CategoryCreate,
    CategoryExpenseOut,
    CategoryOut,
    CompanionLogOut,
    CompanionStateOut,
    EmergencyFundOut,
    ExpenseAnalyticsOut,
    GoalsOverviewOut,
    MetricDelta,
    OverviewOut,
    PeriodInfo,
    PreferenceOut,
    PreferenceUpdate,
    ReportOut,
    SyncResultOut,
    TransactionCreate,
    TransactionOut,
    TransactionUpdate,
)

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")
TWO_DP = Decimal("0.01")

# ---------------------------------------------------------------------------
# Default categories (15 expense + income + savings + commitment + transfer)
# ---------------------------------------------------------------------------

DEFAULT_CATEGORIES: list[tuple[str, str, str, str, bool, int]] = [
    # (tx_type, name, icon, color, is_essential, sort_order)
    ("expense", "Food & Dining", "utensils", "#D4AC54", False, 10),
    ("expense", "Groceries", "basket", "#16805F", True, 20),
    ("expense", "Shopping", "bag", "#C06C4A", False, 30),
    ("expense", "Transportation", "bus", "#4A7C9B", True, 40),
    ("expense", "Fuel", "fuel", "#B88438", True, 50),
    ("expense", "Rent", "home", "#2D6A4F", True, 60),
    ("expense", "Utilities", "zap", "#5D8273", True, 70),
    ("expense", "Entertainment", "film", "#9A678C", False, 80),
    ("expense", "Travel", "plane", "#3C7D8D", False, 90),
    ("expense", "Health & Wellness", "heart", "#4CD4A4", True, 100),
    ("expense", "Personal Care", "sparkles", "#B58D78", False, 110),
    ("expense", "Subscriptions", "repeat", "#747B8C", False, 120),
    ("expense", "Education", "book", "#4C6A92", True, 130),
    ("expense", "Family", "users", "#8F6A26", True, 140),
    ("expense", "Other", "tag", "#7F8782", False, 150),
    # Income
    ("income", "Salary", "briefcase", "#16805F", False, 210),
    ("income", "Freelance", "laptop", "#4CD4A4", False, 220),
    ("income", "Business", "building", "#2D6A4F", False, 230),
    ("income", "Bonus", "award", "#D4AC54", False, 240),
    ("income", "Incentives", "trending", "#B88438", False, 250),
    ("income", "Dividends", "coins", "#4A7C9B", False, 260),
    ("income", "Interest", "percent", "#5D8273", False, 270),
    ("income", "Rental Income", "key", "#8F6A26", False, 280),
    ("income", "Other Income", "wallet", "#7F8782", False, 290),
    # Savings
    ("savings", "Mutual Fund SIP", "trending", "#16805F", False, 310),
    ("savings", "Direct Investment", "chart", "#4CD4A4", False, 320),
    ("savings", "Fixed Deposit", "vault", "#8F6A26", False, 330),
    ("savings", "Recurring Deposit", "piggy", "#D4AC54", False, 340),
    ("savings", "Emergency Fund", "shield", "#2D6A4F", False, 350),
    ("savings", "General Savings", "coins", "#5D8273", False, 360),
    ("savings", "Other Savings", "tag", "#7F8782", False, 370),
    # Commitments
    ("commitment", "Insurance", "shield", "#4A7C9B", True, 410),
    ("commitment", "Loan EMI", "landmark", "#B85C4A", True, 420),
    ("commitment", "Tax & Government", "receipt", "#8F6A26", True, 430),
    ("commitment", "Other Commitment", "file", "#7F8782", True, 440),
    # Transfers
    ("transfer", "Account Transfer", "arrows", "#6E7671", False, 510),
    ("transfer", "Credit Card Bill", "card", "#5A6577", False, 520),
]

ACHIEVEMENT_CATALOG: list[tuple[str, str, str, int, str | None]] = [
    ("first_expense", "First Step", "Logged your first manual expense.", 40, "scarf"),
    ("first_savings", "Wealth Builder", "Recorded your first savings contribution.", 60, "glasses"),
    ("income_logged", "Conscious Earner", "Recorded a received income entry.", 40, None),
    ("streak_7", "Seven-Day Rhythm", "Tracked transactions for 7 consecutive days.", 120, "headset"),
    ("budget_saver", "Steady Hand", "Finished a period within your overall monthly budget.", 100, "badge"),
    ("goal_achieved", "Milestone Reached", "Completed a financial savings goal.", 150, "crown"),
    ("emergency_starter", "Safety Net", "Built at least 1 month of essential expenses in emergency fund.", 80, None),
    ("cycle_planner", "Deliberate Planner", "Saved a customized salary allocation plan.", 50, None),
]

ALL_ACCESSORIES = ["none", "scarf", "glasses", "headset", "badge", "crown"]

MONTH_NAMES = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def _q2(value: Decimal | int | str | None) -> Decimal:
    if value is None:
        return ZERO
    return Decimal(str(value)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _fmt(value: Decimal | None) -> str:
    return f"{_q2(value):.2f}"


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:75] or "category"


def _clamp_day(year: int, month: int, day: int) -> date:
    last_day = pycal.monthrange(year, month)[1]
    return date(year, month, min(max(day, 1), last_day))


def _prev_ym(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _next_ym(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _parse_period_key(period_key: str | None, today: date | None = None) -> tuple[int, int]:
    ref = today or date.today()
    if not period_key:
        return ref.year, ref.month
    m = re.match(r"^(\d{4})-(0[1-9]|1[0-2])$", period_key.strip())
    if not m:
        raise AppError(422, "invalid_period", "period must be formatted as YYYY-MM")
    return int(m.group(1)), int(m.group(2))


def _current_period_key(pref: MoneyPreference, today: date | None = None) -> str:
    ref = today or date.today()
    if pref.cycle_mode == "salary" and pref.cycle_start_day > 1:
        if ref.day < pref.cycle_start_day:
            y, m = _prev_ym(ref.year, ref.month)
            return f"{y:04d}-{m:02d}"
    return f"{ref.year:04d}-{ref.month:02d}"


def resolve_period(
    pref: MoneyPreference, period_key: str | None = None, today: date | None = None
) -> PeriodInfo:
    if period_key is None:
        period_key = _current_period_key(pref, today)
    year, month = _parse_period_key(period_key, today)
    py, pm = _prev_ym(year, month)
    prev_key = f"{py:04d}-{pm:02d}"

    if pref.cycle_mode == "salary" and pref.cycle_start_day > 1:
        start = _clamp_day(year, month, pref.cycle_start_day)
        ny, nm = _next_ym(year, month)
        next_start = _clamp_day(ny, nm, pref.cycle_start_day)
        end = next_start - timedelta(days=1)
        label = (
            f"{start.day} {MONTH_NAMES[start.month][:3]} – "
            f"{end.day} {MONTH_NAMES[end.month][:3]} {end.year}"
        )
    else:
        last_day = pycal.monthrange(year, month)[1]
        start = date(year, month, 1)
        end = date(year, month, last_day)
        label = f"{MONTH_NAMES[month]} {year}"

    return PeriodInfo(
        period_key=f"{year:04d}-{month:02d}",
        previous_period_key=prev_key,
        label=label,
        cycle_mode=pref.cycle_mode,
        start_date=start,
        end_date=end,
        cycle_start_day=pref.cycle_start_day,
        salary_day=pref.salary_day,
    )


def ensure_default_categories(db: Session) -> None:
    existing = db.execute(
        select(MoneyCategory.tx_type, MoneyCategory.slug).where(
            MoneyCategory.user_id.is_(None),
            MoneyCategory.parent_id.is_(None),
        )
    ).all()
    existing_keys = {(row[0], row[1]) for row in existing}
    added = False
    for tx_type, name, icon, color, is_essential, sort_order in DEFAULT_CATEGORIES:
        slug = _slugify(name)
        if (tx_type, slug) not in existing_keys:
            db.add(
                MoneyCategory(
                    user_id=None,
                    parent_id=None,
                    tx_type=tx_type,
                    name=name,
                    slug=slug,
                    icon=icon,
                    color=color,
                    is_essential=is_essential,
                    is_custom=False,
                    sort_order=sort_order,
                )
            )
            added = True
    if added:
        db.commit()


def get_or_create_preferences(db: Session, user_id: uuid.UUID) -> MoneyPreference:
    pref = db.execute(
        select(MoneyPreference).where(MoneyPreference.user_id == user_id)
    ).scalar_one_or_none()
    if pref is None:
        pref = MoneyPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def get_or_create_plan(db: Session, user_id: uuid.UUID) -> MoneyAllocationPlan:
    plan = db.execute(
        select(MoneyAllocationPlan).where(MoneyAllocationPlan.user_id == user_id)
    ).scalar_one_or_none()
    if plan is None:
        plan = MoneyAllocationPlan(
            user_id=user_id,
            monthly_income=ZERO,
            items_json=[],
            opening_balance_overrides_json={},
        )
        db.add(plan)
        db.commit()
        db.refresh(plan)
    return plan


def _category_map(db: Session, user_id: uuid.UUID) -> dict[uuid.UUID, MoneyCategory]:
    ensure_default_categories(db)
    rows = db.execute(
        select(MoneyCategory).where(
            or_(MoneyCategory.user_id.is_(None), MoneyCategory.user_id == user_id)
        )
    ).scalars().all()
    return {c.id: c for c in rows}


def _find_category(
    cat_map: dict[uuid.UUID, MoneyCategory], tx_type: str, slug: str
) -> MoneyCategory | None:
    for c in cat_map.values():
        if c.parent_id is None and c.tx_type == tx_type and c.slug == slug:
            return c
    for c in cat_map.values():
        if c.parent_id is None and c.tx_type == tx_type:
            return c
    return None


def _card_map(db: Session, user_id: uuid.UUID) -> dict[uuid.UUID, BankCard]:
    rows = db.execute(
        select(BankCard).where(BankCard.user_id == user_id)
    ).scalars().all()
    return {c.id: c for c in rows}


def list_categories(
    db: Session, user_id: uuid.UUID, tx_type: str | None = None
) -> list[CategoryOut]:
    ensure_default_categories(db)
    stmt = select(MoneyCategory).where(
        or_(MoneyCategory.user_id.is_(None), MoneyCategory.user_id == user_id)
    )
    if tx_type:
        stmt = stmt.where(MoneyCategory.tx_type == tx_type)
    stmt = stmt.order_by(MoneyCategory.sort_order.asc(), MoneyCategory.name.asc())
    return [CategoryOut.model_validate(c) for c in db.execute(stmt).scalars().all()]


def create_category(
    db: Session, user_id: uuid.UUID, payload: CategoryCreate
) -> CategoryOut:
    ensure_default_categories(db)
    slug = _slugify(payload.name)
    if payload.parent_id is not None:
        parent = db.execute(
            select(MoneyCategory).where(
                MoneyCategory.id == payload.parent_id,
                or_(MoneyCategory.user_id.is_(None), MoneyCategory.user_id == user_id),
            )
        ).scalar_one_or_none()
        if parent is None:
            raise AppError(404, "category_not_found", "Parent category not found")
    dup = db.execute(
        select(MoneyCategory).where(
            MoneyCategory.user_id == user_id,
            MoneyCategory.tx_type == payload.tx_type,
            MoneyCategory.parent_id == payload.parent_id,
            MoneyCategory.slug == slug,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise AppError(409, "duplicate_category", "Category already exists")
    cat = MoneyCategory(
        user_id=user_id,
        parent_id=payload.parent_id,
        tx_type=payload.tx_type,
        name=payload.name.strip(),
        slug=slug,
        icon=payload.icon,
        color=payload.color,
        is_essential=payload.is_essential,
        is_custom=True,
        sort_order=900,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryOut.model_validate(cat)


def delete_category(db: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> None:
    cat = db.execute(
        select(MoneyCategory).where(
            MoneyCategory.id == category_id,
            MoneyCategory.user_id == user_id,
            MoneyCategory.is_custom.is_(True),
        )
    ).scalar_one_or_none()
    if cat is None:
        raise AppError(404, "category_not_found", "Custom category not found")
    db.delete(cat)
    db.commit()


# ---------------------------------------------------------------------------
# Transaction formatting & CRUD
# ---------------------------------------------------------------------------


def _serialize_tx(
    tx: MoneyTransaction,
    cat_map: dict[uuid.UUID, MoneyCategory],
    card_map: dict[uuid.UUID, BankCard],
) -> TransactionOut:
    cat = cat_map.get(tx.category_id) if tx.category_id else None
    sub = cat_map.get(tx.subcategory_id) if tx.subcategory_id else None
    card = card_map.get(tx.card_id) if tx.card_id else None
    card_label = (
        f"{card.bank_name} {card.card_name}" + (f" ••{card.last_four}" if card.last_four else "")
        if card
        else None
    )
    return TransactionOut(
        id=tx.id,
        tx_type=tx.tx_type,
        amount=_fmt(tx.amount),
        currency=tx.currency,
        category_id=tx.category_id,
        category_name=cat.name if cat else None,
        category_icon=cat.icon if cat else None,
        category_color=cat.color if cat else None,
        is_essential=bool(cat.is_essential) if cat else False,
        subcategory_id=tx.subcategory_id,
        subcategory_name=sub.name if sub else None,
        tx_date=tx.tx_date,
        merchant=tx.merchant,
        payment_method=tx.payment_method,
        account_label=tx.account_label,
        card_id=tx.card_id,
        card_label=card_label,
        description=tx.description,
        notes=tx.notes,
        has_receipt=bool(tx.receipt_stored_name),
        receipt_filename=tx.receipt_filename,
        is_recurring=tx.is_recurring,
        recurring_frequency=tx.recurring_frequency,
        income_status=tx.income_status,
        savings_kind=tx.savings_kind,
        commitment_kind=tx.commitment_kind,
        principal_component=_fmt(tx.principal_component) if tx.principal_component is not None else None,
        interest_component=_fmt(tx.interest_component) if tx.interest_component is not None else None,
        is_synced=tx.is_synced,
        is_excluded=tx.is_excluded,
        source_module=tx.source_module,
        source_record_id=tx.source_record_id,
        sync_status=tx.sync_status,
        created_at=tx.created_at,
        updated_at=tx.updated_at,
    )


def _normalize_tx_fields(
    tx_type: str,
    income_status: str | None,
    savings_kind: str | None,
    commitment_kind: str | None,
) -> tuple[str | None, str | None, str | None]:
    if tx_type == "income":
        return (income_status or "received", None, "none")
    if tx_type == "savings":
        return (None, savings_kind or "general", "none")
    if tx_type == "commitment":
        return (None, None, commitment_kind or "other")
    if tx_type == "transfer":
        ck = commitment_kind if commitment_kind == "card_bill_payment" else "none"
        return (None, None, ck)
    # expense
    ck = commitment_kind or "none"
    return (None, None, ck)


def create_transaction(
    db: Session, user_id: uuid.UUID, payload: TransactionCreate
) -> TransactionOut:
    cat_map = _category_map(db, user_id)
    card_map = _card_map(db, user_id)
    if payload.category_id and payload.category_id not in cat_map:
        raise AppError(404, "category_not_found", "Selected category not found")
    if payload.card_id and payload.card_id not in card_map:
        raise AppError(404, "card_not_found", "Selected card not found")

    inc_status, sav_kind, com_kind = _normalize_tx_fields(
        payload.tx_type,
        payload.income_status,
        payload.savings_kind,
        payload.commitment_kind,
    )
    tx = MoneyTransaction(
        user_id=user_id,
        tx_type=payload.tx_type,
        amount=_q2(payload.amount),
        currency=payload.currency,
        category_id=payload.category_id,
        subcategory_id=payload.subcategory_id,
        tx_date=payload.tx_date,
        merchant=payload.merchant.strip() if payload.merchant else None,
        payment_method=payload.payment_method,
        account_label=payload.account_label.strip() if payload.account_label else None,
        card_id=payload.card_id,
        description=payload.description.strip() if payload.description else None,
        notes=payload.notes.strip() if payload.notes else None,
        is_recurring=payload.is_recurring,
        recurring_frequency=payload.recurring_frequency if payload.is_recurring else None,
        income_status=inc_status,
        savings_kind=sav_kind,
        commitment_kind=com_kind,
        principal_component=_q2(payload.principal_component) if payload.principal_component is not None else None,
        interest_component=_q2(payload.interest_component) if payload.interest_component is not None else None,
        is_synced=False,
        is_excluded=False,
    )
    db.add(tx)
    db.flush()
    _update_streak_and_achievements(db, user_id, activity_date=date.today())
    db.commit()
    db.refresh(tx)
    return _serialize_tx(tx, cat_map, card_map)


def update_transaction(
    db: Session, user_id: uuid.UUID, tx_id: uuid.UUID, payload: TransactionUpdate
) -> TransactionOut:
    tx = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.id == tx_id, MoneyTransaction.user_id == user_id
        )
    ).scalar_one_or_none()
    if tx is None:
        raise AppError(404, "transaction_not_found", "Transaction not found")

    data = payload.model_dump(exclude_unset=True)
    cat_map = _category_map(db, user_id)
    card_map = _card_map(db, user_id)
    if data.get("category_id") and data["category_id"] not in cat_map:
        raise AppError(404, "category_not_found", "Selected category not found")
    if data.get("card_id") and data["card_id"] not in card_map:
        raise AppError(404, "card_not_found", "Selected card not found")

    for field, value in data.items():
        if field == "amount" and value is not None:
            setattr(tx, field, _q2(value))
        elif field in ("principal_component", "interest_component"):
            setattr(tx, field, _q2(value) if value is not None else None)
        else:
            setattr(tx, field, value)

    if any(k in data for k in ("tx_type", "income_status", "savings_kind", "commitment_kind")):
        inc_status, sav_kind, com_kind = _normalize_tx_fields(
            tx.tx_type, tx.income_status, tx.savings_kind, tx.commitment_kind
        )
        tx.income_status = inc_status
        tx.savings_kind = sav_kind
        tx.commitment_kind = com_kind

    if tx.is_recurring is False:
        tx.recurring_frequency = None

    db.commit()
    db.refresh(tx)
    return _serialize_tx(tx, cat_map, card_map)


def duplicate_transaction(
    db: Session, user_id: uuid.UUID, tx_id: uuid.UUID
) -> TransactionOut:
    tx = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.id == tx_id, MoneyTransaction.user_id == user_id
        )
    ).scalar_one_or_none()
    if tx is None:
        raise AppError(404, "transaction_not_found", "Transaction not found")
    copy = MoneyTransaction(
        user_id=user_id,
        tx_type=tx.tx_type,
        amount=tx.amount,
        currency=tx.currency,
        category_id=tx.category_id,
        subcategory_id=tx.subcategory_id,
        tx_date=date.today(),
        merchant=tx.merchant,
        payment_method=tx.payment_method,
        account_label=tx.account_label,
        card_id=tx.card_id,
        description=tx.description,
        notes=tx.notes,
        is_recurring=False,
        income_status=tx.income_status,
        savings_kind=tx.savings_kind,
        commitment_kind=tx.commitment_kind,
        principal_component=tx.principal_component,
        interest_component=tx.interest_component,
        is_synced=False,
        is_excluded=False,
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return _serialize_tx(copy, _category_map(db, user_id), _card_map(db, user_id))


def delete_transaction(db: Session, user_id: uuid.UUID, tx_id: uuid.UUID) -> None:
    tx = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.id == tx_id, MoneyTransaction.user_id == user_id
        )
    ).scalar_one_or_none()
    if tx is None:
        raise AppError(404, "transaction_not_found", "Transaction not found")
    db.delete(tx)
    db.commit()


def list_transactions(
    db: Session,
    user_id: uuid.UUID,
    *,
    period_key: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    tx_type: str | None = None,
    category_id: uuid.UUID | None = None,
    payment_method: str | None = None,
    card_id: uuid.UUID | None = None,
    merchant: str | None = None,
    search: str | None = None,
    include_excluded: bool = True,
    sort: str = "date_desc",
    limit: int = 200,
) -> list[TransactionOut]:
    pref = get_or_create_preferences(db, user_id)
    stmt = select(MoneyTransaction).where(MoneyTransaction.user_id == user_id)
    if period_key and not (start_date or end_date):
        p = resolve_period(pref, period_key)
        stmt = stmt.where(
            MoneyTransaction.tx_date >= p.start_date,
            MoneyTransaction.tx_date <= p.end_date,
        )
    if start_date:
        stmt = stmt.where(MoneyTransaction.tx_date >= start_date)
    if end_date:
        stmt = stmt.where(MoneyTransaction.tx_date <= end_date)
    if tx_type:
        stmt = stmt.where(MoneyTransaction.tx_type == tx_type)
    if category_id:
        stmt = stmt.where(
            or_(
                MoneyTransaction.category_id == category_id,
                MoneyTransaction.subcategory_id == category_id,
            )
        )
    if payment_method:
        stmt = stmt.where(MoneyTransaction.payment_method == payment_method)
    if card_id:
        stmt = stmt.where(MoneyTransaction.card_id == card_id)
    if merchant:
        stmt = stmt.where(MoneyTransaction.merchant.ilike(f"%{merchant.strip()}%"))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                MoneyTransaction.merchant.ilike(pattern),
                MoneyTransaction.description.ilike(pattern),
                MoneyTransaction.notes.ilike(pattern),
                MoneyTransaction.account_label.ilike(pattern),
            )
        )
    if not include_excluded:
        stmt = stmt.where(MoneyTransaction.is_excluded.is_(False))

    order_map = {
        "date_desc": (MoneyTransaction.tx_date.desc(), MoneyTransaction.created_at.desc()),
        "date_asc": (MoneyTransaction.tx_date.asc(), MoneyTransaction.created_at.asc()),
        "amount_desc": (MoneyTransaction.amount.desc(), MoneyTransaction.tx_date.desc()),
        "amount_asc": (MoneyTransaction.amount.asc(), MoneyTransaction.tx_date.desc()),
    }
    stmt = stmt.order_by(*order_map.get(sort, order_map["date_desc"])).limit(min(limit, 500))
    rows = db.execute(stmt).scalars().all()
    cat_map = _category_map(db, user_id)
    card_map = _card_map(db, user_id)
    return [_serialize_tx(tx, cat_map, card_map) for tx in rows]


# ---------------------------------------------------------------------------
# Strict core accounting engine
# ---------------------------------------------------------------------------


def _classify_commitment_bucket(tx: MoneyTransaction) -> str | None:
    """Return commitment bucket name if tx is a commitment, else None."""
    if tx.commitment_kind == "card_bill_payment":
        return None  # Card bill payment is settlement/transfer, never double-counted
    if tx.tx_type == "commitment":
        return tx.commitment_kind or "other"
    if tx.tx_type == "expense" and tx.commitment_kind in (
        "insurance",
        "loan_emi",
        "tax",
        "other",
    ):
        return tx.commitment_kind
    return None


def _compute_metrics_for_rows(
    rows: list[MoneyTransaction],
    cat_map: dict[uuid.UUID, MoneyCategory],
    opening_balance: Decimal,
) -> dict:
    total_income = ZERO
    expected_income = ZERO
    total_expenses = ZERO
    essential_expenses = ZERO
    lifestyle_expenses = ZERO
    total_savings = ZERO
    insurance_commitments = ZERO
    loan_emi_commitments = ZERO
    loan_principal_total = ZERO
    loan_interest_total = ZERO
    tax_commitments = ZERO
    other_commitments = ZERO
    card_bill_payments = ZERO
    internal_transfers = ZERO
    savings_by_kind: dict[str, Decimal] = defaultdict(lambda: ZERO)
    expense_by_category: dict[uuid.UUID | None, Decimal] = defaultdict(lambda: ZERO)
    expense_tx_rows: list[MoneyTransaction] = []
    synced_count = 0

    for tx in rows:
        if tx.is_synced:
            synced_count += 1
        if tx.is_excluded:
            continue

        amt = _q2(tx.amount)

        if tx.commitment_kind == "card_bill_payment":
            card_bill_payments += amt
            continue

        if tx.tx_type == "income":
            if (tx.income_status or "received") == "received":
                total_income += amt
            else:
                expected_income += amt
            continue

        if tx.tx_type == "savings":
            total_savings += amt
            savings_by_kind[tx.savings_kind or "general"] += amt
            continue

        if tx.tx_type == "transfer":
            internal_transfers += amt
            continue

        commitment_bucket = _classify_commitment_bucket(tx)
        if commitment_bucket is not None:
            if commitment_bucket == "insurance":
                insurance_commitments += amt
            elif commitment_bucket == "loan_emi":
                loan_emi_commitments += amt
                if tx.principal_component is not None:
                    loan_principal_total += _q2(tx.principal_component)
                if tx.interest_component is not None:
                    loan_interest_total += _q2(tx.interest_component)
            elif commitment_bucket == "tax":
                tax_commitments += amt
            else:
                other_commitments += amt
            continue

        # Pure consumption expense
        total_expenses += amt
        expense_tx_rows.append(tx)
        expense_by_category[tx.category_id] += amt
        cat = cat_map.get(tx.category_id) if tx.category_id else None
        if cat and cat.is_essential:
            essential_expenses += amt
        else:
            lifestyle_expenses += amt

    financial_commitments = (
        insurance_commitments + loan_emi_commitments + tax_commitments + other_commitments
    )
    total_cash_outflow = total_expenses + total_savings + financial_commitments
    remaining_available = opening_balance + total_income - total_cash_outflow
    savings_rate_pct = (
        _q2((total_savings / total_income) * HUNDRED) if total_income > ZERO else ZERO
    )

    return {
        "opening_balance": _q2(opening_balance),
        "total_income": _q2(total_income),
        "expected_income": _q2(expected_income),
        "total_expenses": _q2(total_expenses),
        "essential_expenses": _q2(essential_expenses),
        "lifestyle_expenses": _q2(lifestyle_expenses),
        "total_savings": _q2(total_savings),
        "financial_commitments": _q2(financial_commitments),
        "insurance_commitments": _q2(insurance_commitments),
        "loan_emi_commitments": _q2(loan_emi_commitments),
        "loan_principal_total": _q2(loan_principal_total),
        "loan_interest_total": _q2(loan_interest_total),
        "tax_commitments": _q2(tax_commitments),
        "other_commitments": _q2(other_commitments),
        "card_bill_payments": _q2(card_bill_payments),
        "internal_transfers": _q2(internal_transfers),
        "total_cash_outflow": _q2(total_cash_outflow),
        "remaining_available": _q2(remaining_available),
        "savings_rate_pct": savings_rate_pct,
        "savings_by_kind": dict(savings_by_kind),
        "expense_by_category": dict(expense_by_category),
        "expense_tx_rows": expense_tx_rows,
        "synced_count": synced_count,
    }


def _fetch_period_rows(
    db: Session, user_id: uuid.UUID, start: date, end: date
) -> list[MoneyTransaction]:
    return (
        db.execute(
            select(MoneyTransaction)
            .where(
                MoneyTransaction.user_id == user_id,
                MoneyTransaction.tx_date >= start,
                MoneyTransaction.tx_date <= end,
            )
            .order_by(MoneyTransaction.tx_date.desc(), MoneyTransaction.created_at.desc())
        )
        .scalars()
        .all()
    )


def _metric_delta(
    current: Decimal, previous: Decimal, income_denom: Decimal, is_pct: bool = False
) -> MetricDelta:
    delta = _q2(current - previous)
    delta_pct: str | None = None
    if not is_pct and previous > ZERO:
        delta_pct = _fmt((delta / previous) * HUNDRED)
    pct_of_income: str | None = None
    if not is_pct and income_denom > ZERO:
        pct_of_income = _fmt((current / income_denom) * HUNDRED)
    return MetricDelta(
        current=_fmt(current),
        previous=_fmt(previous),
        delta=_fmt(delta),
        delta_pct=delta_pct,
        pct_of_income=pct_of_income,
    )


def _explicit_opening(plan: MoneyAllocationPlan, period_key: str) -> Decimal:
    overrides = plan.opening_balance_overrides_json or {}
    raw = overrides.get(period_key)
    if raw is None or raw == "":
        return ZERO
    try:
        val = Decimal(str(raw))
        return _q2(val) if val >= ZERO else ZERO
    except Exception:
        return ZERO


def _budget_alerts_for_period(
    db: Session,
    user_id: uuid.UUID,
    period_key: str,
    cat_map: dict[uuid.UUID, MoneyCategory],
    metrics: dict,
) -> tuple[BudgetAlertOut | None, list[BudgetAlertOut]]:
    budgets = (
        db.execute(
            select(MoneyBudget).where(
                MoneyBudget.user_id == user_id, MoneyBudget.period_key == period_key
            )
        )
        .scalars()
        .all()
    )
    overall: BudgetAlertOut | None = None
    categories: list[BudgetAlertOut] = []

    for b in budgets:
        limit = _q2(b.limit_amount)
        if b.category_id is None:
            spent = metrics["total_expenses"]
            label = "Overall monthly budget"
            color = "#16805F"
        else:
            spent = _q2(metrics["expense_by_category"].get(b.category_id, ZERO))
            cat = cat_map.get(b.category_id)
            label = cat.name if cat else "Category"
            color = cat.color if cat else "#16805F"
        remaining = _q2(limit - spent)
        pct = _q2((spent / limit) * HUNDRED) if limit > ZERO else ZERO
        if pct >= HUNDRED:
            level = "exceeded" if b.warn_100 else "warn_80"
        elif pct >= Decimal("80"):
            level = "warn_80" if b.warn_80 else "ok"
        elif pct >= Decimal("50"):
            level = "warn_50" if b.warn_50 else "ok"
        else:
            level = "ok"
        item = BudgetAlertOut(
            budget_id=b.id,
            category_id=b.category_id,
            label=label,
            limit_amount=_fmt(limit),
            spent_amount=_fmt(spent),
            remaining_amount=_fmt(remaining),
            utilization_pct=_fmt(pct),
            level=level,
            color=color,
        )
        if b.category_id is None:
            overall = item
        else:
            categories.append(item)
    categories.sort(key=lambda x: Decimal(x.utilization_pct), reverse=True)
    return overall, categories


def _monthly_trend_series(
    db: Session,
    user_id: uuid.UUID,
    pref: MoneyPreference,
    anchor_period_key: str,
    cat_map: dict[uuid.UUID, MoneyCategory],
    months: int = 6,
) -> list[dict]:
    y, m = _parse_period_key(anchor_period_key)
    keys: list[str] = []
    cy, cm = y, m
    for _ in range(months):
        keys.append(f"{cy:04d}-{cm:02d}")
        cy, cm = _prev_ym(cy, cm)
    keys.reverse()

    series: list[dict] = []
    for k in keys:
        p = resolve_period(pref, k)
        rows = _fetch_period_rows(db, user_id, p.start_date, p.end_date)
        met = _compute_metrics_for_rows(rows, cat_map, ZERO)
        series.append(
            {
                "period_key": k,
                "label": MONTH_NAMES[int(k[5:7])][:3],
                "income": float(met["total_income"]),
                "expenses": float(met["total_expenses"]),
                "savings": float(met["total_savings"]),
                "commitments": float(met["financial_commitments"]),
            }
        )
    return series


# ---------------------------------------------------------------------------
# Emergency fund & adaptive salary allocation engine
# ---------------------------------------------------------------------------


def _compute_emergency_fund(
    db: Session,
    user_id: uuid.UUID,
    pref: MoneyPreference,
    current_essential: Decimal,
) -> EmergencyFundOut:
    # Sum emergency-fund contributions from MoneyTransaction (excluding synced
    # goal_contribution rows, which are already reflected in FinancialGoal.current_amount)
    ef_tx_total = db.execute(
        select(func.coalesce(func.sum(MoneyTransaction.amount), 0)).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_type == "savings",
            MoneyTransaction.savings_kind == "emergency_fund",
            MoneyTransaction.is_excluded.is_(False),
            or_(
                MoneyTransaction.source_module.is_(None),
                MoneyTransaction.source_module != "goal_contribution",
            ),
        )
    ).scalar_one()
    ef_goal_total = db.execute(
        select(func.coalesce(func.sum(FinancialGoal.current_amount), 0)).where(
            FinancialGoal.user_id == user_id,
            FinancialGoal.goal_type == "emergency",
            FinancialGoal.status != "abandoned",
        )
    ).scalar_one()
    current_balance = _q2(Decimal(str(ef_tx_total)) + Decimal(str(ef_goal_total)))

    monthly_baseline = _q2(current_essential)
    manual_target = _q2(pref.emergency_manual_target) if pref.emergency_manual_target else None
    if manual_target and manual_target > ZERO:
        target = manual_target
    elif monthly_baseline > ZERO:
        target = _q2(monthly_baseline * pref.emergency_target_months)
    else:
        target = ZERO

    remaining = _q2(max(target - current_balance, ZERO))
    completion_pct = _q2((current_balance / target) * HUNDRED) if target > ZERO else ZERO
    months_covered = (
        _fmt(current_balance / monthly_baseline) if monthly_baseline > ZERO else None
    )
    return EmergencyFundOut(
        target_months=pref.emergency_target_months,
        monthly_essential_baseline=_fmt(monthly_baseline),
        manual_target=_fmt(manual_target) if manual_target else None,
        target_amount=_fmt(target),
        current_balance=_fmt(current_balance),
        remaining_amount=_fmt(remaining),
        completion_pct=_fmt(min(completion_pct, HUNDRED)) if target > ZERO else "0.00",
        months_covered=months_covered,
    )


def _bucket_color(bucket: str) -> str:
    return {
        "essential": "#16805F",
        "lifestyle": "#D4AC54",
        "savings": "#4CD4A4",
        "emergency": "#2D6A4F",
        "fd_rd": "#8F6A26",
        "insurance": "#4A7C9B",
        "loan": "#B85C4A",
        "goals": "#3C7D8D",
        "custom": "#7F8782",
    }.get(bucket, "#7F8782")


def _recommend_allocation(
    db: Session,
    user_id: uuid.UUID,
    income: Decimal,
    metrics: dict,
    pref: MoneyPreference,
) -> tuple[list[AllocationItemIn], list[str]]:
    notes: list[str] = []
    if income <= ZERO:
        income_base = ZERO
        notes.append(
            "Record received income or enter your monthly take-home pay to generate personalized rupee amounts."
        )
    else:
        income_base = income

    # Active Loan EMIs from Liabilities
    active_loans = (
        db.execute(
            select(Liability).where(
                Liability.user_id == user_id,
                Liability.status == "active",
                Liability.liability_type != "credit_card",
            )
        )
        .scalars()
        .all()
    )
    emi_actual = _q2(
        sum((Decimal(str(l.emi_amount)) for l in active_loans), ZERO)
    )
    if metrics["loan_emi_commitments"] > emi_actual:
        emi_actual = metrics["loan_emi_commitments"]

    # Active SIP & RD commitments
    active_rules = (
        db.execute(
            select(RecurringRule).where(
                RecurringRule.user_id == user_id,
                RecurringRule.status == "active",
            )
        )
        .scalars()
        .all()
    )
    sip_actual = _q2(
        sum(
            (Decimal(str(r.amount)) for r in active_rules if r.kind in ("sip", "daily_investment")),
            ZERO,
        )
    )
    rd_actual = _q2(
        sum((Decimal(str(r.amount)) for r in active_rules if r.kind == "recurring_deposit"), ZERO)
    )
    insurance_actual = metrics["insurance_commitments"]
    ef = _compute_emergency_fund(db, user_id, pref, metrics["essential_expenses"])
    ef_pct_done = Decimal(ef.completion_pct)

    def pct_of(amt: Decimal, fallback_pct: Decimal) -> Decimal:
        if income_base <= ZERO:
            return fallback_pct
        if amt <= ZERO:
            return fallback_pct
        return _q2(min((amt / income_base) * HUNDRED, Decimal("60")))

    loan_pct = pct_of(emi_actual, ZERO)
    if emi_actual > ZERO and income_base > ZERO:
        notes.append(
            f"Active loan EMIs total ₹{emi_actual:,.2f} ({loan_pct}% of income), reserved first so repayments stay protected."
        )

    insurance_pct = pct_of(insurance_actual, Decimal("4.00") if income_base > ZERO else ZERO)
    if insurance_actual > ZERO:
        notes.append(f"Recorded insurance commitments of ₹{insurance_actual:,.2f} are preserved.")
    else:
        notes.append("No insurance premiums logged this cycle; 4% is suggested as a protection placeholder.")

    essential_pct = (
        pct_of(metrics["essential_expenses"], Decimal("32.00"))
        if metrics["essential_expenses"] > ZERO
        else Decimal("32.00")
    )
    sip_pct = pct_of(sip_actual, Decimal("15.00"))
    if sip_actual > ZERO:
        notes.append(f"Existing active SIP rules total ₹{sip_actual:,.2f}/month.")

    if ef_pct_done < Decimal("100") and Decimal(ef.target_amount) > ZERO:
        ef_pct = Decimal("10.00")
        notes.append(
            f"Emergency fund is at {ef_pct_done}% of target; prioritizing 10% to strengthen your safety buffer."
        )
    elif Decimal(ef.target_amount) == ZERO:
        ef_pct = Decimal("8.00")
        notes.append("Log essential expenses or set an emergency target to calibrate this buffer.")
    else:
        ef_pct = Decimal("3.00")
        notes.append("Emergency fund target is funded; trimming new allocation to 3% maintenance.")

    fd_rd_pct = pct_of(rd_actual, Decimal("6.00"))
    lifestyle_pct = Decimal("12.00")

    raw_items = [
        ("essential", "Essential expenses", "essential", essential_pct, "Covers groceries, rent, utilities, fuel, and core bills."),
        ("loan", "Loan commitments", "loan", loan_pct, "Protects active EMI obligations from discretionary spend."),
        ("insurance", "Insurance", "insurance", insurance_pct, "Dedicated reserve for health, life, and motor premiums."),
        ("sip", "Mutual fund SIPs", "savings", sip_pct, "Long-term wealth compounding based on active SIP rules."),
        ("emergency", "Emergency fund", "emergency", ef_pct, "Liquid reserve sized against monthly essential spend."),
        ("fd_rd", "FD / RD savings", "fd_rd", fd_rd_pct, "Capital-preservation savings bucket."),
        ("lifestyle", "Lifestyle expenses", "lifestyle", lifestyle_pct, "Dining, shopping, entertainment, and discretionary spend."),
    ]
    total_pct = sum((r[3] for r in raw_items), ZERO)
    if total_pct > HUNDRED and total_pct > ZERO:
        # Scale discretionary/savings smoothly while keeping obligations intact
        scale = HUNDRED / total_pct
        raw_items = [
            (k, lbl, b, _q2(p * scale), rat) for k, lbl, b, p, rat in raw_items
        ]

    items = [
        AllocationItemIn(
            key=k,
            label=lbl,
            bucket=b,  # type: ignore[arg-type]
            planned_pct=p,
            planned_amount=_q2((income_base * p) / HUNDRED),
            is_custom=False,
            rationale=rat,
        )
        for k, lbl, b, p, rat in raw_items
        if p > ZERO or k in ("essential", "sip", "emergency", "lifestyle")
    ]
    return items, notes


def _build_allocation_slices(
    items: list[dict], metrics: dict, income_denom: Decimal
) -> list[AllocationSlice]:
    actual_lookup = {
        "essential": metrics["essential_expenses"],
        "lifestyle": metrics["lifestyle_expenses"],
        "savings": _q2(
            metrics["savings_by_kind"].get("sip", ZERO)
            + metrics["savings_by_kind"].get("direct_investment", ZERO)
            + metrics["savings_by_kind"].get("general", ZERO)
            + metrics["savings_by_kind"].get("other", ZERO)
        ),
        "emergency": metrics["savings_by_kind"].get("emergency_fund", ZERO),
        "fd_rd": _q2(
            metrics["savings_by_kind"].get("fd", ZERO)
            + metrics["savings_by_kind"].get("rd", ZERO)
        ),
        "insurance": metrics["insurance_commitments"],
        "loan": metrics["loan_emi_commitments"],
        "goals": metrics["savings_by_kind"].get("general", ZERO),
        "custom": ZERO,
    }
    slices: list[AllocationSlice] = []
    for raw in items:
        bucket = raw.get("bucket", "custom")
        planned_amt = _q2(raw.get("planned_amount", 0))
        planned_pct = _q2(raw.get("planned_pct", 0))
        actual_amt = _q2(actual_lookup.get(bucket, ZERO))
        actual_pct = _q2((actual_amt / income_denom) * HUNDRED) if income_denom > ZERO else ZERO
        slices.append(
            AllocationSlice(
                key=raw.get("key", bucket),
                label=raw.get("label", bucket.title()),
                bucket=bucket,
                planned_amount=_fmt(planned_amt),
                planned_pct=_fmt(planned_pct),
                actual_amount=_fmt(actual_amt),
                actual_pct=_fmt(actual_pct),
                difference=_fmt(planned_amt - actual_amt),
                color=_bucket_color(bucket),
                rationale=raw.get("rationale"),
            )
        )
    return slices


# ---------------------------------------------------------------------------
# Companion mood, cooldown, streak, and achievements
# ---------------------------------------------------------------------------


def _update_streak_and_achievements(
    db: Session, user_id: uuid.UUID, activity_date: date
) -> None:
    pref = get_or_create_preferences(db, user_id)
    last = pref.companion_last_active_date
    if last is None:
        pref.companion_streak_days = 1
        pref.companion_last_active_date = activity_date
    elif activity_date == last:
        pass
    elif activity_date == last + timedelta(days=1):
        pref.companion_streak_days += 1
        pref.companion_last_active_date = activity_date
    elif activity_date > last:
        pref.companion_streak_days = 1
        pref.companion_last_active_date = activity_date

    _evaluate_achievements(db, user_id, pref)


def _unlock_achievement(
    db: Session,
    user_id: uuid.UUID,
    pref: MoneyPreference,
    existing_codes: set[str],
    code: str,
) -> None:
    if code in existing_codes:
        return
    meta = next((a for a in ACHIEVEMENT_CATALOG if a[0] == code), None)
    if not meta:
        return
    _, title, desc, xp_reward, accessory = meta
    db.add(
        MoneyAchievement(
            user_id=user_id,
            code=code,
            title=title,
            description=desc,
            xp_reward=xp_reward,
            accessory_unlock=accessory,
        )
    )
    existing_codes.add(code)
    pref.companion_xp += xp_reward
    pref.companion_level = max(1, 1 + (pref.companion_xp // 200))


def _evaluate_achievements(
    db: Session, user_id: uuid.UUID, pref: MoneyPreference
) -> None:
    existing_codes = {
        r[0]
        for r in db.execute(
            select(MoneyAchievement.code).where(MoneyAchievement.user_id == user_id)
        ).all()
    }
    # Strictly count ONLY real non-excluded, manual (or confirmed) transactions
    manual_expense = db.execute(
        select(func.count(MoneyTransaction.id)).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_type == "expense",
            MoneyTransaction.is_synced.is_(False),
            MoneyTransaction.is_excluded.is_(False),
        )
    ).scalar_one()
    if manual_expense > 0:
        _unlock_achievement(db, user_id, pref, existing_codes, "first_expense")

    savings_count = db.execute(
        select(func.count(MoneyTransaction.id)).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_type == "savings",
            MoneyTransaction.is_excluded.is_(False),
            or_(
                MoneyTransaction.is_synced.is_(False),
                MoneyTransaction.sync_status == "confirmed",
            ),
        )
    ).scalar_one()
    if savings_count > 0:
        _unlock_achievement(db, user_id, pref, existing_codes, "first_savings")

    income_count = db.execute(
        select(func.count(MoneyTransaction.id)).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_type == "income",
            MoneyTransaction.income_status == "received",
            MoneyTransaction.is_excluded.is_(False),
        )
    ).scalar_one()
    if income_count > 0:
        _unlock_achievement(db, user_id, pref, existing_codes, "income_logged")

    if pref.companion_streak_days >= 7:
        _unlock_achievement(db, user_id, pref, existing_codes, "streak_7")

    achieved_goals = db.execute(
        select(func.count(FinancialGoal.id)).where(
            FinancialGoal.user_id == user_id,
            or_(
                FinancialGoal.status == "achieved",
                FinancialGoal.current_amount >= FinancialGoal.target_amount,
            ),
        )
    ).scalar_one()
    if achieved_goals > 0:
        _unlock_achievement(db, user_id, pref, existing_codes, "goal_achieved")

    plan = get_or_create_plan(db, user_id)
    if plan.items_json:
        _unlock_achievement(db, user_id, pref, existing_codes, "cycle_planner")


def _evaluate_companion(
    db: Session,
    user_id: uuid.UUID,
    pref: MoneyPreference,
    metrics: dict,
    overall_budget: BudgetAlertOut | None,
    cat_budgets: list[BudgetAlertOut],
    tx_count: int,
) -> CompanionStateOut:
    _evaluate_achievements(db, user_id, pref)
    achieved_goal_count = db.execute(
        select(func.count(FinancialGoal.id)).where(
            FinancialGoal.user_id == user_id,
            FinancialGoal.status == "achieved",
        )
    ).scalar_one()

    exceeded_cats = [b for b in cat_budgets if b.level == "exceeded"]
    warn80_cats = [b for b in cat_budgets if b.level == "warn_80"]
    overall_exceeded = overall_budget is not None and overall_budget.level == "exceeded"
    overall_warn80 = overall_budget is not None and overall_budget.level == "warn_80"

    days_idle = (
        (date.today() - pref.companion_last_active_date).days
        if pref.companion_last_active_date
        else 99
    )

    if tx_count == 0:
        mood = "thinking"
        trigger_key = "empty_period"
        message = "Ready when you are. Log your first income or expense to bring this cycle into focus."
    elif days_idle >= 3 and datetime.now(timezone.utc).hour >= 18:
        mood = "sleeping"
        trigger_key = "idle_sleep"
        message = "All quiet here. Drop in whenever you want to log a fresh transaction."
    elif overall_exceeded or exceeded_cats:
        mood = "sad"
        trigger_key = "budget_exceeded"
        target_name = exceeded_cats[0].label if exceeded_cats else "monthly"
        message = f"Your {target_name} budget crossed 100%. Let's pause and adjust your plan gently."
    elif overall_warn80 or warn80_cats:
        mood = "worried"
        trigger_key = "budget_warn80"
        target_name = warn80_cats[0].label if warn80_cats else "monthly"
        message = f"Heads up: your {target_name} budget is past 80% consumed. Worth a quick look."
    elif (
        metrics["total_income"] > ZERO
        and metrics["total_expenses"] > metrics["total_income"] * Decimal("0.85")
    ):
        mood = "worried"
        trigger_key = "high_expense_ratio"
        message = "Spending is running close to your recorded income this cycle. Keep an eye on essentials."
    elif (
        achieved_goal_count > 0
        or (metrics["total_income"] > ZERO and metrics["savings_rate_pct"] >= Decimal("25"))
    ):
        mood = "celebrating"
        trigger_key = "strong_savings"
        message = (
            f"Brilliant pace. Your savings rate is {metrics['savings_rate_pct']:.1f}% this cycle!"
            if metrics["total_income"] > ZERO
            else "A savings goal milestone is complete. Nicely done!"
        )
    elif metrics["total_income"] > ZERO and metrics["total_savings"] == ZERO:
        mood = "encouraging"
        trigger_key = "no_savings_yet"
        message = "No savings recorded this cycle yet. Even a small transfer builds strong momentum."
    else:
        mood = "happy"
        trigger_key = "on_track"
        message = "Everything looks balanced this cycle. Steady habits are working in your favor."

    # Cooldown: only log if same trigger hasn't fired within the last 6 hours
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=6)
    recent_same = db.execute(
        select(MoneyCompanionLog).where(
            MoneyCompanionLog.user_id == user_id,
            MoneyCompanionLog.trigger_key == trigger_key,
            MoneyCompanionLog.created_at >= cutoff,
        )
    ).scalar_one_or_none()
    if recent_same is None and not pref.companion_muted:
        db.add(
            MoneyCompanionLog(
                user_id=user_id,
                mood=mood,
                message=message,
                trigger_key=trigger_key,
            )
        )
        db.commit()

    unlocked_rows = (
        db.execute(
            select(MoneyAchievement).where(MoneyAchievement.user_id == user_id)
        )
        .scalars()
        .all()
    )
    unlocked_map = {r.code: r for r in unlocked_rows}
    unlocked_accessories = ["none"]
    achievements_out: list[AchievementOut] = []
    for code, title, desc, xp_reward, acc in ACHIEVEMENT_CATALOG:
        row = unlocked_map.get(code)
        if row and acc and acc not in unlocked_accessories:
            unlocked_accessories.append(acc)
        achievements_out.append(
            AchievementOut(
                code=code,
                title=title,
                description=desc,
                xp_reward=xp_reward,
                accessory_unlock=acc,
                unlocked=row is not None,
                unlocked_at=row.unlocked_at if row else None,
            )
        )

    logs = (
        db.execute(
            select(MoneyCompanionLog)
            .where(MoneyCompanionLog.user_id == user_id)
            .order_by(MoneyCompanionLog.created_at.desc())
            .limit(12)
        )
        .scalars()
        .all()
    )
    xp_in_level = pref.companion_xp % 200
    xp_for_next = 200 - xp_in_level
    xp_pct = _fmt((Decimal(xp_in_level) / Decimal(200)) * HUNDRED)
    dismissed = bool(
        pref.companion_dismissed_until and pref.companion_dismissed_until > now
    )
    return CompanionStateOut(
        enabled=pref.companion_enabled,
        muted=pref.companion_muted,
        dismissed=dismissed,
        mood=mood,  # type: ignore[arg-type]
        message=message,
        trigger_key=trigger_key,
        xp=pref.companion_xp,
        level=pref.companion_level,
        xp_for_next_level=xp_for_next,
        xp_progress_pct=xp_pct,
        streak_days=pref.companion_streak_days,
        active_accessory=pref.companion_accessory
        if pref.companion_accessory in unlocked_accessories
        else "none",
        unlocked_accessories=unlocked_accessories,
        achievements=achievements_out,
        recent_logs=[CompanionLogOut.model_validate(l) for l in logs],
    )


# ---------------------------------------------------------------------------
# Dashboards: Overview, Expense Analytics, Budget, Goals, Reports
# ---------------------------------------------------------------------------


def get_overview(
    db: Session, user_id: uuid.UUID, period_key: str | None = None
) -> OverviewOut:
    pref = get_or_create_preferences(db, user_id)
    plan = get_or_create_plan(db, user_id)
    cat_map = _category_map(db, user_id)
    card_map = _card_map(db, user_id)
    period = resolve_period(pref, period_key)
    prev_period = resolve_period(pref, period.previous_period_key)

    rows = _fetch_period_rows(db, user_id, period.start_date, period.end_date)
    prev_rows = _fetch_period_rows(db, user_id, prev_period.start_date, prev_period.end_date)

    opening = _explicit_opening(plan, period.period_key)
    prev_opening = _explicit_opening(plan, prev_period.period_key)
    metrics = _compute_metrics_for_rows(rows, cat_map, opening)
    prev_metrics = _compute_metrics_for_rows(prev_rows, cat_map, prev_opening)

    overall_budget, cat_budgets = _budget_alerts_for_period(
        db, user_id, period.period_key, cat_map, metrics
    )

    plan_income = (
        metrics["total_income"]
        if metrics["total_income"] > ZERO
        else _q2(plan.monthly_income)
    )
    if plan.items_json:
        alloc_items = plan.items_json
    else:
        rec, _ = _recommend_allocation(db, user_id, plan_income, metrics, pref)
        alloc_items = [r.model_dump(mode="json") for r in rec]
    allocation = _build_allocation_slices(alloc_items, metrics, metrics["total_income"])

    savings_breakdown = [
        {"kind": k, "amount": _fmt(v)}
        for k, v in sorted(metrics["savings_by_kind"].items(), key=lambda x: x[1], reverse=True)
    ]

    goals = (
        db.execute(
            select(FinancialGoal)
            .where(FinancialGoal.user_id == user_id, FinancialGoal.status == "active")
            .order_by(FinancialGoal.target_date.asc())
            .limit(4)
        )
        .scalars()
        .all()
    )
    goals_preview = [
        {
            "id": str(g.id),
            "name": g.name,
            "goal_type": g.goal_type,
            "current_amount": _fmt(g.current_amount),
            "target_amount": _fmt(g.target_amount),
            "pct": _fmt(min((g.current_amount / g.target_amount) * HUNDRED, HUNDRED))
            if g.target_amount > ZERO
            else "0.00",
        }
        for g in goals
    ]

    all_alerts = ([overall_budget] if overall_budget else []) + cat_budgets
    companion = _evaluate_companion(
        db, user_id, pref, metrics, overall_budget, cat_budgets, len(rows)
    )
    trend = _monthly_trend_series(db, user_id, pref, period.period_key, cat_map, months=6)

    return OverviewOut(
        period=period,
        explicit_opening_balance=_fmt(opening),
        total_income=_metric_delta(metrics["total_income"], prev_metrics["total_income"], metrics["total_income"]),
        expected_income=_fmt(metrics["expected_income"]),
        total_expenses=_metric_delta(metrics["total_expenses"], prev_metrics["total_expenses"], metrics["total_income"]),
        essential_expenses=_fmt(metrics["essential_expenses"]),
        lifestyle_expenses=_fmt(metrics["lifestyle_expenses"]),
        total_savings=_metric_delta(metrics["total_savings"], prev_metrics["total_savings"], metrics["total_income"]),
        financial_commitments=_metric_delta(
            metrics["financial_commitments"],
            prev_metrics["financial_commitments"],
            metrics["total_income"],
        ),
        insurance_commitments=_fmt(metrics["insurance_commitments"]),
        loan_emi_commitments=_fmt(metrics["loan_emi_commitments"]),
        loan_principal_total=_fmt(metrics["loan_principal_total"]),
        loan_interest_total=_fmt(metrics["loan_interest_total"]),
        tax_commitments=_fmt(metrics["tax_commitments"]),
        card_bill_payments=_fmt(metrics["card_bill_payments"]),
        internal_transfers=_fmt(metrics["internal_transfers"]),
        total_cash_outflow=_fmt(metrics["total_cash_outflow"]),
        remaining_available_balance=_metric_delta(
            metrics["remaining_available"],
            prev_metrics["remaining_available"],
            metrics["total_income"],
        ),
        savings_rate_pct=_metric_delta(
            metrics["savings_rate_pct"],
            prev_metrics["savings_rate_pct"],
            ZERO,
            is_pct=True,
        ),
        overall_budget_limit=overall_budget.limit_amount if overall_budget else None,
        monthly_budget_remaining=overall_budget.remaining_amount if overall_budget else None,
        allocation=allocation,
        budget_alerts=all_alerts,
        savings_breakdown=savings_breakdown,
        monthly_trend=trend,
        goals_preview=goals_preview,
        recent_transactions=[_serialize_tx(tx, cat_map, card_map) for tx in rows[:8]],
        companion=companion,
        synced_count=metrics["synced_count"],
        transaction_count=len(rows),
    )


def get_expense_analytics(
    db: Session,
    user_id: uuid.UUID,
    period_key: str | None = None,
    payment_method: str | None = None,
    category_id: uuid.UUID | None = None,
    merchant: str | None = None,
) -> ExpenseAnalyticsOut:
    pref = get_or_create_preferences(db, user_id)
    cat_map = _category_map(db, user_id)
    card_map = _card_map(db, user_id)
    period = resolve_period(pref, period_key)
    prev_period = resolve_period(pref, period.previous_period_key)

    rows = _fetch_period_rows(db, user_id, period.start_date, period.end_date)
    prev_rows = _fetch_period_rows(db, user_id, prev_period.start_date, prev_period.end_date)

    # Apply optional analytics filters cleanly
    def _match_filter(tx: MoneyTransaction) -> bool:
        if payment_method and tx.payment_method != payment_method:
            return False
        if category_id and tx.category_id != category_id and tx.subcategory_id != category_id:
            return False
        if merchant and (not tx.merchant or merchant.strip().lower() not in tx.merchant.lower()):
            return False
        return True

    filtered_rows = [r for r in rows if _match_filter(r)]
    filtered_prev = [r for r in prev_rows if _match_filter(r)]

    metrics = _compute_metrics_for_rows(filtered_rows, cat_map, ZERO)
    prev_metrics = _compute_metrics_for_rows(filtered_prev, cat_map, ZERO)
    overall_budget, cat_budgets = _budget_alerts_for_period(
        db, user_id, period.period_key, cat_map, metrics
    )
    budget_by_cat = {b.category_id: b for b in cat_budgets}

    exp_rows: list[MoneyTransaction] = metrics["expense_tx_rows"]
    total_exp = metrics["total_expenses"]
    prev_total_exp = prev_metrics["total_expenses"]
    days_span = max((min(date.today(), period.end_date) - period.start_date).days + 1, 1)
    if period.end_date < date.today():
        days_span = (period.end_date - period.start_date).days + 1
    daily_avg = _q2(total_exp / days_span)

    cat_tx_count: dict[uuid.UUID | None, int] = defaultdict(int)
    for tx in exp_rows:
        cat_tx_count[tx.category_id] += 1

    all_cat_ids = set(metrics["expense_by_category"].keys()) | set(prev_metrics["expense_by_category"].keys()) | set(budget_by_cat.keys())
    categories_out: list[CategoryExpenseOut] = []
    for cid in all_cat_ids:
        cur = _q2(metrics["expense_by_category"].get(cid, ZERO))
        prev = _q2(prev_metrics["expense_by_category"].get(cid, ZERO))
        if cur == ZERO and prev == ZERO and cid not in budget_by_cat:
            continue
        cat = cat_map.get(cid) if cid else None
        b = budget_by_cat.get(cid)
        delta = _q2(cur - prev)
        delta_pct = _fmt((delta / prev) * HUNDRED) if prev > ZERO else None
        pct_exp = _fmt((cur / total_exp) * HUNDRED) if total_exp > ZERO else "0.00"
        categories_out.append(
            CategoryExpenseOut(
                category_id=cid,
                category_name=cat.name if cat else "Uncategorized",
                icon=cat.icon if cat else "tag",
                color=cat.color if cat else "#7F8782",
                is_essential=bool(cat.is_essential) if cat else False,
                total_amount=_fmt(cur),
                pct_of_expenses=pct_exp,
                tx_count=cat_tx_count.get(cid, 0),
                budget_limit=b.limit_amount if b else None,
                budget_remaining=b.remaining_amount if b else None,
                budget_utilization_pct=b.utilization_pct if b else None,
                previous_amount=_fmt(prev),
                mom_delta=_fmt(delta),
                mom_delta_pct=delta_pct,
            )
        )
    categories_out.sort(key=lambda c: Decimal(c.total_amount), reverse=True)

    # Daily trend across period
    daily_totals: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for tx in exp_rows:
        daily_totals[tx.tx_date] += _q2(tx.amount)
    daily_trend: list[dict] = []
    cur_d = period.start_date
    while cur_d <= period.end_date:
        daily_trend.append(
            {
                "date": cur_d.isoformat(),
                "label": str(cur_d.day),
                "amount": float(daily_totals.get(cur_d, ZERO)),
            }
        )
        cur_d += timedelta(days=1)

    # Weekly buckets
    weekly_totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for tx in exp_rows:
        week_idx = ((tx.tx_date - period.start_date).days // 7) + 1
        weekly_totals[week_idx] += _q2(tx.amount)
    weekly_trend = [
        {"week": f"Week {w}", "amount": float(weekly_totals.get(w, ZERO))}
        for w in range(1, 6)
        if w <= ((period.end_date - period.start_date).days // 7) + 1
    ]

    # Merchant & payment method breakdowns
    merch_totals: dict[str, dict] = defaultdict(lambda: {"amount": ZERO, "count": 0})
    pm_totals: dict[str, dict] = defaultdict(lambda: {"amount": ZERO, "count": 0})
    for tx in exp_rows:
        m_name = (tx.merchant or "").strip() or "Unspecified merchant"
        merch_totals[m_name]["amount"] += _q2(tx.amount)
        merch_totals[m_name]["count"] += 1
        pm_totals[tx.payment_method]["amount"] += _q2(tx.amount)
        pm_totals[tx.payment_method]["count"] += 1

    merchant_breakdown = [
        {
            "merchant": k,
            "amount": _fmt(v["amount"]),
            "count": v["count"],
            "pct": _fmt((v["amount"] / total_exp) * HUNDRED) if total_exp > ZERO else "0.00",
        }
        for k, v in sorted(merch_totals.items(), key=lambda x: x[1]["amount"], reverse=True)[:10]
    ]
    payment_method_breakdown = [
        {
            "method": k,
            "amount": _fmt(v["amount"]),
            "count": v["count"],
            "pct": _fmt((v["amount"] / total_exp) * HUNDRED) if total_exp > ZERO else "0.00",
        }
        for k, v in sorted(pm_totals.items(), key=lambda x: x[1]["amount"], reverse=True)
    ]

    highest_rows = sorted(exp_rows, key=lambda t: t.amount, reverse=True)[:5]
    frequent_expenses = [
        {
            "merchant": k,
            "count": v["count"],
            "total": _fmt(v["amount"]),
            "average": _fmt(v["amount"] / v["count"]) if v["count"] else "0.00",
        }
        for k, v in sorted(merch_totals.items(), key=lambda x: (x[1]["count"], x[1]["amount"]), reverse=True)[:6]
    ]

    # Deterministic insights (strictly from real recorded figures)
    insights: list[str] = []
    if total_exp > ZERO:
        insights.append(f"Your daily average consumption spend is ₹{daily_avg:,.2f} across {len(exp_rows)} transaction{'s' if len(exp_rows) != 1 else ''}.")
        if categories_out:
            top = categories_out[0]
            insights.append(f"{top.category_name} represents {top.pct_of_expenses}% of your expenses (₹{Decimal(top.total_amount):,.2f}).")
            if top.mom_delta_pct and Decimal(top.previous_amount) > ZERO:
                direction = "increased" if Decimal(top.mom_delta) > ZERO else "decreased"
                insights.append(f"{top.category_name} {direction} by {abs(Decimal(top.mom_delta_pct)):.1f}% compared with the previous period.")
        for b in cat_budgets:
            if b.level == "exceeded":
                insights.append(f"{b.label} exceeded its budget by ₹{abs(Decimal(b.remaining_amount)):,.2f}.")
            elif Decimal(b.remaining_amount) > ZERO and b.level == "warn_80":
                insights.append(f"You have ₹{Decimal(b.remaining_amount):,.2f} remaining in your {b.label} budget.")
    else:
        insights.append("No consumption expenses recorded in this period yet.")

    mom_delta = _q2(total_exp - prev_total_exp)
    mom_delta_pct = _fmt((mom_delta / prev_total_exp) * HUNDRED) if prev_total_exp > ZERO else None
    monthly_trend = _monthly_trend_series(db, user_id, pref, period.period_key, cat_map, months=6)

    return ExpenseAnalyticsOut(
        period=period,
        total_expenses=_fmt(total_exp),
        previous_total_expenses=_fmt(prev_total_exp),
        mom_delta=_fmt(mom_delta),
        mom_delta_pct=mom_delta_pct,
        daily_average=_fmt(daily_avg),
        tx_count=len(exp_rows),
        categories=categories_out,
        daily_trend=daily_trend,
        weekly_trend=weekly_trend,
        monthly_trend=monthly_trend,
        merchant_breakdown=merchant_breakdown,
        payment_method_breakdown=payment_method_breakdown,
        highest_transactions=[_serialize_tx(tx, cat_map, card_map) for tx in highest_rows],
        frequent_expenses=frequent_expenses,
        budget_vs_actual=([overall_budget] if overall_budget else []) + cat_budgets,
        insights=insights,
    )


# ---------------------------------------------------------------------------
# Budgets & Allocation Plan CRUD
# ---------------------------------------------------------------------------


def get_budgets(
    db: Session, user_id: uuid.UUID, period_key: str | None = None
) -> BudgetListOut:
    pref = get_or_create_preferences(db, user_id)
    cat_map = _category_map(db, user_id)
    period = resolve_period(pref, period_key)
    rows = _fetch_period_rows(db, user_id, period.start_date, period.end_date)
    metrics = _compute_metrics_for_rows(rows, cat_map, ZERO)
    overall, cats = _budget_alerts_for_period(db, user_id, period.period_key, cat_map, metrics)
    return BudgetListOut(period=period, overall=overall, categories=cats)


def upsert_budget(
    db: Session, user_id: uuid.UUID, payload: BudgetUpsert
) -> BudgetListOut:
    if payload.category_id is not None:
        cat_map = _category_map(db, user_id)
        if payload.category_id not in cat_map:
            raise AppError(404, "category_not_found", "Category not found")
    existing = db.execute(
        select(MoneyBudget).where(
            MoneyBudget.user_id == user_id,
            MoneyBudget.period_key == payload.period_key,
            MoneyBudget.category_id.is_(None)
            if payload.category_id is None
            else MoneyBudget.category_id == payload.category_id,
        )
    ).scalar_one_or_none()
    if existing:
        existing.limit_amount = _q2(payload.limit_amount)
        existing.warn_50 = payload.warn_50
        existing.warn_80 = payload.warn_80
        existing.warn_100 = payload.warn_100
    else:
        db.add(
            MoneyBudget(
                user_id=user_id,
                period_key=payload.period_key,
                category_id=payload.category_id,
                limit_amount=_q2(payload.limit_amount),
                warn_50=payload.warn_50,
                warn_80=payload.warn_80,
                warn_100=payload.warn_100,
            )
        )
    db.commit()
    return get_budgets(db, user_id, payload.period_key)


def delete_budget(db: Session, user_id: uuid.UUID, budget_id: uuid.UUID) -> None:
    b = db.execute(
        select(MoneyBudget).where(
            MoneyBudget.id == budget_id, MoneyBudget.user_id == user_id
        )
    ).scalar_one_or_none()
    if b is None:
        raise AppError(404, "budget_not_found", "Budget not found")
    db.delete(b)
    db.commit()


def get_allocation_plan(
    db: Session, user_id: uuid.UUID, period_key: str | None = None
) -> AllocationPlanOut:
    pref = get_or_create_preferences(db, user_id)
    plan = get_or_create_plan(db, user_id)
    cat_map = _category_map(db, user_id)
    period = resolve_period(pref, period_key)
    rows = _fetch_period_rows(db, user_id, period.start_date, period.end_date)
    opening = _explicit_opening(plan, period.period_key)
    metrics = _compute_metrics_for_rows(rows, cat_map, opening)

    effective_income = (
        metrics["total_income"] if metrics["total_income"] > ZERO else _q2(plan.monthly_income)
    )
    recommended, notes = _recommend_allocation(db, user_id, effective_income, metrics, pref)
    is_saved = bool(plan.items_json)
    active_items = plan.items_json if is_saved else [r.model_dump(mode="json") for r in recommended]
    income_basis = _q2(plan.monthly_income) if is_saved and plan.monthly_income > ZERO else effective_income
    slices = _build_allocation_slices(active_items, metrics, metrics["total_income"])
    total_pct = _q2(sum((Decimal(s.planned_pct) for s in slices), ZERO))
    total_amt = _q2(sum((Decimal(s.planned_amount) for s in slices), ZERO))
    unalloc_pct = _q2(max(HUNDRED - total_pct, ZERO))
    unalloc_amt = _q2(max(income_basis - total_amt, ZERO))

    return AllocationPlanOut(
        period=period,
        monthly_income=_fmt(income_basis),
        is_saved=is_saved,
        total_allocated_pct=_fmt(total_pct),
        total_allocated_amount=_fmt(total_amt),
        unallocated_pct=_fmt(unalloc_pct),
        unallocated_amount=_fmt(unalloc_amt),
        items=slices,
        recommended_items=recommended,
        recommendation_notes=notes,
        explicit_opening_balance=_fmt(opening),
    )


def save_allocation_plan(
    db: Session, user_id: uuid.UUID, payload: AllocationPlanSave, period_key: str | None = None
) -> AllocationPlanOut:
    plan = get_or_create_plan(db, user_id)
    plan.monthly_income = _q2(payload.monthly_income)
    plan.items_json = [item.model_dump(mode="json") for item in payload.items]
    pref = get_or_create_preferences(db, user_id)
    _evaluate_achievements(db, user_id, pref)
    db.commit()
    return get_allocation_plan(db, user_id, period_key)


def set_opening_balance(
    db: Session, user_id: uuid.UUID, period_key: str, amount: Decimal
) -> dict:
    plan = get_or_create_plan(db, user_id)
    overrides = dict(plan.opening_balance_overrides_json or {})
    overrides[period_key] = _fmt(amount)
    plan.opening_balance_overrides_json = overrides
    db.commit()
    return {"period_key": period_key, "explicit_opening_balance": _fmt(amount)}


# ---------------------------------------------------------------------------
# Preferences, Goals & Reports
# ---------------------------------------------------------------------------


def get_preferences_out(db: Session, user_id: uuid.UUID) -> PreferenceOut:
    pref = get_or_create_preferences(db, user_id)
    return PreferenceOut(
        cycle_mode=pref.cycle_mode,
        salary_day=pref.salary_day,
        cycle_start_day=pref.cycle_start_day,
        emergency_target_months=pref.emergency_target_months,
        emergency_manual_target=_fmt(pref.emergency_manual_target) if pref.emergency_manual_target else None,
        companion_enabled=pref.companion_enabled,
        companion_muted=pref.companion_muted,
        companion_accessory=pref.companion_accessory,
        companion_dismissed_until=pref.companion_dismissed_until,
    )


def update_preferences(
    db: Session, user_id: uuid.UUID, payload: PreferenceUpdate
) -> PreferenceOut:
    pref = get_or_create_preferences(db, user_id)
    data = payload.model_dump(exclude_unset=True)
    dismiss_hours = data.pop("dismiss_hours", None)
    for k, v in data.items():
        if k == "emergency_manual_target":
            setattr(pref, k, _q2(v) if v is not None else None)
        else:
            setattr(pref, k, v)
    if dismiss_hours is not None:
        if dismiss_hours == 0:
            pref.companion_dismissed_until = None
        else:
            pref.companion_dismissed_until = datetime.now(timezone.utc) + timedelta(
                hours=dismiss_hours
            )
    db.commit()
    db.refresh(pref)
    return get_preferences_out(db, user_id)


def get_goals_overview(
    db: Session, user_id: uuid.UUID, period_key: str | None = None
) -> GoalsOverviewOut:
    pref = get_or_create_preferences(db, user_id)
    cat_map = _category_map(db, user_id)
    period = resolve_period(pref, period_key)
    rows = _fetch_period_rows(db, user_id, period.start_date, period.end_date)
    metrics = _compute_metrics_for_rows(rows, cat_map, ZERO)
    ef = _compute_emergency_fund(db, user_id, pref, metrics["essential_expenses"])

    goals = (
        db.execute(
            select(FinancialGoal)
            .where(FinancialGoal.user_id == user_id)
            .order_by(FinancialGoal.status.asc(), FinancialGoal.target_date.asc())
        )
        .scalars()
        .all()
    )
    goals_list = [
        {
            "id": str(g.id),
            "name": g.name,
            "goal_type": g.goal_type,
            "target_amount": _fmt(g.target_amount),
            "current_amount": _fmt(g.current_amount),
            "remaining_amount": _fmt(max(g.target_amount - g.current_amount, ZERO)),
            "monthly_contribution": _fmt(g.monthly_contribution),
            "target_date": g.target_date.isoformat(),
            "status": g.status,
            "pct": _fmt(min((g.current_amount / g.target_amount) * HUNDRED, HUNDRED))
            if g.target_amount > ZERO
            else "0.00",
        }
        for g in goals
    ]
    savings_breakdown = [
        {"kind": k, "amount": _fmt(v)}
        for k, v in sorted(metrics["savings_by_kind"].items(), key=lambda x: x[1], reverse=True)
    ]
    return GoalsOverviewOut(
        period=period,
        emergency_fund=ef,
        savings_breakdown=savings_breakdown,
        total_saved_this_period=_fmt(metrics["total_savings"]),
        goals=goals_list,
    )


def get_report(
    db: Session, user_id: uuid.UUID, period_key: str | None = None
) -> ReportOut:
    pref = get_or_create_preferences(db, user_id)
    plan = get_or_create_plan(db, user_id)
    cat_map = _category_map(db, user_id)
    card_map = _card_map(db, user_id)
    period = resolve_period(pref, period_key)
    prev_period = resolve_period(pref, period.previous_period_key)

    rows = _fetch_period_rows(db, user_id, period.start_date, period.end_date)
    prev_rows = _fetch_period_rows(db, user_id, prev_period.start_date, prev_period.end_date)
    opening = _explicit_opening(plan, period.period_key)
    prev_opening = _explicit_opening(plan, prev_period.period_key)
    metrics = _compute_metrics_for_rows(rows, cat_map, opening)
    prev_metrics = _compute_metrics_for_rows(prev_rows, cat_map, prev_opening)
    overall_budget, cat_budgets = _budget_alerts_for_period(
        db, user_id, period.period_key, cat_map, metrics
    )
    analytics = get_expense_analytics(db, user_id, period.period_key)
    exp_rows = metrics["expense_tx_rows"]
    biggest_tx = max(exp_rows, key=lambda t: t.amount) if exp_rows else None
    highest_cat = (
        {
            "name": analytics.categories[0].category_name,
            "amount": analytics.categories[0].total_amount,
            "pct": analytics.categories[0].pct_of_expenses,
        }
        if analytics.categories and Decimal(analytics.categories[0].total_amount) > ZERO
        else None
    )

    # Available historical periods (last 12 cycles + any period with transactions)
    available: list[dict] = []
    seen: set[str] = set()
    cy, cm = _parse_period_key(_current_period_key(pref))
    for _ in range(12):
        k = f"{cy:04d}-{cm:02d}"
        p = resolve_period(pref, k)
        available.append({"period_key": k, "label": p.label})
        seen.add(k)
        cy, cm = _prev_ym(cy, cm)

    summary_text = (
        f"In {period.label}, you received ₹{metrics['total_income']:,.2f}, "
        f"spent ₹{metrics['total_expenses']:,.2f} on consumption, "
        f"allocated ₹{metrics['total_savings']:,.2f} to savings & investments "
        f"({metrics['savings_rate_pct']:.1f}% savings rate), "
        f"covered ₹{metrics['financial_commitments']:,.2f} in commitments, "
        f"and have ₹{metrics['remaining_available']:,.2f} remaining for this cycle."
    )
    return ReportOut(
        period=period,
        available_periods=available,
        summary_text=summary_text,
        explicit_opening_balance=_fmt(opening),
        total_income=_fmt(metrics["total_income"]),
        expected_income=_fmt(metrics["expected_income"]),
        total_expenses=_fmt(metrics["total_expenses"]),
        total_savings=_fmt(metrics["total_savings"]),
        financial_commitments=_fmt(metrics["financial_commitments"]),
        card_bill_payments=_fmt(metrics["card_bill_payments"]),
        internal_transfers=_fmt(metrics["internal_transfers"]),
        remaining_available_balance=_fmt(metrics["remaining_available"]),
        savings_rate_pct=_fmt(metrics["savings_rate_pct"]),
        highest_category=highest_cat,
        biggest_transaction=_serialize_tx(biggest_tx, cat_map, card_map) if biggest_tx else None,
        budget_adherence=([overall_budget] if overall_budget else []) + cat_budgets,
        previous_comparison={
            "previous_label": prev_period.label,
            "income_delta": _fmt(metrics["total_income"] - prev_metrics["total_income"]),
            "expenses_delta": _fmt(metrics["total_expenses"] - prev_metrics["total_expenses"]),
            "savings_delta": _fmt(metrics["total_savings"] - prev_metrics["total_savings"]),
            "commitments_delta": _fmt(
                metrics["financial_commitments"] - prev_metrics["financial_commitments"]
            ),
        },
        categories=analytics.categories,
        no_carry_forward_note=(
            "Each financial period starts fresh with zero carry-forward unless you explicitly "
            "set an opening balance. Savings and investment records remain cumulative and are never reset."
        ),
    )


# ---------------------------------------------------------------------------
# Idempotent synchronization with existing D-worth modules
# ---------------------------------------------------------------------------


def _upsert_synced_tx(
    db: Session,
    *,
    user_id: uuid.UUID,
    source_module: str,
    source_record_id: uuid.UUID,
    tx_date: date,
    tx_type: str,
    amount: Decimal,
    currency: str,
    category_id: uuid.UUID | None,
    description: str,
    merchant: str | None = None,
    payment_method: str = "bank_transfer",
    card_id: uuid.UUID | None = None,
    income_status: str | None = None,
    savings_kind: str | None = None,
    commitment_kind: str | None = None,
    principal_component: Decimal | None = None,
    interest_component: Decimal | None = None,
    sync_status: str = "scheduled",
) -> str:
    """Insert or update a synced record without duplicating or overwriting user exclusions."""
    existing = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.source_module == source_module,
            MoneyTransaction.source_record_id == source_record_id,
            MoneyTransaction.tx_date == tx_date,
        )
    ).scalar_one_or_none()
    amt = _q2(amount)
    if amt <= ZERO:
        return "skipped"

    if existing is None:
        db.add(
            MoneyTransaction(
                user_id=user_id,
                tx_type=tx_type,
                amount=amt,
                currency=currency or "INR",
                category_id=category_id,
                tx_date=tx_date,
                merchant=merchant,
                payment_method=payment_method,
                card_id=card_id,
                description=description[:300],
                income_status=income_status,
                savings_kind=savings_kind,
                commitment_kind=commitment_kind,
                principal_component=_q2(principal_component) if principal_component is not None else None,
                interest_component=_q2(interest_component) if interest_component is not None else None,
                is_synced=True,
                is_excluded=False,
                source_module=source_module,
                source_record_id=source_record_id,
                sync_status=sync_status,
            )
        )
        return "created"

    changed = False
    if existing.amount != amt:
        existing.amount = amt
        changed = True
    if existing.sync_status != sync_status:
        existing.sync_status = sync_status
        changed = True
    if existing.description != description[:300]:
        existing.description = description[:300]
        changed = True
    return "updated" if changed else "skipped"


def _dates_for_day_in_range(day_of_month: int, start: date, end: date) -> list[date]:
    result: list[date] = []
    cy, cm = start.year, start.month
    while (cy, cm) <= (end.year, end.month):
        d = _clamp_day(cy, cm, day_of_month)
        if start <= d <= end:
            result.append(d)
        cy, cm = _next_ym(cy, cm)
    return result


def sync_from_dworth(
    db: Session, user_id: uuid.UUID, period_key: str | None = None
) -> SyncResultOut:
    pref = get_or_create_preferences(db, user_id)
    cat_map = _category_map(db, user_id)
    period = resolve_period(pref, period_key)
    start, end = period.start_date, period.end_date

    created = 0
    updated = 0
    skipped = 0
    by_module: dict[str, int] = defaultdict(int)

    def _record(module: str, outcome: str) -> None:
        nonlocal created, updated, skipped
        if outcome == "created":
            created += 1
            by_module[module] += 1
        elif outcome == "updated":
            updated += 1
            by_module[module] += 1
        else:
            skipped += 1

    # 1. Recurring rules & executions (SIPs, RDs, daily investments, subscriptions)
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
    executed_tx_ids: set[uuid.UUID] = set()
    for rule in rules:
        execs = (
            db.execute(
                select(RecurringExecution).where(
                    RecurringExecution.rule_id == rule.id,
                    RecurringExecution.due_date >= start,
                    RecurringExecution.due_date <= end,
                    RecurringExecution.status.in_(("executed", "tracked")),
                )
            )
            .scalars()
            .all()
        )
        for ex in execs:
            if ex.transaction_id:
                executed_tx_ids.add(ex.transaction_id)
            if rule.kind in ("sip", "daily_investment"):
                cat = _find_category(cat_map, "savings", "mutual-fund-sip" if rule.kind == "sip" else "direct-investment")
                tx_type, sav_kind = "savings", ("sip" if rule.kind == "sip" else "direct_investment")
            elif rule.kind == "recurring_deposit":
                cat = _find_category(cat_map, "savings", "recurring-deposit")
                tx_type, sav_kind = "savings", "rd"
            else:
                cat = _find_category(cat_map, "expense", "subscriptions")
                tx_type, sav_kind = "expense", None
            _record(
                "recurring_execution",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="recurring_execution",
                    source_record_id=ex.id,
                    tx_date=ex.due_date,
                    tx_type=tx_type,
                    amount=ex.amount,
                    currency=ex.currency,
                    category_id=cat.id if cat else None,
                    description=rule.label,
                    merchant=rule.label,
                    savings_kind=sav_kind,
                    commitment_kind="none",
                    sync_status="confirmed",
                ),
            )

        # Scheduled occurrence for monthly rules inside period if not already executed
        if rule.frequency == "monthly" and rule.day_of_month and not execs:
            for d in _dates_for_day_in_range(rule.day_of_month, start, end):
                if d < rule.start_date or (rule.end_date and d > rule.end_date):
                    continue
                if rule.kind in ("sip", "daily_investment"):
                    cat = _find_category(cat_map, "savings", "mutual-fund-sip" if rule.kind == "sip" else "direct-investment")
                    tx_type, sav_kind = "savings", ("sip" if rule.kind == "sip" else "direct_investment")
                elif rule.kind == "recurring_deposit":
                    cat = _find_category(cat_map, "savings", "recurring-deposit")
                    tx_type, sav_kind = "savings", "rd"
                else:
                    cat = _find_category(cat_map, "expense", "subscriptions")
                    tx_type, sav_kind = "expense", None
                _record(
                    "recurring_rule",
                    _upsert_synced_tx(
                        db,
                        user_id=user_id,
                        source_module="recurring_rule",
                        source_record_id=rule.id,
                        tx_date=d,
                        tx_type=tx_type,
                        amount=rule.amount,
                        currency=rule.currency,
                        category_id=cat.id if cat else None,
                        description=f"{rule.label} (scheduled)",
                        merchant=rule.label,
                        savings_kind=sav_kind,
                        commitment_kind="none",
                        sync_status="scheduled",
                    ),
                )

    # 2. Active loan EMIs (excluding credit cards to avoid double counting)
    emi_cat = _find_category(cat_map, "commitment", "loan-emi")
    loans = (
        db.execute(
            select(Liability).where(
                Liability.user_id == user_id,
                Liability.status == "active",
                Liability.liability_type != "credit_card",
                Liability.emi_amount > 0,
            )
        )
        .scalars()
        .all()
    )
    for loan in loans:
        if not loan.emi_day_of_month:
            continue
        created_d = loan.created_at.date()
        for d in _dates_for_day_in_range(loan.emi_day_of_month, start, end):
            if d < created_d:
                continue
            interest_part = None
            principal_part = None
            if loan.interest_rate_annual and loan.interest_rate_annual > ZERO:
                interest_part = _q2(
                    (loan.principal_outstanding * loan.interest_rate_annual)
                    / Decimal("1200")
                )
                principal_part = _q2(max(loan.emi_amount - interest_part, ZERO))
            _record(
                "liability",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="liability",
                    source_record_id=loan.id,
                    tx_date=d,
                    tx_type="commitment",
                    amount=loan.emi_amount,
                    currency=loan.currency,
                    category_id=emi_cat.id if emi_cat else None,
                    description=f"{loan.label} EMI",
                    merchant=loan.label,
                    commitment_kind="loan_emi",
                    principal_component=principal_part,
                    interest_component=interest_part,
                    sync_status="scheduled",
                ),
            )

    # 3. Credit card bill dues from Card Catcher (tracked as card_bill_payment, NOT expense!)
    cc_cat = _find_category(cat_map, "transfer", "credit-card-bill")
    cards = (
        db.execute(
            select(BankCard).where(
                BankCard.user_id == user_id,
                BankCard.status == "active",
                BankCard.ownership_type == "mine",
                BankCard.card_type == "credit",
            )
        )
        .scalars()
        .all()
    )
    for card in cards:
        if not card.due_day or not card.outstanding_amount or card.outstanding_amount <= ZERO:
            continue
        created_d = card.created_at.date()
        for d in _dates_for_day_in_range(card.due_day, start, end):
            if d < created_d:
                continue
            _record(
                "bank_card",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="bank_card",
                    source_record_id=card.id,
                    tx_date=d,
                    tx_type="transfer",
                    amount=card.outstanding_amount,
                    currency="INR",
                    category_id=cc_cat.id if cc_cat else None,
                    description=f"{card.bank_name} {card.card_name} bill payment",
                    merchant=card.bank_name,
                    payment_method="bank_transfer",
                    card_id=card.id,
                    commitment_kind="card_bill_payment",
                    sync_status="scheduled",
                ),
            )

    # 4. Financial Command Calendar manual events (insurance, tax, salary, RD)
    cal_events = (
        db.execute(
            select(FinancialCalendarEvent).where(
                FinancialCalendarEvent.user_id == user_id,
                FinancialCalendarEvent.is_auto_generated.is_(False),
                FinancialCalendarEvent.event_date >= start,
                FinancialCalendarEvent.event_date <= end,
                FinancialCalendarEvent.amount.is_not(None),
                FinancialCalendarEvent.amount > 0,
            )
        )
        .scalars()
        .all()
    )
    for ev in cal_events:
        if ev.status == "cancelled":
            continue
        if ev.event_type == "salary_income":
            cat = _find_category(cat_map, "income", "salary")
            _record(
                "calendar_event",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="calendar_event",
                    source_record_id=ev.id,
                    tx_date=ev.event_date,
                    tx_type="income",
                    amount=ev.amount,  # type: ignore[arg-type]
                    currency=ev.currency,
                    category_id=cat.id if cat else None,
                    description=ev.title,
                    merchant=ev.institution,
                    income_status="received" if ev.status == "paid" else "expected",
                    commitment_kind="none",
                    sync_status="confirmed" if ev.status == "paid" else "scheduled",
                ),
            )
        elif ev.event_type == "insurance":
            cat = _find_category(cat_map, "commitment", "insurance")
            _record(
                "calendar_event",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="calendar_event",
                    source_record_id=ev.id,
                    tx_date=ev.event_date,
                    tx_type="commitment",
                    amount=ev.amount,  # type: ignore[arg-type]
                    currency=ev.currency,
                    category_id=cat.id if cat else None,
                    description=ev.title,
                    merchant=ev.institution,
                    commitment_kind="insurance",
                    sync_status="confirmed" if ev.status == "paid" else "scheduled",
                ),
            )
        elif ev.event_type == "tax":
            cat = _find_category(cat_map, "commitment", "tax-government")
            _record(
                "calendar_event",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="calendar_event",
                    source_record_id=ev.id,
                    tx_date=ev.event_date,
                    tx_type="commitment",
                    amount=ev.amount,  # type: ignore[arg-type]
                    currency=ev.currency,
                    category_id=cat.id if cat else None,
                    description=ev.title,
                    merchant=ev.institution,
                    commitment_kind="tax",
                    sync_status="confirmed" if ev.status == "paid" else "scheduled",
                ),
            )
        elif ev.event_type == "rd_installment":
            cat = _find_category(cat_map, "savings", "recurring-deposit")
            _record(
                "calendar_event",
                _upsert_synced_tx(
                    db,
                    user_id=user_id,
                    source_module="calendar_event",
                    source_record_id=ev.id,
                    tx_date=ev.event_date,
                    tx_type="savings",
                    amount=ev.amount,  # type: ignore[arg-type]
                    currency=ev.currency,
                    category_id=cat.id if cat else None,
                    description=ev.title,
                    merchant=ev.institution,
                    savings_kind="rd",
                    sync_status="confirmed" if ev.status == "paid" else "scheduled",
                ),
            )

    # 5. Investment ledger dividends & interest
    div_cat = _find_category(cat_map, "income", "dividends")
    int_cat = _find_category(cat_map, "income", "interest")
    ledger_rows = (
        db.execute(
            select(LedgerTransaction).where(
                LedgerTransaction.user_id == user_id,
                LedgerTransaction.status == "posted",
                LedgerTransaction.trade_date >= start,
                LedgerTransaction.trade_date <= end,
                LedgerTransaction.transaction_type.in_(("dividend", "interest")),
            )
        )
        .scalars()
        .all()
    )
    for lt in ledger_rows:
        amt = lt.net_amount or lt.gross_amount
        if not amt or amt <= ZERO:
            continue
        is_div = lt.transaction_type == "dividend"
        _record(
            "ledger_transaction",
            _upsert_synced_tx(
                db,
                user_id=user_id,
                source_module="ledger_transaction",
                source_record_id=lt.id,
                tx_date=lt.trade_date,
                tx_type="income",
                amount=amt,
                currency=lt.currency,
                category_id=(div_cat if is_div else int_cat).id if (div_cat and int_cat) else None,
                description="Investment dividend" if is_div else "Investment interest",
                income_status="received",
                sync_status="confirmed",
            ),
        )

    # 6. Goal contributions
    ef_cat = _find_category(cat_map, "savings", "emergency-fund")
    gen_cat = _find_category(cat_map, "savings", "general-savings")
    goal_contribs = (
        db.execute(
            select(GoalContribution, FinancialGoal)
            .join(FinancialGoal, GoalContribution.goal_id == FinancialGoal.id)
            .where(
                FinancialGoal.user_id == user_id,
                GoalContribution.contribution_date >= start,
                GoalContribution.contribution_date <= end,
            )
        )
        .all()
    )
    for gc, goal in goal_contribs:
        is_ef = goal.goal_type == "emergency"
        _record(
            "goal_contribution",
            _upsert_synced_tx(
                db,
                user_id=user_id,
                source_module="goal_contribution",
                source_record_id=gc.id,
                tx_date=gc.contribution_date,
                tx_type="savings",
                amount=gc.amount,
                currency="INR",
                category_id=(ef_cat if is_ef else gen_cat).id if (ef_cat and gen_cat) else None,
                description=f"Goal: {goal.name}",
                savings_kind="emergency_fund" if is_ef else "general",
                sync_status="confirmed",
            ),
        )

    db.commit()
    return SyncResultOut(
        period_key=period.period_key,
        created=created,
        updated=updated,
        skipped=skipped,
        by_module=dict(by_module),
    )
