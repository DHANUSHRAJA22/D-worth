"""Free market-data stack: instrument catalog, unit-price provenance, TejHQ seed.

Adds the ``market_instruments`` provider catalog table, the
``transactions.unit_price_source`` / ``transactions.unit_price_as_of``
provenance columns (with CHECK constraints and a conservative guarded
backfill), and seeds the free TejHQ Indian EOD market-data provider used by
the D-023 free market-data stack.

Provenance backfill policy: only manually recorded prices on rows without an
importing provider are backfilled (``unit_price_source = 'user'``).
Provider-synced rows keep NULL provenance: unknown provenance is a visible
state and is never fabricated, and a provider code is not a valid provenance
source (D-007/D-008, DATABASE_DESIGN §1.3).

Downgrade note: dropping the provenance columns is lossy for any provenance
written after this upgrade; that data exists only in these columns. The
downgrade is otherwise the exact inverse (catalog table, constraints and the
TejHQ seed row are removed).

Revision ID: 0004_free_market_data_stack
Revises: 0003_trades_and_wallet_cash
Create Date: 2026-12-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_free_market_data_stack"
down_revision: Union[str, None] = "0003_trades_and_wallet_cash"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- 1. Provider instrument catalog (free market-data stack) ------------
    op.create_table(
        "market_instruments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_code", sa.String(length=64), nullable=False),
        sa.Column("market", sa.String(length=8), nullable=False),
        sa.Column("exchange", sa.String(length=32), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("isin", sa.String(length=12), nullable=True),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("series", sa.String(length=16), nullable=True),
        sa.Column("asset_class", sa.String(length=32), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("last_close", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("prev_close", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "market IN ('IN','US','MF')", name="ck_market_instruments_market"
        ),
        sa.CheckConstraint(
            "asset_class IN ('indian_equity','indian_mutual_fund','us_equity','etf','gold_etf','sgb','physical_gold','cash','fixed_deposit','other')",
            name="ck_market_instruments_asset_class",
        ),
        sa.ForeignKeyConstraint(
            ["provider_code"], ["data_providers.code"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_code",
            "exchange",
            "symbol",
            name="uq_market_instruments_identity",
        ),
    )
    op.create_index(
        "ix_market_instruments_provider_code",
        "market_instruments",
        ["provider_code"],
    )
    op.create_index(
        "ix_market_instruments_market_exchange",
        "market_instruments",
        ["market", "exchange"],
    )
    op.create_index("ix_market_instruments_name", "market_instruments", ["name"])
    op.create_index("ix_market_instruments_isin", "market_instruments", ["isin"])

    # --- 2. Transaction unit-price provenance columns -----------------------
    # Nullable additive change: historical transactions are never rewritten.
    op.add_column(
        "transactions",
        sa.Column("unit_price_source", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "transactions", sa.Column("unit_price_as_of", sa.Date(), nullable=True)
    )
    op.create_check_constraint(
        "ck_transactions_unit_price_source_allowed",
        "transactions",
        "unit_price_source IS NULL OR unit_price_source IN ('user','provider_eod','provider_quote')",
    )
    op.create_check_constraint(
        "ck_transactions_unit_price_provenance_semantics",
        "transactions",
        "unit_price_source IS NULL "
        "OR (unit_price_source = 'user' AND unit_price_as_of IS NULL) "
        "OR (unit_price_source IN ('provider_eod','provider_quote') AND unit_price_as_of IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_transactions_unit_price_as_of_requires_source",
        "transactions",
        "unit_price_as_of IS NULL OR unit_price_source IS NOT NULL",
    )

    # --- 3. Conservative, guarded backfill ----------------------------------
    # Fills provenance only for manually recorded prices with no importing
    # provider: those are user-entered facts by definition. Provider-synced
    # rows keep NULL provenance rather than a fabricated source, and provider
    # codes are never copied into unit_price_source (not an allowed value).
    # Idempotent via the NULL guards.
    op.execute(
        """
        UPDATE transactions
           SET unit_price_source = 'user'
         WHERE provider_code IS NULL
           AND unit_price IS NOT NULL
           AND unit_price_source IS NULL
        """
    )

    # --- 4. Seed the free TejHQ provider (D-023 free stack) ------------------
    # Official NSE/BSE bhavcopy-derived EOD data, keyless free tier plus a
    # free-key tier; ISIN-keyed series. Idempotent like the 0003 seeds.
    op.execute(
        """
        INSERT INTO data_providers (code, name, kind, status) VALUES
            ('tejhq', 'TejHQ Indian EOD Equity Prices (NSE/BSE, free tier)', 'market_data', 'available')
        ON CONFLICT (code) DO NOTHING
        """
    )


def downgrade() -> None:
    # Provenance columns (and any provenance written since the upgrade) are
    # removed with the columns; see the module docstring. DROP COLUMN
    # deterministically cascades every CHECK constraint defined on those
    # columns, so this inverse works regardless of which constraint names an
    # unreleased earlier draft of this revision may have created.
    op.drop_column("transactions", "unit_price_as_of")
    op.drop_column("transactions", "unit_price_source")

    # Catalog table; DROP TABLE cascades its indexes, unique constraint and
    # the FK to data_providers, so the seed delete below cannot hit RESTRICT
    # from catalog rows.
    op.drop_table("market_instruments")

    # Seed row; still fails closed (RESTRICT) if transactions reference the
    # provider — a used provider seed is never force-deleted.
    op.execute("DELETE FROM data_providers WHERE code = 'tejhq'")
