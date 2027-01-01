"""Allow 'cryptocurrency' in instruments.asset_class check constraint.

Revision ID: 0007_crypto_asset_class
Revises: 0006_phase5_tax_rules_goals
Create Date: 2026-12-30
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0007_crypto_asset_class"
down_revision: Union[str, None] = "0006_phase5_tax_rules_goals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_instruments_asset_class", "instruments", type_="check")
    op.create_check_constraint(
        "ck_instruments_asset_class",
        "instruments",
        "asset_class IN ('indian_equity','indian_mutual_fund','us_equity','etf','gold_etf','sgb','physical_gold','cash','fixed_deposit','cryptocurrency','other')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_instruments_asset_class", "instruments", type_="check")
    op.create_check_constraint(
        "ck_instruments_asset_class",
        "instruments",
        "asset_class IN ('indian_equity','indian_mutual_fund','us_equity','etf','gold_etf','sgb','physical_gold','cash','fixed_deposit','other')",
    )
