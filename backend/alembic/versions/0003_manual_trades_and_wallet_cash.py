"""Allow wallet/hard cash accounts and seed free official data providers.

Revision ID: 0003_manual_trades_and_wallet_cash
Revises: 0002_d020_backup_restore_roles
Create Date: 2026-12-29
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0003_trades_and_wallet_cash"
down_revision: Union[str, None] = "0002_d020_backup_restore_roles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_accounts_account_type", "accounts", type_="check")
    op.drop_constraint(
        "ck_accounts_manual_only_for_manual_asset_types", "accounts", type_="check"
    )
    op.create_check_constraint(
        "ck_accounts_account_type",
        "accounts",
        "account_type IN ('indian_broker','us_broker','mutual_fund_folio','gold_physical','cash','cash_wallet','fixed_deposit','other')",
    )
    op.create_check_constraint(
        "ck_accounts_manual_only_for_manual_asset_types",
        "accounts",
        "entry_mode = 'automatic' OR account_type IN ('gold_physical','cash','cash_wallet','fixed_deposit','other')",
    )

    op.execute(
        """
        INSERT INTO data_providers (code, name, kind, status) VALUES
            ('amfi', 'AMFI India Daily Mutual Fund NAV', 'nav', 'available'),
            ('frankfurter_ecb', 'Frankfurter / ECB Daily FX Reference Rates', 'fx', 'available'),
            ('finnhub', 'Finnhub US Stock & ETF Quotes (free API key)', 'market_data', 'available'),
            ('twelvedata', 'Twelve Data EOD/Delayed Quotes (free API key)', 'market_data', 'available')
        ON CONFLICT (code) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM data_providers
        WHERE code IN ('amfi', 'frankfurter_ecb', 'finnhub', 'twelvedata')
        """
    )
    op.drop_constraint("ck_accounts_account_type", "accounts", type_="check")
    op.drop_constraint(
        "ck_accounts_manual_only_for_manual_asset_types", "accounts", type_="check"
    )
    op.create_check_constraint(
        "ck_accounts_account_type",
        "accounts",
        "account_type IN ('indian_broker','us_broker','mutual_fund_folio','gold_physical','cash','fixed_deposit','other')",
    )
    op.create_check_constraint(
        "ck_accounts_manual_only_for_manual_asset_types",
        "accounts",
        "entry_mode = 'automatic' OR account_type IN ('gold_physical','cash','fixed_deposit','other')",
    )
