"""Pydantic schemas for Personal Money Manager."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TxType = Literal["expense", "income", "savings", "transfer", "commitment"]
PaymentMethod = Literal[
    "cash", "upi", "credit_card", "debit_card", "bank_transfer", "other"
]
IncomeStatus = Literal["received", "expected"]
SavingsKind = Literal[
    "sip",
    "direct_investment",
    "fd",
    "rd",
    "emergency_fund",
    "general",
    "other",
]
CommitmentKind = Literal[
    "none", "insurance", "loan_emi", "card_bill_payment", "tax", "other"
]
RecurringFreq = Literal["weekly", "monthly", "quarterly", "yearly"]
CycleMode = Literal["calendar", "salary"]
CompanionMood = Literal[
    "happy",
    "encouraging",
    "worried",
    "sad",
    "celebrating",
    "thinking",
    "sleeping",
]
AccessoryId = Literal["none", "glasses", "scarf", "crown", "headset", "badge"]


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


class CategoryCreate(BaseModel):
    tx_type: TxType
    name: str = Field(min_length=1, max_length=80)
    parent_id: uuid.UUID | None = None
    icon: str = Field(default="tag", max_length=40)
    color: str = Field(default="#16805F", max_length=16)
    is_essential: bool = False


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parent_id: uuid.UUID | None
    tx_type: str
    name: str
    slug: str
    icon: str
    color: str
    is_essential: bool
    is_custom: bool
    sort_order: int


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


class TransactionCreate(BaseModel):
    tx_type: TxType
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    tx_date: date
    merchant: str | None = Field(default=None, max_length=140)
    payment_method: PaymentMethod = "upi"
    account_label: str | None = Field(default=None, max_length=120)
    card_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)
    is_recurring: bool = False
    recurring_frequency: RecurringFreq | None = None
    income_status: IncomeStatus | None = None
    savings_kind: SavingsKind | None = None
    commitment_kind: CommitmentKind | None = None
    principal_component: Decimal | None = Field(default=None, ge=0)
    interest_component: Decimal | None = Field(default=None, ge=0)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()


class TransactionUpdate(BaseModel):
    tx_type: TxType | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=16, decimal_places=2)
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    tx_date: date | None = None
    merchant: str | None = Field(default=None, max_length=140)
    payment_method: PaymentMethod | None = None
    account_label: str | None = Field(default=None, max_length=120)
    card_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)
    is_recurring: bool | None = None
    recurring_frequency: RecurringFreq | None = None
    income_status: IncomeStatus | None = None
    savings_kind: SavingsKind | None = None
    commitment_kind: CommitmentKind | None = None
    principal_component: Decimal | None = Field(default=None, ge=0)
    interest_component: Decimal | None = Field(default=None, ge=0)
    is_excluded: bool | None = None


class TransactionOut(BaseModel):
    id: uuid.UUID
    tx_type: str
    amount: str
    currency: str
    category_id: uuid.UUID | None
    category_name: str | None
    category_icon: str | None
    category_color: str | None
    is_essential: bool
    subcategory_id: uuid.UUID | None
    subcategory_name: str | None
    tx_date: date
    merchant: str | None
    payment_method: str
    account_label: str | None
    card_id: uuid.UUID | None
    card_label: str | None
    description: str | None
    notes: str | None
    has_receipt: bool
    receipt_filename: str | None
    is_recurring: bool
    recurring_frequency: str | None
    income_status: str | None
    savings_kind: str | None
    commitment_kind: str | None
    principal_component: str | None
    interest_component: str | None
    is_synced: bool
    is_excluded: bool
    source_module: str | None
    source_record_id: uuid.UUID | None
    sync_status: str | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Period & Overview
# ---------------------------------------------------------------------------


class PeriodInfo(BaseModel):
    period_key: str
    previous_period_key: str
    label: str
    cycle_mode: str
    start_date: date
    end_date: date
    cycle_start_day: int
    salary_day: int


class MetricDelta(BaseModel):
    current: str
    previous: str
    delta: str
    delta_pct: str | None
    pct_of_income: str | None


class AllocationSlice(BaseModel):
    key: str
    label: str
    bucket: str
    planned_amount: str
    planned_pct: str
    actual_amount: str
    actual_pct: str
    difference: str
    color: str
    rationale: str | None = None


class BudgetAlertOut(BaseModel):
    budget_id: uuid.UUID
    category_id: uuid.UUID | None
    label: str
    limit_amount: str
    spent_amount: str
    remaining_amount: str
    utilization_pct: str
    level: Literal["ok", "warn_50", "warn_80", "exceeded"]
    color: str


class CompanionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mood: str
    message: str
    trigger_key: str
    created_at: datetime


class AchievementOut(BaseModel):
    code: str
    title: str
    description: str
    xp_reward: int
    accessory_unlock: str | None
    unlocked: bool
    unlocked_at: datetime | None


class CompanionStateOut(BaseModel):
    enabled: bool
    muted: bool
    dismissed: bool
    mood: CompanionMood
    message: str
    trigger_key: str
    xp: int
    level: int
    xp_for_next_level: int
    xp_progress_pct: str
    streak_days: int
    active_accessory: str
    unlocked_accessories: list[str]
    achievements: list[AchievementOut]
    recent_logs: list[CompanionLogOut]


class OverviewOut(BaseModel):
    period: PeriodInfo
    explicit_opening_balance: str
    total_income: MetricDelta
    expected_income: str
    total_expenses: MetricDelta
    essential_expenses: str
    lifestyle_expenses: str
    total_savings: MetricDelta
    financial_commitments: MetricDelta
    insurance_commitments: str
    loan_emi_commitments: str
    loan_principal_total: str
    loan_interest_total: str
    tax_commitments: str
    card_bill_payments: str
    internal_transfers: str
    total_cash_outflow: str
    remaining_available_balance: MetricDelta
    savings_rate_pct: MetricDelta
    overall_budget_limit: str | None
    monthly_budget_remaining: str | None
    allocation: list[AllocationSlice]
    budget_alerts: list[BudgetAlertOut]
    savings_breakdown: list[dict]
    monthly_trend: list[dict]
    goals_preview: list[dict]
    recent_transactions: list[TransactionOut]
    companion: CompanionStateOut
    synced_count: int
    transaction_count: int


# ---------------------------------------------------------------------------
# Expense Analytics
# ---------------------------------------------------------------------------


class CategoryExpenseOut(BaseModel):
    category_id: uuid.UUID | None
    category_name: str
    icon: str
    color: str
    is_essential: bool
    total_amount: str
    pct_of_expenses: str
    tx_count: int
    budget_limit: str | None
    budget_remaining: str | None
    budget_utilization_pct: str | None
    previous_amount: str
    mom_delta: str
    mom_delta_pct: str | None


class ExpenseAnalyticsOut(BaseModel):
    period: PeriodInfo
    total_expenses: str
    previous_total_expenses: str
    mom_delta: str
    mom_delta_pct: str | None
    daily_average: str
    tx_count: int
    categories: list[CategoryExpenseOut]
    daily_trend: list[dict]
    weekly_trend: list[dict]
    monthly_trend: list[dict]
    merchant_breakdown: list[dict]
    payment_method_breakdown: list[dict]
    highest_transactions: list[TransactionOut]
    frequent_expenses: list[dict]
    budget_vs_actual: list[BudgetAlertOut]
    insights: list[str]


# ---------------------------------------------------------------------------
# Budgets & Allocation Plan
# ---------------------------------------------------------------------------


class BudgetUpsert(BaseModel):
    period_key: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    category_id: uuid.UUID | None = None
    limit_amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    warn_50: bool = True
    warn_80: bool = True
    warn_100: bool = True


class BudgetListOut(BaseModel):
    period: PeriodInfo
    overall: BudgetAlertOut | None
    categories: list[BudgetAlertOut]


class AllocationItemIn(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=80)
    bucket: Literal[
        "essential",
        "lifestyle",
        "savings",
        "emergency",
        "fd_rd",
        "insurance",
        "loan",
        "goals",
        "custom",
    ] = "custom"
    planned_pct: Decimal = Field(ge=0, le=100)
    planned_amount: Decimal = Field(ge=0)
    is_custom: bool = False
    rationale: str | None = Field(default=None, max_length=300)


class AllocationPlanSave(BaseModel):
    monthly_income: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    items: list[AllocationItemIn] = Field(min_length=1, max_length=25)

    @model_validator(mode="after")
    def validate_pct_cap(self) -> "AllocationPlanSave":
        total_pct = sum((i.planned_pct for i in self.items), Decimal("0"))
        if total_pct > Decimal("100.01"):
            raise ValueError(
                f"Total allocation percentage ({total_pct:.2f}%) cannot exceed 100%"
            )
        return self


class AllocationPlanOut(BaseModel):
    period: PeriodInfo
    monthly_income: str
    is_saved: bool
    total_allocated_pct: str
    total_allocated_amount: str
    unallocated_pct: str
    unallocated_amount: str
    items: list[AllocationSlice]
    recommended_items: list[AllocationItemIn]
    recommendation_notes: list[str]
    explicit_opening_balance: str


class OpeningBalanceSet(BaseModel):
    period_key: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)


# ---------------------------------------------------------------------------
# Preferences & Reports & Goals
# ---------------------------------------------------------------------------


class PreferenceUpdate(BaseModel):
    cycle_mode: CycleMode | None = None
    salary_day: int | None = Field(default=None, ge=1, le=31)
    cycle_start_day: int | None = Field(default=None, ge=1, le=28)
    emergency_target_months: int | None = Field(default=None, ge=1, le=36)
    emergency_manual_target: Decimal | None = Field(default=None, ge=0)
    companion_enabled: bool | None = None
    companion_muted: bool | None = None
    companion_accessory: AccessoryId | None = None
    dismiss_hours: int | None = Field(default=None, ge=0, le=168)


class PreferenceOut(BaseModel):
    cycle_mode: str
    salary_day: int
    cycle_start_day: int
    emergency_target_months: int
    emergency_manual_target: str | None
    companion_enabled: bool
    companion_muted: bool
    companion_accessory: str
    companion_dismissed_until: datetime | None


class SyncResultOut(BaseModel):
    period_key: str
    created: int
    updated: int
    skipped: int
    by_module: dict[str, int]


class EmergencyFundOut(BaseModel):
    target_months: int
    monthly_essential_baseline: str
    manual_target: str | None
    target_amount: str
    current_balance: str
    remaining_amount: str
    completion_pct: str
    months_covered: str | None


class GoalsOverviewOut(BaseModel):
    period: PeriodInfo
    emergency_fund: EmergencyFundOut
    savings_breakdown: list[dict]
    total_saved_this_period: str
    goals: list[dict]


class ReportOut(BaseModel):
    period: PeriodInfo
    available_periods: list[dict]
    summary_text: str
    explicit_opening_balance: str
    total_income: str
    expected_income: str
    total_expenses: str
    total_savings: str
    financial_commitments: str
    card_bill_payments: str
    internal_transfers: str
    remaining_available_balance: str
    savings_rate_pct: str
    highest_category: dict | None
    biggest_transaction: TransactionOut | None
    budget_adherence: list[BudgetAlertOut]
    previous_comparison: dict
    categories: list[CategoryExpenseOut]
    no_carry_forward_note: str
