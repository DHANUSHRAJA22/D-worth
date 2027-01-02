"""Add Personal Money Manager tables and least-privilege grants."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_money_manager"
down_revision = "0013_financial_calendar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mm_categories",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "parent_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("mm_categories.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("tx_type", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("icon", sa.String(length=40), nullable=False, server_default="tag"),
        sa.Column("color", sa.String(length=16), nullable=False, server_default="#16805F"),
        sa.Column("is_essential", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_custom", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "tx_type IN ('expense','income','savings','transfer','commitment')",
            name="ck_mm_categories_tx_type",
        ),
    )
    op.create_index("ix_mm_categories_user_id", "mm_categories", ["user_id"])
    op.create_index("ix_mm_categories_parent_id", "mm_categories", ["parent_id"])
    op.create_index("ix_mm_categories_tx_type", "mm_categories", ["tx_type"])
    op.create_index(
        "uq_mm_categories_system_slug",
        "mm_categories",
        ["tx_type", "slug"],
        unique=True,
        postgresql_where=sa.text("user_id IS NULL AND parent_id IS NULL"),
    )
    op.create_index(
        "uq_mm_categories_user_slug",
        "mm_categories",
        ["user_id", "tx_type", "slug"],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL AND parent_id IS NULL"),
    )
    op.create_index(
        "uq_mm_categories_user_parent_slug",
        "mm_categories",
        ["user_id", "parent_id", "slug"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )

    op.create_table(
        "mm_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tx_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(16, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column(
            "category_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("mm_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "subcategory_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("mm_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tx_date", sa.Date(), nullable=False),
        sa.Column("merchant", sa.String(length=140), nullable=True),
        sa.Column("payment_method", sa.String(length=24), nullable=False, server_default="upi"),
        sa.Column("account_label", sa.String(length=120), nullable=True),
        sa.Column(
            "card_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("bank_cards.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("receipt_filename", sa.String(length=255), nullable=True),
        sa.Column("receipt_stored_name", sa.String(length=160), nullable=True),
        sa.Column("receipt_content_type", sa.String(length=80), nullable=True),
        sa.Column("is_recurring", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("recurring_frequency", sa.String(length=20), nullable=True),
        sa.Column("income_status", sa.String(length=16), nullable=True),
        sa.Column("savings_kind", sa.String(length=32), nullable=True),
        sa.Column("commitment_kind", sa.String(length=32), nullable=True),
        sa.Column("principal_component", sa.Numeric(16, 2), nullable=True),
        sa.Column("interest_component", sa.Numeric(16, 2), nullable=True),
        sa.Column("is_synced", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_excluded", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("source_module", sa.String(length=40), nullable=True),
        sa.Column("source_record_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("sync_status", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "tx_type IN ('expense','income','savings','transfer','commitment')",
            name="ck_mm_transactions_tx_type",
        ),
        sa.CheckConstraint("amount > 0", name="ck_mm_transactions_amount_positive"),
        sa.CheckConstraint(
            "payment_method IN ('cash','upi','credit_card','debit_card','bank_transfer','other')",
            name="ck_mm_transactions_payment_method",
        ),
        sa.CheckConstraint(
            "income_status IS NULL OR income_status IN ('received','expected')",
            name="ck_mm_transactions_income_status",
        ),
        sa.CheckConstraint(
            "savings_kind IS NULL OR savings_kind IN "
            "('sip','direct_investment','fd','rd','emergency_fund','general','other')",
            name="ck_mm_transactions_savings_kind",
        ),
        sa.CheckConstraint(
            "commitment_kind IS NULL OR commitment_kind IN "
            "('none','insurance','loan_emi','card_bill_payment','tax','other')",
            name="ck_mm_transactions_commitment_kind",
        ),
        sa.CheckConstraint(
            "principal_component IS NULL OR principal_component >= 0",
            name="ck_mm_transactions_principal_non_negative",
        ),
        sa.CheckConstraint(
            "interest_component IS NULL OR interest_component >= 0",
            name="ck_mm_transactions_interest_non_negative",
        ),
        sa.CheckConstraint(
            "recurring_frequency IS NULL OR recurring_frequency IN ('weekly','monthly','quarterly','yearly')",
            name="ck_mm_transactions_recurring_frequency",
        ),
        sa.CheckConstraint(
            "sync_status IS NULL OR sync_status IN ('confirmed','scheduled')",
            name="ck_mm_transactions_sync_status",
        ),
    )
    op.create_index("ix_mm_transactions_user_id", "mm_transactions", ["user_id"])
    op.create_index(
        "ix_mm_transactions_source_record_id", "mm_transactions", ["source_record_id"]
    )
    op.create_index(
        "ix_mm_transactions_user_date", "mm_transactions", ["user_id", "tx_date"]
    )
    op.create_index(
        "ix_mm_transactions_user_type_date",
        "mm_transactions",
        ["user_id", "tx_type", "tx_date"],
    )
    op.create_index(
        "ix_mm_transactions_user_category", "mm_transactions", ["user_id", "category_id"]
    )
    op.create_index(
        "uq_mm_transactions_source_occurrence",
        "mm_transactions",
        ["user_id", "source_module", "source_record_id", "tx_date"],
        unique=True,
        postgresql_where=sa.text(
            "source_module IS NOT NULL AND source_record_id IS NOT NULL"
        ),
    )

    op.create_table(
        "mm_budgets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("period_key", sa.String(length=7), nullable=False),
        sa.Column(
            "category_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("mm_categories.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("limit_amount", sa.Numeric(16, 2), nullable=False),
        sa.Column("warn_50", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("warn_80", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("warn_100", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("limit_amount > 0", name="ck_mm_budgets_limit_positive"),
    )
    op.create_index("ix_mm_budgets_user_id", "mm_budgets", ["user_id"])
    op.create_index("ix_mm_budgets_period_key", "mm_budgets", ["period_key"])
    op.create_index(
        "uq_mm_budgets_overall_period",
        "mm_budgets",
        ["user_id", "period_key"],
        unique=True,
        postgresql_where=sa.text("category_id IS NULL"),
    )
    op.create_index(
        "uq_mm_budgets_category_period",
        "mm_budgets",
        ["user_id", "period_key", "category_id"],
        unique=True,
        postgresql_where=sa.text("category_id IS NOT NULL"),
    )

    op.create_table(
        "mm_allocation_plans",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "monthly_income",
            sa.Numeric(16, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("items_json", sa.JSON(), nullable=False),
        sa.Column("opening_balance_overrides_json", sa.JSON(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", name="uq_mm_allocation_plans_user_id"),
    )
    op.create_index(
        "ix_mm_allocation_plans_user_id", "mm_allocation_plans", ["user_id"]
    )

    op.create_table(
        "mm_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cycle_mode", sa.String(length=16), nullable=False, server_default="calendar"
        ),
        sa.Column("salary_day", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cycle_start_day", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "emergency_target_months", sa.Integer(), nullable=False, server_default="6"
        ),
        sa.Column("emergency_manual_target", sa.Numeric(16, 2), nullable=True),
        sa.Column(
            "companion_enabled", sa.Boolean(), nullable=False, server_default="true"
        ),
        sa.Column(
            "companion_muted", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("companion_xp", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("companion_level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "companion_streak_days", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("companion_last_active_date", sa.Date(), nullable=True),
        sa.Column(
            "companion_accessory",
            sa.String(length=40),
            nullable=False,
            server_default="none",
        ),
        sa.Column(
            "companion_dismissed_until", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", name="uq_mm_preferences_user_id"),
        sa.CheckConstraint(
            "cycle_mode IN ('calendar','salary')",
            name="ck_mm_preferences_cycle_mode",
        ),
        sa.CheckConstraint(
            "salary_day BETWEEN 1 AND 31",
            name="ck_mm_preferences_salary_day",
        ),
        sa.CheckConstraint(
            "cycle_start_day BETWEEN 1 AND 28",
            name="ck_mm_preferences_cycle_start_day",
        ),
        sa.CheckConstraint(
            "emergency_target_months BETWEEN 1 AND 36",
            name="ck_mm_preferences_emergency_months",
        ),
    )
    op.create_index("ix_mm_preferences_user_id", "mm_preferences", ["user_id"])

    op.create_table(
        "mm_achievements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=240), nullable=False),
        sa.Column("xp_reward", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("accessory_unlock", sa.String(length=40), nullable=True),
        sa.Column(
            "unlocked_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "code", name="uq_mm_achievements_user_code"),
    )
    op.create_index("ix_mm_achievements_user_id", "mm_achievements", ["user_id"])

    op.create_table(
        "mm_companion_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mood", sa.String(length=20), nullable=False),
        sa.Column("message", sa.String(length=320), nullable=False),
        sa.Column("trigger_key", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "mood IN ('happy','encouraging','worried','sad','celebrating','thinking','sleeping')",
            name="ck_mm_companion_logs_mood",
        ),
    )
    op.create_index("ix_mm_companion_logs_user_id", "mm_companion_logs", ["user_id"])
    op.create_index(
        "ix_mm_companion_logs_user_created",
        "mm_companion_logs",
        ["user_id", "created_at"],
    )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        "mm_categories, mm_transactions, mm_budgets, mm_allocation_plans, "
        "mm_preferences, mm_achievements, mm_companion_logs TO dworth_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE ALL ON TABLE "
        "mm_categories, mm_transactions, mm_budgets, mm_allocation_plans, "
        "mm_preferences, mm_achievements, mm_companion_logs FROM dworth_app"
    )
    op.drop_table("mm_companion_logs")
    op.drop_table("mm_achievements")
    op.drop_table("mm_preferences")
    op.drop_table("mm_allocation_plans")
    op.drop_table("mm_budgets")
    op.drop_table("mm_transactions")
    op.drop_table("mm_categories")
