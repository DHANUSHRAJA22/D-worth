"""Add Financial Command Calendar tables and credit card billing cycle fields."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_financial_calendar"
down_revision = "0012_card_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("bank_cards", sa.Column("statement_day", sa.Integer(), nullable=True))
    op.add_column("bank_cards", sa.Column("due_day", sa.Integer(), nullable=True))
    op.add_column(
        "bank_cards",
        sa.Column("outstanding_amount", sa.Numeric(14, 2), nullable=True),
    )
    op.add_column(
        "bank_cards",
        sa.Column("minimum_due_amount", sa.Numeric(14, 2), nullable=True),
    )
    op.create_check_constraint(
        "ck_bank_cards_statement_day_range",
        "bank_cards",
        "statement_day IS NULL OR statement_day BETWEEN 1 AND 31",
    )
    op.create_check_constraint(
        "ck_bank_cards_due_day_range",
        "bank_cards",
        "due_day IS NULL OR due_day BETWEEN 1 AND 31",
    )
    op.create_check_constraint(
        "ck_bank_cards_outstanding_non_negative",
        "bank_cards",
        "outstanding_amount IS NULL OR outstanding_amount >= 0",
    )
    op.create_check_constraint(
        "ck_bank_cards_min_due_non_negative",
        "bank_cards",
        "minimum_due_amount IS NULL OR minimum_due_amount >= 0",
    )

    op.create_table(
        "financial_calendar_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=40), nullable=True),
        sa.Column("source_record_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("institution", sa.String(length=140), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(16, 2), nullable=True),
        sa.Column(
            "currency", sa.String(length=3), nullable=False, server_default="INR"
        ),
        sa.Column(
            "is_income", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("frequency", sa.String(length=20), nullable=True),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="upcoming"
        ),
        sa.Column(
            "is_auto_generated",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column("reminder_days_before", sa.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            "event_type IN ('sip','emi','card_statement','card_due','fd_maturity',"
            "'rd_installment','salary_income','insurance','tax','custom')",
            name="ck_fin_cal_events_event_type",
        ),
        sa.CheckConstraint(
            "status IN ('upcoming','due_today','due_soon','overdue','paid','skipped','cancelled')",
            name="ck_fin_cal_events_status",
        ),
        sa.CheckConstraint(
            "amount IS NULL OR amount >= 0",
            name="ck_fin_cal_events_amount_non_negative",
        ),
        sa.CheckConstraint(
            "frequency IS NULL OR frequency IN ('once','weekly','monthly','quarterly','yearly')",
            name="ck_fin_cal_events_frequency",
        ),
        sa.UniqueConstraint(
            "user_id",
            "source_type",
            "source_record_id",
            "event_date",
            name="uq_fin_cal_events_source_occurrence",
        ),
    )
    op.create_index(
        "ix_financial_calendar_events_user_id",
        "financial_calendar_events",
        ["user_id"],
    )
    op.create_index(
        "ix_financial_calendar_events_event_type",
        "financial_calendar_events",
        ["event_type"],
    )
    op.create_index(
        "ix_financial_calendar_events_event_date",
        "financial_calendar_events",
        ["event_date"],
    )
    op.create_index(
        "ix_financial_calendar_events_source_record_id",
        "financial_calendar_events",
        ["source_record_id"],
    )

    op.create_table(
        "bank_holidays",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "state", sa.String(length=64), nullable=False, server_default="ALL"
        ),
        sa.Column(
            "holiday_type",
            sa.String(length=24),
            nullable=False,
            server_default="bank_holiday",
        ),
        sa.Column("source_url", sa.String(length=400), nullable=True),
        sa.Column(
            "last_verified_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "holiday_type IN ('bank_holiday','public_holiday','trading_holiday')",
            name="ck_bank_holidays_holiday_type",
        ),
        sa.UniqueConstraint(
            "holiday_date", "state", "name", name="uq_bank_holidays_date_state_name"
        ),
    )
    op.create_index("ix_bank_holidays_holiday_date", "bank_holidays", ["holiday_date"])
    op.create_index("ix_bank_holidays_state", "bank_holidays", ["state"])

    op.create_table(
        "calendar_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "banking_state",
            sa.String(length=64),
            nullable=False,
            server_default="Tamil Nadu",
        ),
        sa.Column("reminder_defaults", sa.JSON(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", name="uq_calendar_preferences_user_id"),
    )
    op.create_index(
        "ix_calendar_preferences_user_id", "calendar_preferences", ["user_id"]
    )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        "financial_calendar_events, bank_holidays, calendar_preferences TO dworth_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE ALL ON TABLE "
        "financial_calendar_events, bank_holidays, calendar_preferences FROM dworth_app"
    )
    op.drop_table("calendar_preferences")
    op.drop_table("bank_holidays")
    op.drop_table("financial_calendar_events")
    op.drop_constraint(
        "ck_bank_cards_min_due_non_negative", "bank_cards", type_="check"
    )
    op.drop_constraint(
        "ck_bank_cards_outstanding_non_negative", "bank_cards", type_="check"
    )
    op.drop_constraint("ck_bank_cards_due_day_range", "bank_cards", type_="check")
    op.drop_constraint(
        "ck_bank_cards_statement_day_range", "bank_cards", type_="check"
    )
    op.drop_column("bank_cards", "minimum_due_amount")
    op.drop_column("bank_cards", "outstanding_amount")
    op.drop_column("bank_cards", "due_day")
    op.drop_column("bank_cards", "statement_day")
