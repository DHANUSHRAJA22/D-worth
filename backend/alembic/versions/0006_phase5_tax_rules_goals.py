"""Phase 5: versioned India FY tax rules and financial goals.

Adds the ``tax_rule_versions`` table (versioned tax rules keyed by financial
year and asset class) and the ``financial_goals`` / ``goal_contributions``
tables (per-user goal tracking). Seeds indicative India capital-gains rules
for FY 2025-26 and FY 2026-27.

All seeded rates are indicative planning figures, not professional tax advice.
They must be confirmed against the applicable Finance Act before use in any
real filing.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from uuid import NAMESPACE_URL, uuid5

revision: str = "0006_phase5_tax_rules_goals"
down_revision: Union[str, None] = "0005_phase4_portfolio_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tax_rule_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("financial_year", sa.String(length=9), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("asset_class", sa.String(length=32), nullable=False),
        sa.Column("rule_type", sa.String(length=32), nullable=False),
        sa.Column(
            "rule_value",
            sa.Numeric(precision=20, scale=6, asdecimal=True),
            nullable=False,
        ),
        sa.Column("rule_type_enum", sa.String(length=16), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "financial_year ~ '^[0-9]{4}-[0-9]{2}$'",
            name="ck_tax_rule_versions_fy_format",
        ),
        sa.CheckConstraint(
            "rule_value >= 0", name="ck_tax_rule_versions_value_non_negative"
        ),
        sa.CheckConstraint(
            "rule_type IN ('stcg_ltcg_threshold','stcg_rate','ltcg_rate','ltcg_exemption','dividend_tax_rate','surcharge_rate','cess_rate')",
            name="ck_tax_rule_versions_rule_type",
        ),
        sa.CheckConstraint(
            "rule_type_enum IN ('threshold','rate','exemption_amount')",
            name="ck_tax_rule_versions_rule_type_enum",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tax_rule_versions_fy_asset_class",
        "tax_rule_versions",
        ["financial_year", "asset_class"],
    )
    op.create_index(
        "ix_tax_rule_versions_active",
        "tax_rule_versions",
        ["is_active"],
    )

    op.create_table(
        "financial_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "target_amount",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=False,
        ),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column(
            "current_amount",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=False,
            server_default="0",
        ),
        sa.Column("goal_type", sa.String(length=32), nullable=False),
        sa.Column(
            "monthly_contribution",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="active",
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_financial_goals_user_id",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "target_amount > 0", name="ck_financial_goals_target_positive"
        ),
        sa.CheckConstraint(
            "current_amount >= 0",
            name="ck_financial_goals_current_non_negative",
        ),
        sa.CheckConstraint(
            "goal_type IN ('retirement','house','education','emergency','other')",
            name="ck_financial_goals_goal_type",
        ),
        sa.CheckConstraint(
            "status IN ('active','achieved','paused','abandoned')",
            name="ck_financial_goals_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_financial_goals_user_status",
        "financial_goals",
        ["user_id", "status"],
    )
    op.create_index(
        "ix_financial_goals_user_created",
        "financial_goals",
        ["user_id", "created_at"],
    )

    op.create_table(
        "goal_contributions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column(
            "amount",
            sa.Numeric(precision=20, scale=4, asdecimal=True),
            nullable=False,
        ),
        sa.Column("contribution_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["goal_id"],
            ["financial_goals.id"],
            name="fk_goal_contributions_goal_id",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("amount > 0", name="ck_goal_contributions_amount_positive"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_goal_contributions_goal_date",
        "goal_contributions",
        ["goal_id", "contribution_date"],
    )

    _seed_tax_rules()


def _seed_tax_rules() -> None:
    """Seed indicative versioned India capital-gains tax rules.

    Rules are keyed by financial year so historical gains are never taxed
    under current rules. asset_class ``all`` denotes cross-asset rules (cess,
    dividend tax, surcharge) that apply to every asset class.

    All seeded rates are indicative planning figures, not professional tax
    advice. They must be confirmed against the applicable Finance Act before
    use in any real filing.
    """
    spec = [
        # FY 2025-26 (1 April 2025 - 31 March 2026) Ã¢â‚¬â€ indicative post-Budget 2024
        # equity-oriented rates. STCG 20%, LTCG 12.5% above Ã¢â€šÂ¹1,25,000 exemption.
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_equity",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_equity",
            "stcg_rate",
            "0.20",
            "rate",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_equity",
            "ltcg_rate",
            "0.125",
            "rate",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_equity",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "etf",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        ("2025-26", "2025-04-01", "2026-03-31", "etf", "stcg_rate", "0.20", "rate"),
        ("2025-26", "2025-04-01", "2026-03-31", "etf", "ltcg_rate", "0.125", "rate"),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "etf",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "gold_etf",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "gold_etf",
            "stcg_rate",
            "0.20",
            "rate",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "gold_etf",
            "ltcg_rate",
            "0.125",
            "rate",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "gold_etf",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_mutual_fund",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_mutual_fund",
            "stcg_rate",
            "0.20",
            "rate",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_mutual_fund",
            "ltcg_rate",
            "0.125",
            "rate",
        ),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "indian_mutual_fund",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        # Cross-asset rules (asset_class = "all")
        ("2025-26", "2025-04-01", "2026-03-31", "all", "cess_rate", "0.04", "rate"),
        (
            "2025-26",
            "2025-04-01",
            "2026-03-31",
            "all",
            "dividend_tax_rate",
            "0",
            "rate",
        ),
        ("2025-26", "2025-04-01", "2026-03-31", "all", "surcharge_rate", "0", "rate"),
        # FY 2026-27
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_equity",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_equity",
            "stcg_rate",
            "0.20",
            "rate",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_equity",
            "ltcg_rate",
            "0.125",
            "rate",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_equity",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "etf",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        ("2026-27", "2026-04-01", "2027-03-31", "etf", "stcg_rate", "0.20", "rate"),
        ("2026-27", "2026-04-01", "2027-03-31", "etf", "ltcg_rate", "0.125", "rate"),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "etf",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "gold_etf",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "gold_etf",
            "stcg_rate",
            "0.20",
            "rate",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "gold_etf",
            "ltcg_rate",
            "0.125",
            "rate",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "gold_etf",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_mutual_fund",
            "stcg_ltcg_threshold",
            "365",
            "threshold",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_mutual_fund",
            "stcg_rate",
            "0.20",
            "rate",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_mutual_fund",
            "ltcg_rate",
            "0.125",
            "rate",
        ),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "indian_mutual_fund",
            "ltcg_exemption",
            "125000",
            "exemption_amount",
        ),
        # Cross-asset rules for FY 2026-27
        ("2026-27", "2026-04-01", "2027-03-31", "all", "cess_rate", "0.04", "rate"),
        (
            "2026-27",
            "2026-04-01",
            "2027-03-31",
            "all",
            "dividend_tax_rate",
            "0",
            "rate",
        ),
        ("2026-27", "2026-04-01", "2027-03-31", "all", "surcharge_rate", "0", "rate"),
    ]

    values = []
    for fy, ef, et, ac, rt, rv, rte in spec:
        rid = str(
            uuid5(NAMESPACE_URL, f"dworth:tax_rule_versions:{fy}|{ef}|{et}|{ac}|{rt}")
        )
        values.append(
            "('{id}','{fy}','{ef}','{et}','{ac}','{rt}',{rv},'{rte}',true)".format(
                id=str(rid), fy=fy, ef=ef, et=et, ac=ac, rt=rt, rv=rv, rte=rte
            )
        )


def downgrade() -> None:
    op.drop_table("goal_contributions")
    op.drop_table("financial_goals")
    op.drop_table("tax_rule_versions")
