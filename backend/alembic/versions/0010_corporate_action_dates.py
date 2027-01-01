"""Preserve the effective date of corporate-action transaction replacements."""

import sqlalchemy as sa
from alembic import op

revision = "0010_corporate_action_dates"
down_revision = "0009_phase6_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("corporate_action_type", sa.String(32)))
    op.add_column("transactions", sa.Column("corporate_action_ex_date", sa.Date()))
    # Old audit entries identify adjusted rows but never recorded their ex-date.
    # Leave the date unknown rather than backdating an action to its trade.
    op.execute("""
        UPDATE transactions AS t
        SET corporate_action_type = replace(split_part(a.action, '.', 2), '_applied', '')
        FROM audit_log AS a
        WHERE a.entity_type = 'transaction' AND a.entity_id = t.id
          AND a.user_id = t.user_id AND t.supersedes_transaction_id IS NOT NULL
          AND a.action IN ('corporate_action.split_applied',
                           'corporate_action.reverse_split_applied',
                           'corporate_action.bonus_applied',
                           'corporate_action.merger_applied')
    """)


def downgrade() -> None:
    op.drop_column("transactions", "corporate_action_ex_date")
    op.drop_column("transactions", "corporate_action_type")
