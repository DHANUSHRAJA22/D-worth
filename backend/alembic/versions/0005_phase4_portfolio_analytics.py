"""Phase 4: MF SIP analytics, stock P&L, dividends, corporate actions and watchlists/alerts.

Adds the ``corporate_actions``, ``alerts``, ``alert_notifications``, ``goals``
and ``tax_rules`` tables. All new tables are user-scoped (where applicable)
and carry the same least-privilege grants as the rest of the schema.

This revision chains after 0006_phase5_tax_rules_goals (Phase 5 scaffolding:
tax_rule_versions, financial_goals, goal_contributions) so the repository has a
single migration head. Phase 4 keeps its own simpler tax_rules/goals tables per
the Phase 4 scope; no Phase 5 table or column is altered.

Downgrade drops the Phase 4 tables in dependency order. No historical table or
column is altered, so the downgrade is not lossy for Phase 4 data.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_phase4_portfolio_analytics"
down_revision: Union[str, None] = "0004_free_market_data_stack"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACTION_TYPES = (
    "'split','reverse_split','bonus','dividend','merger','demerger','rights','other'"
)
ALERT_TYPES = (
    "'price_threshold','pct_change','drawdown','allocation_drift','maturity_reminder'"
)


def upgrade() -> None:
    # --- corporate_actions ---------------------------------------------------
    op.create_table(
        "corporate_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("instrument_id", sa.Uuid(), nullable=False),
        sa.Column("action_type", sa.String(length=32), nullable=False),
        sa.Column(
            "ratio", sa.Numeric(precision=24, scale=8, asdecimal=True), nullable=True
        ),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_applied", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"action_type IN ({ACTION_TYPES})", name="ck_corporate_actions_action_type"
        ),
        sa.CheckConstraint(
            "ratio IS NULL OR ratio > 0", name="ck_corporate_actions_ratio_positive"
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"], ["instruments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_corporate_actions_instrument_ex_date",
        "corporate_actions",
        ["instrument_id", "ex_date"],
    )
    op.create_index(
        "ix_corporate_actions_user_ex_date", "corporate_actions", ["user_id", "ex_date"]
    )

    # --- alerts --------------------------------------------------------------
    op.create_table(
        "alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("instrument_id", sa.Uuid(), nullable=True),
        sa.Column("alert_type", sa.String(length=32), nullable=False),
        sa.Column(
            "threshold_value",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=False,
        ),
        sa.Column(
            "current_value",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=True,
        ),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            f"alert_type IN ({ALERT_TYPES})", name="ck_alerts_alert_type"
        ),
        sa.CheckConstraint(
            "alert_type <> 'price_threshold' OR threshold_value > 0",
            name="ck_alerts_price_threshold_positive",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"], ["instruments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_alerts_user_active", "alerts", ["user_id", "is_active"])
    op.create_index("ix_alerts_instrument", "alerts", ["instrument_id"])

    # --- alert_notifications -------------------------------------------------
    op.create_table(
        "alert_notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column(
            "notification_type",
            sa.String(length=16),
            server_default=sa.text("'in_app'"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.CheckConstraint(
            "notification_type = 'in_app'", name="ck_alert_notifications_type_in_app"
        ),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_alert_notifications_alert_unread",
        "alert_notifications",
        ["alert_id", "is_read"],
    )

    # --- goals ---------------------------------------------------------------
    op.create_table(
        "goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "target_amount",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=False,
        ),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column(
            "current_value",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "currency",
            sa.String(length=3),
            server_default=sa.text("'INR'"),
            nullable=False,
        ),
        sa.Column(
            "assumed_return",
            sa.Numeric(precision=20, scale=6, asdecimal=True),
            nullable=True,
        ),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("target_amount > 0", name="ck_goals_target_amount_positive"),
        sa.CheckConstraint(
            "current_value >= 0", name="ck_goals_current_value_non_negative"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_goals_user_active", "goals", ["user_id", "is_active"])

    # --- tax_rules -----------------------------------------------------------
    op.create_table(
        "tax_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("asset_class", sa.String(length=32), nullable=True),
        sa.Column("long_term_minimum_days", sa.Integer(), nullable=False),
        sa.Column(
            "short_term_rate",
            sa.Numeric(precision=20, scale=6, asdecimal=True),
            nullable=False,
        ),
        sa.Column(
            "long_term_rate",
            sa.Numeric(precision=20, scale=6, asdecimal=True),
            nullable=False,
        ),
        sa.Column(
            "exemption_amount",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "long_term_minimum_days > 0", name="ck_tax_rules_min_days_positive"
        ),
        sa.CheckConstraint(
            "short_term_rate >= 0", name="ck_tax_rules_short_term_rate_non_negative"
        ),
        sa.CheckConstraint(
            "long_term_rate >= 0", name="ck_tax_rules_long_term_rate_non_negative"
        ),
        sa.CheckConstraint(
            "exemption_amount >= 0", name="ck_tax_rules_exemption_non_negative"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tax_rules_user_asset_class", "tax_rules", ["user_id", "asset_class"]
    )

    # --- least-privilege grants (explicit, in addition to default privileges) --
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        "corporate_actions, alerts, alert_notifications, goals, tax_rules TO dworth_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE ALL ON TABLE "
        "corporate_actions, alerts, alert_notifications, goals, tax_rules FROM dworth_app"
    )
    op.drop_index(
        "ix_alert_notifications_alert_unread", table_name="alert_notifications"
    )
    op.drop_table("alert_notifications")
    op.drop_index("ix_alerts_instrument", table_name="alerts")
    op.drop_index("ix_alerts_user_active", table_name="alerts")
    op.drop_table("alerts")
    op.drop_index("ix_corporate_actions_user_ex_date", table_name="corporate_actions")
    op.drop_index(
        "ix_corporate_actions_instrument_ex_date", table_name="corporate_actions"
    )
    op.drop_table("corporate_actions")
    op.drop_index("ix_goals_user_active", table_name="goals")
    op.drop_table("goals")
    op.drop_index("ix_tax_rules_user_asset_class", table_name="tax_rules")
    op.drop_table("tax_rules")
