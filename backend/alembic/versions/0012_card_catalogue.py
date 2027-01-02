"""Add Card Catcher 2.0 shared card catalogue and sync source tracking."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_card_catalogue"
down_revision = "0011_card_catcher"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "card_catalogue",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("card_key", sa.String(length=160), nullable=False),
        sa.Column("issuer", sa.String(length=64), nullable=False),
        sa.Column("bank_name", sa.String(length=120), nullable=False),
        sa.Column("card_name", sa.String(length=200), nullable=False),
        sa.Column(
            "card_type",
            sa.String(length=16),
            nullable=False,
            server_default="credit",
        ),
        sa.Column("card_network", sa.String(length=24), nullable=False),
        sa.Column("tier", sa.String(length=32), nullable=True),
        sa.Column("availability", sa.String(length=32), nullable=True),
        sa.Column("joining_fee", sa.Numeric(14, 2), nullable=True),
        sa.Column("annual_fee", sa.Numeric(14, 2), nullable=True),
        sa.Column(
            "lifetime_free",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column("fee_waiver_spend", sa.Numeric(14, 2), nullable=True),
        sa.Column("forex_markup_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("reward_rate_min_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("reward_rate_max_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("min_salary_rs", sa.Numeric(14, 2), nullable=True),
        sa.Column("min_age_years", sa.Integer(), nullable=True),
        sa.Column("max_age_years", sa.Integer(), nullable=True),
        sa.Column("rewards_json", sa.JSON(), nullable=False),
        sa.Column("perks_json", sa.JSON(), nullable=False),
        sa.Column("image_path", sa.String(length=255), nullable=True),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column(
            "source_provider",
            sa.String(length=64),
            nullable=False,
            server_default="cardadvisor",
        ),
        sa.Column("source_license", sa.String(length=64), nullable=True),
        sa.Column("last_verified", sa.Date(), nullable=True),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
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
        sa.UniqueConstraint("card_key", name="uq_card_catalogue_card_key"),
    )
    op.create_index("ix_card_catalogue_card_key", "card_catalogue", ["card_key"])
    op.create_index("ix_card_catalogue_issuer", "card_catalogue", ["issuer"])
    op.create_index("ix_card_catalogue_bank_name", "card_catalogue", ["bank_name"])
    op.create_index("ix_card_catalogue_card_name", "card_catalogue", ["card_name"])
    op.create_index(
        "ix_card_catalogue_card_network", "card_catalogue", ["card_network"]
    )

    op.create_table(
        "card_sync_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("provider_key", sa.String(length=64), nullable=False),
        sa.Column("provider_name", sa.String(length=120), nullable=False),
        sa.Column("provider_type", sa.String(length=48), nullable=False),
        sa.Column("dataset_url", sa.String(length=500), nullable=False),
        sa.Column("license_name", sa.String(length=64), nullable=True),
        sa.Column(
            "auth_required",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cards_imported",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "benefits_imported",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("snapshot_as_of", sa.Date(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("provider_key", name="uq_card_sync_sources_provider_key"),
    )
    op.create_index(
        "ix_card_sync_sources_provider_key", "card_sync_sources", ["provider_key"]
    )

    op.add_column(
        "bank_cards",
        sa.Column(
            "catalogue_card_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("card_catalogue.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_bank_cards_catalogue_card_id", "bank_cards", ["catalogue_card_id"]
    )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        "card_catalogue, card_sync_sources TO dworth_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE ALL ON TABLE card_catalogue, card_sync_sources FROM dworth_app"
    )
    op.drop_index("ix_bank_cards_catalogue_card_id", table_name="bank_cards")
    op.drop_column("bank_cards", "catalogue_card_id")
    op.drop_table("card_sync_sources")
    op.drop_table("card_catalogue")
