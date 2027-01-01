"""Recurring engine, ESOP grants and liabilities tables; add users.username.

Revision ID: 0008_recurring_esop_liabilities
Revises: 0007_crypto_asset_class
Create Date: 2026-12-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_recurring_esop_liabilities"
down_revision: Union[str, None] = "0007_crypto_asset_class"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- users.username (nullable, unique) ----------------------------------
    op.add_column(
        "users",
        sa.Column("username", sa.String(length=80), nullable=True),
    )
    op.create_unique_constraint("uq_users_username", "users", ["username"])

    # --- esop_grants ---------------------------------------------------------
    op.create_table(
        "esop_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("grant_type", sa.String(length=20), nullable=False),
        sa.Column("total_shares", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column(
            "vested_shares",
            sa.Numeric(precision=20, scale=4),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "exercise_price_usd", sa.Numeric(precision=20, scale=4), nullable=True
        ),
        sa.Column("grant_date", sa.Date(), nullable=False),
        sa.Column("vest_schedule_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_esop_grants_user_id"), "esop_grants", ["user_id"])
    op.create_index(op.f("ix_esop_grants_symbol"), "esop_grants", ["symbol"])

    # --- liabilities ---------------------------------------------------------
    op.create_table(
        "liabilities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("liability_type", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column(
            "principal_outstanding",
            sa.Numeric(precision=20, scale=4),
            nullable=False,
        ),
        sa.Column(
            "interest_rate_annual",
            sa.Numeric(precision=10, scale=4),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "emi_amount",
            sa.Numeric(precision=20, scale=4),
            nullable=False,
            server_default="0",
        ),
        sa.Column("emi_day_of_month", sa.Integer(), nullable=True),
        sa.Column("remaining_months", sa.Integer(), nullable=True),
        sa.Column(
            "currency", sa.String(length=3), nullable=False, server_default="INR"
        ),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="active"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_liabilities_user_id"), "liabilities", ["user_id"])

    # --- recurring_rules -----------------------------------------------------
    op.create_table(
        "recurring_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("frequency", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column(
            "currency", sa.String(length=3), nullable=False, server_default="INR"
        ),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("day_of_month", sa.Integer(), nullable=True),
        sa.Column("next_run_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="active",
        ),
        sa.Column(
            "instrument_id",
            sa.Uuid(),
            sa.ForeignKey("instruments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("symbol", sa.String(length=40), nullable=True),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_recurring_rules_user_id"), "recurring_rules", ["user_id"])

    # --- recurring_executions ------------------------------------------------
    op.create_table(
        "recurring_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "rule_id",
            sa.Uuid(),
            sa.ForeignKey("recurring_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column(
            "amount",
            sa.Numeric(precision=20, scale=4),
            nullable=False,
        ),
        sa.Column(
            "currency", sa.String(length=3), nullable=False, server_default="INR"
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="executed",
        ),
        sa.Column(
            "transaction_id",
            sa.Uuid(),
            sa.ForeignKey("transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("manual_valuation_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "rule_id", "due_date", name="uq_recurring_execution_rule_due_date"
        ),
    )
    op.create_index(
        op.f("ix_recurring_executions_rule_id"), "recurring_executions", ["rule_id"]
    )


def downgrade() -> None:
    op.drop_table("recurring_executions")
    op.drop_table("recurring_rules")
    op.drop_table("liabilities")
    op.drop_table("esop_grants")
    op.drop_constraint("uq_users_username", "users", type_="unique")
    op.drop_column("users", "username")
