"""Phase 6 integrity constraints for ESOP, liabilities and recurring tables.

Revision ID: 0009_phase6_integrity
Revises: 0008_recurring_esop_liabilities
Create Date: 2027-01-01

Adds database-level check constraints and missing foreign keys introduced with
the Phase 6 tables in 0008. ``liabilities.original_principal`` is added as a
nullable column; existing rows are not rewritten. All statement-level CHECK
constraints are validated against existing rows when added, so pre-existing
invalid data will fail the upgrade rather than being silently modified.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# alembic_version.version_num is VARCHAR(32); keep the revision id <= 32 chars.
revision: str = "0009_phase6_integrity"
down_revision: Union[str, None] = "0008_recurring_esop_liabilities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ESOP_CHECKS: tuple[tuple[str, str], ...] = (
    ("ck_esop_grants_grant_type", "grant_type IN ('rsu','option')"),
    ("ck_esop_grants_total_shares_positive", "total_shares > 0"),
    ("ck_esop_grants_vested_shares_non_negative", "vested_shares >= 0"),
    ("ck_esop_grants_vested_shares_le_total", "vested_shares <= total_shares"),
    (
        "ck_esop_grants_exercise_price_non_negative",
        "exercise_price_usd IS NULL OR exercise_price_usd >= 0",
    ),
    (
        "ck_esop_grants_option_exercise_price_required",
        "(grant_type = 'option' AND exercise_price_usd IS NOT NULL) "
        "OR grant_type = 'rsu'",
    ),
)

LIABILITY_CHECKS: tuple[tuple[str, str], ...] = (
    (
        "ck_liabilities_liability_type",
        "liability_type IN ('home_loan','car_loan','personal_loan',"
        "'education_loan','credit_card','other')",
    ),
    ("ck_liabilities_status", "status IN ('active','closed')"),
    (
        "ck_liabilities_principal_outstanding_positive",
        "principal_outstanding > 0",
    ),
    (
        "ck_liabilities_interest_rate_non_negative",
        "interest_rate_annual >= 0",
    ),
    ("ck_liabilities_emi_amount_non_negative", "emi_amount >= 0"),
    (
        "ck_liabilities_emi_day_of_month_range",
        "emi_day_of_month IS NULL OR emi_day_of_month BETWEEN 1 AND 31",
    ),
    (
        "ck_liabilities_remaining_months_positive",
        "remaining_months IS NULL OR remaining_months > 0",
    ),
    ("ck_liabilities_currency_format", "currency ~ '^[A-Z]{3}$'"),
    (
        "ck_liabilities_original_principal_valid",
        "original_principal IS NULL OR "
        "(original_principal > 0 AND original_principal >= principal_outstanding)",
    ),
)

RECURRING_RULE_CHECKS: tuple[tuple[str, str], ...] = (
    (
        "ck_recurring_rules_kind",
        "kind IN ('sip','recurring_deposit','subscription','daily_investment')",
    ),
    (
        "ck_recurring_rules_frequency",
        "frequency IN ('daily','weekly','monthly','quarterly','yearly')",
    ),
    ("ck_recurring_rules_amount_positive", "amount > 0"),
    (
        "ck_recurring_rules_status",
        "status IN ('active','paused','completed')",
    ),
    ("ck_recurring_rules_currency_format", "currency ~ '^[A-Z]{3}$'"),
    (
        "ck_recurring_rules_day_of_month_range",
        "day_of_month IS NULL OR day_of_month BETWEEN 1 AND 31",
    ),
    (
        "ck_recurring_rules_end_date_after_start",
        "end_date IS NULL OR end_date >= start_date",
    ),
    (
        "ck_recurring_rules_next_run_date_after_start",
        "next_run_date >= start_date",
    ),
)

RECURRING_EXECUTION_CHECKS: tuple[tuple[str, str], ...] = (
    ("ck_recurring_executions_amount_positive", "amount > 0"),
    (
        "ck_recurring_executions_currency_format",
        "currency ~ '^[A-Z]{3}$'",
    ),
    (
        "ck_recurring_executions_status",
        "status IN ('executed','tracked','skipped','failed')",
    ),
)


def upgrade() -> None:
    # --- esop_grants ---------------------------------------------------------
    for name, condition in ESOP_CHECKS:
        op.create_check_constraint(name, "esop_grants", condition)

    # --- liabilities ---------------------------------------------------------
    op.add_column(
        "liabilities",
        sa.Column(
            "original_principal",
            sa.Numeric(precision=20, scale=4),
            nullable=True,
        ),
    )
    for name, condition in LIABILITY_CHECKS:
        op.create_check_constraint(name, "liabilities", condition)

    # --- recurring_rules -----------------------------------------------------
    op.create_foreign_key(
        "fk_recurring_rules_account_id_accounts",
        "recurring_rules",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="SET NULL",
    )
    for name, condition in RECURRING_RULE_CHECKS:
        op.create_check_constraint(name, "recurring_rules", condition)

    # --- recurring_executions ------------------------------------------------
    op.create_foreign_key(
        "fk_recurring_executions_manual_valuation_id_manual_valuations",
        "recurring_executions",
        "manual_valuations",
        ["manual_valuation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    for name, condition in RECURRING_EXECUTION_CHECKS:
        op.create_check_constraint(name, "recurring_executions", condition)


def downgrade() -> None:
    # --- recurring_executions ------------------------------------------------
    for name, _condition in reversed(RECURRING_EXECUTION_CHECKS):
        op.drop_constraint(name, "recurring_executions", type_="check")
    op.drop_constraint(
        "fk_recurring_executions_manual_valuation_id_manual_valuations",
        "recurring_executions",
        type_="foreignkey",
    )

    # --- recurring_rules -----------------------------------------------------
    for name, _condition in reversed(RECURRING_RULE_CHECKS):
        op.drop_constraint(name, "recurring_rules", type_="check")
    op.drop_constraint(
        "fk_recurring_rules_account_id_accounts",
        "recurring_rules",
        type_="foreignkey",
    )

    # --- liabilities ---------------------------------------------------------
    for name, _condition in reversed(LIABILITY_CHECKS):
        op.drop_constraint(name, "liabilities", type_="check")
    op.drop_column("liabilities", "original_principal")

    # --- esop_grants ---------------------------------------------------------
    for name, _condition in reversed(ESOP_CHECKS):
        op.drop_constraint(name, "esop_grants", type_="check")
