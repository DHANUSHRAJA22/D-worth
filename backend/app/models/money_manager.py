"""Personal Money Manager models.

Stores monthly transactions, categories/subcategories, non-rolling monthly
budgets, adaptive salary allocation plans, cycle/companion preferences,
achievements, and companion message logs.

Savings goals reuse the existing ``FinancialGoal`` and ``GoalContribution``
models to avoid duplicating records across D-worth modules.

All monetary columns use exact ``Numeric(16, 2)`` / ``Decimal`` arithmetic.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

MM_TX_TYPES = ("expense", "income", "savings", "transfer", "commitment")
MM_PAYMENT_METHODS = (
    "cash",
    "upi",
    "credit_card",
    "debit_card",
    "bank_transfer",
    "other",
)
MM_INCOME_STATUSES = ("received", "expected")
MM_SAVINGS_KINDS = (
    "sip",
    "direct_investment",
    "fd",
    "rd",
    "emergency_fund",
    "general",
    "other",
)
MM_COMMITMENT_KINDS = (
    "none",
    "insurance",
    "loan_emi",
    "card_bill_payment",
    "tax",
    "other",
)
MM_COMPANION_MOODS = (
    "happy",
    "encouraging",
    "worried",
    "sad",
    "celebrating",
    "thinking",
    "sleeping",
)


class MoneyCategory(Base):
    """System-default or user-defined transaction category / subcategory."""

    __tablename__ = "mm_categories"
    __table_args__ = (
        CheckConstraint(
            "tx_type IN ('expense','income','savings','transfer','commitment')",
            name="ck_mm_categories_tx_type",
        ),
        Index(
            "uq_mm_categories_system_slug",
            "tx_type",
            "slug",
            unique=True,
            postgresql_where=text("user_id IS NULL AND parent_id IS NULL"),
        ),
        Index(
            "uq_mm_categories_user_slug",
            "user_id",
            "tx_type",
            "slug",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL AND parent_id IS NULL"),
        ),
        Index(
            "uq_mm_categories_user_parent_slug",
            "user_id",
            "parent_id",
            "slug",
            unique=True,
            postgresql_where=text("parent_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mm_categories.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    tx_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    icon: Mapped[str] = mapped_column(
        String(40), nullable=False, default="tag", server_default="tag"
    )
    color: Mapped[str] = mapped_column(
        String(16), nullable=False, default="#16805F", server_default="#16805F"
    )
    is_essential: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_custom: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default="100"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MoneyTransaction(Base):
    """Single source-of-truth Money Manager transaction (manual or synced)."""

    __tablename__ = "mm_transactions"
    __table_args__ = (
        CheckConstraint(
            "tx_type IN ('expense','income','savings','transfer','commitment')",
            name="ck_mm_transactions_tx_type",
        ),
        CheckConstraint("amount > 0", name="ck_mm_transactions_amount_positive"),
        CheckConstraint(
            "payment_method IN ('cash','upi','credit_card','debit_card','bank_transfer','other')",
            name="ck_mm_transactions_payment_method",
        ),
        CheckConstraint(
            "income_status IS NULL OR income_status IN ('received','expected')",
            name="ck_mm_transactions_income_status",
        ),
        CheckConstraint(
            "savings_kind IS NULL OR savings_kind IN "
            "('sip','direct_investment','fd','rd','emergency_fund','general','other')",
            name="ck_mm_transactions_savings_kind",
        ),
        CheckConstraint(
            "commitment_kind IS NULL OR commitment_kind IN "
            "('none','insurance','loan_emi','card_bill_payment','tax','other')",
            name="ck_mm_transactions_commitment_kind",
        ),
        CheckConstraint(
            "principal_component IS NULL OR principal_component >= 0",
            name="ck_mm_transactions_principal_non_negative",
        ),
        CheckConstraint(
            "interest_component IS NULL OR interest_component >= 0",
            name="ck_mm_transactions_interest_non_negative",
        ),
        CheckConstraint(
            "recurring_frequency IS NULL OR recurring_frequency IN ('weekly','monthly','quarterly','yearly')",
            name="ck_mm_transactions_recurring_frequency",
        ),
        CheckConstraint(
            "sync_status IS NULL OR sync_status IN ('confirmed','scheduled')",
            name="ck_mm_transactions_sync_status",
        ),
        Index(
            "uq_mm_transactions_source_occurrence",
            "user_id",
            "source_module",
            "source_record_id",
            "tx_date",
            unique=True,
            postgresql_where=text(
                "source_module IS NOT NULL AND source_record_id IS NOT NULL"
            ),
        ),
        Index("ix_mm_transactions_user_date", "user_id", "tx_date"),
        Index("ix_mm_transactions_user_type_date", "user_id", "tx_type", "tx_date"),
        Index("ix_mm_transactions_user_category", "user_id", "category_id"),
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
    tx_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mm_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    subcategory_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mm_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    tx_date: Mapped[date] = mapped_column(Date, nullable=False)
    merchant: Mapped[str | None] = mapped_column(String(140), nullable=True)
    payment_method: Mapped[str] = mapped_column(
        String(24), nullable=False, default="upi", server_default="upi"
    )
    account_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    card_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bank_cards.id", ondelete="SET NULL"),
        nullable=True,
    )
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    receipt_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    receipt_stored_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    receipt_content_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_recurring: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    recurring_frequency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    income_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    savings_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    commitment_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    principal_component: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2), nullable=True
    )
    interest_component: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2), nullable=True
    )
    is_synced: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_excluded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    source_module: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    sync_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MoneyBudget(Base):
    """Per-period monthly overall or category budget (never carries forward)."""

    __tablename__ = "mm_budgets"
    __table_args__ = (
        CheckConstraint("limit_amount > 0", name="ck_mm_budgets_limit_positive"),
        Index(
            "uq_mm_budgets_overall_period",
            "user_id",
            "period_key",
            unique=True,
            postgresql_where=text("category_id IS NULL"),
        ),
        Index(
            "uq_mm_budgets_category_period",
            "user_id",
            "period_key",
            "category_id",
            unique=True,
            postgresql_where=text("category_id IS NOT NULL"),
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
    period_key: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mm_categories.id", ondelete="CASCADE"),
        nullable=True,
    )
    limit_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    warn_50: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    warn_80: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    warn_100: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MoneyAllocationPlan(Base):
    """Saved salary allocation plan & explicit per-period opening balance overrides."""

    __tablename__ = "mm_allocation_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    monthly_income: Mapped[Decimal] = mapped_column(
        Numeric(16, 2),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    items_json: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    # Explicit user-entered opening balance keyed by period_key ("YYYY-MM").
    # Absent keys ALWAYS default to 0.00 (no automatic carry-forward).
    opening_balance_overrides_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MoneyPreference(Base):
    """Per-user financial cycle settings and anime companion progression."""

    __tablename__ = "mm_preferences"
    __table_args__ = (
        CheckConstraint(
            "cycle_mode IN ('calendar','salary')",
            name="ck_mm_preferences_cycle_mode",
        ),
        CheckConstraint(
            "salary_day BETWEEN 1 AND 31",
            name="ck_mm_preferences_salary_day",
        ),
        CheckConstraint(
            "cycle_start_day BETWEEN 1 AND 28",
            name="ck_mm_preferences_cycle_start_day",
        ),
        CheckConstraint(
            "emergency_target_months BETWEEN 1 AND 36",
            name="ck_mm_preferences_emergency_months",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    cycle_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="calendar", server_default="calendar"
    )
    salary_day: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    cycle_start_day: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    emergency_target_months: Mapped[int] = mapped_column(
        Integer, nullable=False, default=6, server_default="6"
    )
    emergency_manual_target: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2), nullable=True
    )
    companion_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    companion_muted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    companion_xp: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    companion_level: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    companion_streak_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    companion_last_active_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )
    companion_accessory: Mapped[str] = mapped_column(
        String(40), nullable=False, default="none", server_default="none"
    )
    companion_dismissed_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MoneyAchievement(Base):
    """Unlocked financial habit achievement for the companion."""

    __tablename__ = "mm_achievements"
    __table_args__ = (
        UniqueConstraint("user_id", "code", name="uq_mm_achievements_user_code"),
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
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    xp_reward: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default="50"
    )
    accessory_unlock: Mapped[str | None] = mapped_column(String(40), nullable=True)
    unlocked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MoneyCompanionLog(Base):
    """History and cooldown tracking for contextual companion messages."""

    __tablename__ = "mm_companion_logs"
    __table_args__ = (
        CheckConstraint(
            "mood IN ('happy','encouraging','worried','sad','celebrating','thinking','sleeping')",
            name="ck_mm_companion_logs_mood",
        ),
        Index("ix_mm_companion_logs_user_created", "user_id", "created_at"),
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
    mood: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str] = mapped_column(String(320), nullable=False)
    trigger_key: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
