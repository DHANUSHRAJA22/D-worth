"""Comprehensive verification tests for Personal Money Manager invariants.

Runs inside isolated rolled-back transactions against PostgreSQL so dev/test
data is never left mutated. Covers all 20 required accounting, cycle,
no-carry-forward, budget warning, sync idempotency, companion, and isolation
scenarios.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.cards import BankCard
from app.models.goals import FinancialGoal, GoalContribution
from app.models.identity import User
from app.models.liabilities import Liability
from app.models.money_manager import MoneyTransaction
from app.models.recurring import RecurringRule
from app.schemas.money_manager import (
    AllocationItemIn,
    AllocationPlanSave,
    BudgetUpsert,
    PreferenceUpdate,
    TransactionCreate,
    TransactionUpdate,
)
from app.services import money_manager as mm


@pytest.fixture()
def isolated_db():
    """Provide an isolated SQLAlchemy session rolled back after each test."""
    settings = get_settings()
    engine = create_engine(settings.database_url.get_secret_value(), future=True)
    conn = engine.connect()
    trans = conn.begin()
    db = Session(bind=conn, future=True, autoflush=False, expire_on_commit=False)
    try:
        # Intercept commit() so service calls flush inside the outer transaction
        # and roll back completely at teardown.
        db.commit = db.flush  # type: ignore[method-assign]
        yield db
    finally:
        db.close()
        trans.rollback()
        conn.close()
        engine.dispose()


def _make_user(db: Session, suffix: str | None = None) -> User:
    tag = suffix or uuid.uuid4().hex[:8]
    u = User(
        email=f"mm-test-{tag}@example.com",
        password_hash="not-a-real-hash",
        base_currency="INR",
        timezone="Asia/Kolkata",
        is_active=True,
    )
    db.add(u)
    db.flush()
    return u


def _cat_id(db: Session, user_id: uuid.UUID, tx_type: str, slug: str) -> uuid.UUID:
    cats = mm.list_categories(db, user_id, tx_type=tx_type)
    for c in cats:
        if c.slug == slug:
            return c.id
    raise AssertionError(f"Missing category {tx_type}/{slug}")


def test_01_expense_updates_both_dashboards(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    food = _cat_id(db, user.id, "expense", "food-dining")
    mm.create_transaction(
        db,
        user.id,
        TransactionCreate(
            tx_type="expense",
            amount=Decimal("1250.00"),
            category_id=food,
            tx_date=date(2027, 1, 10),
            merchant="Swiggy",
            payment_method="upi",
        ),
    )
    ov = mm.get_overview(db, user.id, "2027-01")
    an = mm.get_expense_analytics(db, user.id, "2027-01")
    assert ov.total_expenses.current == "1250.00"
    assert an.total_expenses == "1250.00"
    assert an.categories[0].category_name == "Food & Dining"


def test_02_income_received_vs_expected(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    sal = _cat_id(db, user.id, "income", "salary")
    mm.create_transaction(
        db,
        user.id,
        TransactionCreate(
            tx_type="income",
            amount=Decimal("90000.00"),
            category_id=sal,
            tx_date=date(2027, 1, 1),
            income_status="received",
        ),
    )
    mm.create_transaction(
        db,
        user.id,
        TransactionCreate(
            tx_type="income",
            amount=Decimal("15000.00"),
            category_id=sal,
            tx_date=date(2027, 1, 20),
            income_status="expected",
        ),
    )
    ov = mm.get_overview(db, user.id, "2027-01")
    assert ov.total_income.current == "90000.00"
    assert ov.expected_income == "15000.00"
    assert ov.remaining_available_balance.current == "90000.00"


def test_03_to_06_savings_and_commitments_never_count_as_expense(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    sal = _cat_id(db, user.id, "income", "salary")
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="income", amount=Decimal("100000"), category_id=sal, tx_date=date(2027, 1, 1), income_status="received"),
    )
    # SIP, FD, RD, Emergency Fund -> all savings, NOT expenses
    for kind, amt in [("sip", "10000"), ("fd", "5000"), ("rd", "3000"), ("emergency_fund", "7000")]:
        mm.create_transaction(
            db, user.id,
            TransactionCreate(tx_type="savings", amount=Decimal(amt), tx_date=date(2027, 1, 5), savings_kind=kind),  # type: ignore[arg-type]
        )
    # Insurance -> financial commitment, NOT expense
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="commitment", amount=Decimal("4000"), tx_date=date(2027, 1, 6), commitment_kind="insurance"),
    )
    ov = mm.get_overview(db, user.id, "2027-01")
    assert ov.total_expenses.current == "0.00"
    assert ov.total_savings.current == "25000.00"
    assert ov.insurance_commitments == "4000.00"
    assert ov.financial_commitments.current == "4000.00"
    assert ov.remaining_available_balance.current == "71000.00"
    assert ov.savings_rate_pct.current == "25.00"


def test_07_to_09_emi_card_bill_and_transfers_no_double_count(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    sal = _cat_id(db, user.id, "income", "salary")
    shop = _cat_id(db, user.id, "expense", "shopping")
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="income", amount=Decimal("80000"), category_id=sal, tx_date=date(2027, 1, 1), income_status="received"),
    )
    # Loan EMI with principal + interest split
    mm.create_transaction(
        db, user.id,
        TransactionCreate(
            tx_type="commitment",
            amount=Decimal("15000"),
            tx_date=date(2027, 1, 5),
            commitment_kind="loan_emi",
            principal_component=Decimal("9000"),
            interest_component=Decimal("6000"),
        ),
    )
    # Credit card purchase -> counts as expense once
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="expense", amount=Decimal("5000"), category_id=shop, tx_date=date(2027, 1, 7), payment_method="credit_card"),
    )
    # Credit card bill payment -> NEVER double-counts as expense
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="transfer", amount=Decimal("5000"), tx_date=date(2027, 1, 25), commitment_kind="card_bill_payment"),
    )
    # Internal transfer -> neither income nor expense
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="transfer", amount=Decimal("20000"), tx_date=date(2027, 1, 12)),
    )
    ov = mm.get_overview(db, user.id, "2027-01")
    assert ov.total_income.current == "80000.00"
    assert ov.total_expenses.current == "5000.00"
    assert ov.loan_emi_commitments == "15000.00"
    assert ov.loan_principal_total == "9000.00"
    assert ov.loan_interest_total == "6000.00"
    assert ov.card_bill_payments == "5000.00"
    assert ov.internal_transfers == "20000.00"
    assert ov.remaining_available_balance.current == "60000.00"


def test_10_edit_and_delete_update_calculations(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    tx = mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="expense", amount=Decimal("1000"), tx_date=date(2027, 1, 5)),
    )
    assert mm.get_overview(db, user.id, "2027-01").total_expenses.current == "1000.00"
    mm.update_transaction(db, user.id, tx.id, TransactionUpdate(amount=Decimal("2500")))
    assert mm.get_overview(db, user.id, "2027-01").total_expenses.current == "2500.00"
    mm.delete_transaction(db, user.id, tx.id)
    assert mm.get_overview(db, user.id, "2027-01").total_expenses.current == "0.00"


def test_11_to_14_no_carry_forward_and_salary_cycle_and_reports(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="income", amount=Decimal("90000"), tx_date=date(2027, 1, 2), income_status="received"),
    )
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="expense", amount=Decimal("70000"), tx_date=date(2027, 1, 10)),
    )
    jan = mm.get_overview(db, user.id, "2027-01")
    feb = mm.get_overview(db, user.id, "2027-02")
    assert jan.remaining_available_balance.current == "20000.00"
    # STRICT NO CARRY-FORWARD: Feb must start at 0.00, NOT 20,000.00!
    assert feb.explicit_opening_balance == "0.00"
    assert feb.total_income.current == "0.00"
    assert feb.remaining_available_balance.current == "0.00"

    # Explicit opening balance applies ONLY to the chosen period
    mm.set_opening_balance(db, user.id, "2027-02", Decimal("5000"))
    feb2 = mm.get_overview(db, user.id, "2027-02")
    assert feb2.remaining_available_balance.current == "5000.00"
    assert mm.get_overview(db, user.id, "2027-03").remaining_available_balance.current == "0.00"

    # Historical report remains immutable
    rep_jan = mm.get_report(db, user.id, "2027-01")
    assert rep_jan.remaining_available_balance == "20000.00"

    # Salary cycle starting on 25th moves Jan 26 into 2027-01 cycle
    mm.update_preferences(db, user.id, PreferenceUpdate(cycle_mode="salary", cycle_start_day=25))
    mm.create_transaction(
        db, user.id,
        TransactionCreate(tx_type="expense", amount=Decimal("3333"), tx_date=date(2027, 2, 10)),
    )
    sal_jan = mm.get_overview(db, user.id, "2027-01")
    assert sal_jan.period.start_date == date(2027, 1, 25)
    assert sal_jan.period.end_date == date(2027, 2, 24)
    assert sal_jan.total_expenses.current == "3333.00"


def test_15_to_17_budget_warnings_and_companion_mood_and_progression(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    food = _cat_id(db, user.id, "expense", "food-dining")
    mm.upsert_budget(db, user.id, BudgetUpsert(period_key="2027-01", category_id=food, limit_amount=Decimal("1000")))

    # 55% -> warn_50
    mm.create_transaction(db, user.id, TransactionCreate(tx_type="expense", amount=Decimal("550"), category_id=food, tx_date=date(2027, 1, 5)))
    b1 = mm.get_budgets(db, user.id, "2027-01")
    assert b1.categories[0].level == "warn_50"

    # 85% -> warn_80 & companion worried
    mm.create_transaction(db, user.id, TransactionCreate(tx_type="expense", amount=Decimal("300"), category_id=food, tx_date=date(2027, 1, 6)))
    ov85 = mm.get_overview(db, user.id, "2027-01")
    assert ov85.budget_alerts[0].level == "warn_80"
    assert ov85.companion.mood == "worried"

    # 110% -> exceeded & companion sad
    mm.create_transaction(db, user.id, TransactionCreate(tx_type="expense", amount=Decimal("250"), category_id=food, tx_date=date(2027, 1, 7)))
    ov110 = mm.get_overview(db, user.id, "2027-01")
    assert ov110.budget_alerts[0].level == "exceeded"
    assert ov110.companion.mood == "sad"
    # First expense achievement unlocked real XP
    codes = {a.code for a in ov110.companion.achievements if a.unlocked}
    assert "first_expense" in codes
    assert ov110.companion.xp >= 40


def test_18_idempotent_sync_and_exclusion_and_emergency_no_double_count(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    now = datetime.now(timezone.utc)
    rule = RecurringRule(
        user_id=user.id,
        kind="sip",
        frequency="monthly",
        amount=Decimal("5000.00"),
        currency="INR",
        start_date=date(2027, 1, 1),
        day_of_month=5,
        next_run_date=date(2027, 1, 5),
        status="active",
        label="Nifty 50 SIP",
    )
    loan = Liability(
        user_id=user.id,
        liability_type="home_loan",
        label="HDFC Home Loan",
        principal_outstanding=Decimal("2000000.00"),
        interest_rate_annual=Decimal("8.50"),
        emi_amount=Decimal("20000.00"),
        emi_day_of_month=10,
        currency="INR",
        status="active",
        created_at=now,
    )
    card = BankCard(
        user_id=user.id,
        bank_name="ICICI Bank",
        card_name="Coral",
        card_type="credit",
        card_network="visa",
        owner_name="Me",
        ownership_type="mine",
        due_day=15,
        outstanding_amount=Decimal("8000.00"),
        created_at=now,
    )
    ef_goal = FinancialGoal(
        user_id=user.id,
        name="Emergency Cushion",
        target_amount=Decimal("100000.00"),
        current_amount=Decimal("25000.00"),
        target_date=date(2028, 1, 1),
        goal_type="emergency",
        status="active",
    )
    db.add_all([rule, loan, card, ef_goal])
    db.flush()
    db.add(GoalContribution(goal_id=ef_goal.id, amount=Decimal("25000.00"), contribution_date=date(2027, 1, 3)))
    db.flush()

    r1 = mm.sync_from_dworth(db, user.id, "2027-01")
    r2 = mm.sync_from_dworth(db, user.id, "2027-01")
    assert r1.created >= 3
    assert r2.created == 0  # Strictly idempotent

    # Emergency fund must NOT double-count GoalContribution + FinancialGoal.current_amount
    goals_ov = mm.get_goals_overview(db, user.id, "2027-01")
    assert goals_ov.emergency_fund.current_balance == "25000.00"

    # Excluding a synced transaction removes it from calculations without deleting it
    synced_sip = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.user_id == user.id,
            MoneyTransaction.source_module == "recurring_rule",
        )
    ).scalar_one()
    mm.update_transaction(db, user.id, synced_sip.id, TransactionUpdate(is_excluded=True))
    ov = mm.get_overview(db, user.id, "2027-01")
    assert ov.total_savings.current == "25000.00"  # 5k SIP excluded, 25k goal remains


def test_19_cross_user_isolation(isolated_db: Session):
    db = isolated_db
    u1 = _make_user(db, "a")
    u2 = _make_user(db, "b")
    tx = mm.create_transaction(
        db, u1.id, TransactionCreate(tx_type="expense", amount=Decimal("999"), tx_date=date(2027, 1, 5))
    )
    assert mm.get_overview(db, u2.id, "2027-01").total_expenses.current == "0.00"
    with pytest.raises(Exception):
        mm.delete_transaction(db, u2.id, tx.id)


def test_20_allocation_plan_cap_and_empty_state(isolated_db: Session):
    db = isolated_db
    user = _make_user(db)
    ov = mm.get_overview(db, user.id, "2027-01")
    assert ov.transaction_count == 0
    assert ov.companion.mood == "thinking"

    with pytest.raises(ValueError):
        AllocationPlanSave(
            monthly_income=Decimal("50000"),
            items=[
                AllocationItemIn(key="a", label="A", bucket="essential", planned_pct=Decimal("60"), planned_amount=Decimal("30000")),
                AllocationItemIn(key="b", label="B", bucket="savings", planned_pct=Decimal("50"), planned_amount=Decimal("25000")),
            ],
        )
