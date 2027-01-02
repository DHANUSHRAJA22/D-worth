"""Add Card Catcher tables: bank_cards, card_offers, card_offer_links."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011_card_catcher"
down_revision = "0010_corporate_action_dates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bank_cards",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("bank_name", sa.String(length=120), nullable=False),
        sa.Column("card_name", sa.String(length=160), nullable=False),
        sa.Column("card_type", sa.String(length=16), nullable=False),
        sa.Column("card_network", sa.String(length=24), nullable=False),
        sa.Column("card_image_path", sa.String(length=255), nullable=True),
        sa.Column("last_four", sa.String(length=4), nullable=True),
        sa.Column("color_theme", sa.String(length=32), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="active",
        ),
        sa.Column("owner_name", sa.String(length=120), nullable=False),
        sa.Column(
            "ownership_type",
            sa.String(length=16),
            nullable=False,
            server_default="mine",
        ),
        sa.Column("joining_fee", sa.Numeric(14, 2), nullable=True),
        sa.Column("annual_fee", sa.Numeric(14, 2), nullable=True),
        sa.Column("renewal_fee", sa.Numeric(14, 2), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
            "card_type IN ('credit','debit')", name="ck_bank_cards_card_type"
        ),
        sa.CheckConstraint(
            "card_network IN ('visa','mastercard','rupay','amex','other')",
            name="ck_bank_cards_card_network",
        ),
        sa.CheckConstraint(
            "status IN ('active','inactive')", name="ck_bank_cards_status"
        ),
        sa.CheckConstraint(
            "ownership_type IN ('mine','friend')",
            name="ck_bank_cards_ownership_type",
        ),
        sa.CheckConstraint(
            "joining_fee IS NULL OR joining_fee >= 0",
            name="ck_bank_cards_joining_fee_non_negative",
        ),
        sa.CheckConstraint(
            "annual_fee IS NULL OR annual_fee >= 0",
            name="ck_bank_cards_annual_fee_non_negative",
        ),
        sa.CheckConstraint(
            "renewal_fee IS NULL OR renewal_fee >= 0",
            name="ck_bank_cards_renewal_fee_non_negative",
        ),
    )
    op.create_index("ix_bank_cards_user_id", "bank_cards", ["user_id"])
    op.create_index("ix_bank_cards_bank_name", "bank_cards", ["bank_name"])
    op.create_index("ix_bank_cards_owner_name", "bank_cards", ["owner_name"])

    op.create_table(
        "card_offers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("discount_percent", sa.Numeric(6, 2), nullable=True),
        sa.Column("flat_discount_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("cashback_percent", sa.Numeric(6, 2), nullable=True),
        sa.Column("max_benefit_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("min_transaction_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("usage_cap", sa.String(length=120), nullable=True),
        sa.Column("eligible_platforms", sa.Text(), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("terms", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="active",
        ),
        sa.Column("notes", sa.Text(), nullable=True),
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
            "status IN ('active','expired')", name="ck_card_offers_status"
        ),
        sa.CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="ck_card_offers_discount_percent_range",
        ),
        sa.CheckConstraint(
            "cashback_percent IS NULL OR (cashback_percent >= 0 AND cashback_percent <= 100)",
            name="ck_card_offers_cashback_percent_range",
        ),
        sa.CheckConstraint(
            "flat_discount_amount IS NULL OR flat_discount_amount >= 0",
            name="ck_card_offers_flat_discount_non_negative",
        ),
        sa.CheckConstraint(
            "max_benefit_amount IS NULL OR max_benefit_amount >= 0",
            name="ck_card_offers_max_benefit_non_negative",
        ),
        sa.CheckConstraint(
            "min_transaction_amount IS NULL OR min_transaction_amount >= 0",
            name="ck_card_offers_min_tx_non_negative",
        ),
    )
    op.create_index("ix_card_offers_user_id", "card_offers", ["user_id"])
    op.create_index("ix_card_offers_category", "card_offers", ["category"])

    op.create_table(
        "card_offer_links",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "card_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("bank_cards.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "offer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("card_offers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "card_id", "offer_id", name="uq_card_offer_links_card_offer"
        ),
    )
    op.create_index("ix_card_offer_links_card_id", "card_offer_links", ["card_id"])
    op.create_index("ix_card_offer_links_offer_id", "card_offer_links", ["offer_id"])

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        "bank_cards, card_offers, card_offer_links TO dworth_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE ALL ON TABLE "
        "bank_cards, card_offers, card_offer_links FROM dworth_app"
    )
    op.drop_table("card_offer_links")
    op.drop_table("card_offers")
    op.drop_table("bank_cards")
