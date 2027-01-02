"""Card Catcher models: personal and friends' bank cards and associated offers.

All monetary values use exact ``Numeric(14, 2)`` / ``Decimal`` arithmetic.
Cards never store full card numbers, CVVs, PINs, or expiry secrets; only an
optional 4-digit suffix is permitted for identification.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    Boolean,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class BankCard(Base):
    """A debit or credit card owned by the user or a friend in their circle."""

    __tablename__ = "bank_cards"
    __table_args__ = (
        CheckConstraint(
            "card_type IN ('credit','debit')",
            name="ck_bank_cards_card_type",
        ),
        CheckConstraint(
            "card_network IN ('visa','mastercard','rupay','amex','other')",
            name="ck_bank_cards_card_network",
        ),
        CheckConstraint(
            "status IN ('active','inactive')",
            name="ck_bank_cards_status",
        ),
        CheckConstraint(
            "ownership_type IN ('mine','friend')",
            name="ck_bank_cards_ownership_type",
        ),
        CheckConstraint(
            "joining_fee IS NULL OR joining_fee >= 0",
            name="ck_bank_cards_joining_fee_non_negative",
        ),
        CheckConstraint(
            "annual_fee IS NULL OR annual_fee >= 0",
            name="ck_bank_cards_annual_fee_non_negative",
        ),
        CheckConstraint(
            "renewal_fee IS NULL OR renewal_fee >= 0",
            name="ck_bank_cards_renewal_fee_non_negative",
        ),
        CheckConstraint(
            "statement_day IS NULL OR statement_day BETWEEN 1 AND 31",
            name="ck_bank_cards_statement_day_range",
        ),
        CheckConstraint(
            "due_day IS NULL OR due_day BETWEEN 1 AND 31",
            name="ck_bank_cards_due_day_range",
        ),
        CheckConstraint(
            "outstanding_amount IS NULL OR outstanding_amount >= 0",
            name="ck_bank_cards_outstanding_non_negative",
        ),
        CheckConstraint(
            "minimum_due_amount IS NULL OR minimum_due_amount >= 0",
            name="ck_bank_cards_min_due_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    card_name: Mapped[str] = mapped_column(String(160), nullable=False)
    card_type: Mapped[str] = mapped_column(String(16), nullable=False)
    card_network: Mapped[str] = mapped_column(String(24), nullable=False)
    card_image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_four: Mapped[str | None] = mapped_column(String(4), nullable=True)
    color_theme: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    ownership_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="mine", server_default="mine"
    )
    joining_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    annual_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    renewal_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    statement_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    due_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outstanding_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    minimum_due_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    catalogue_card_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("card_catalogue.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    offer_links: Mapped[list["CardOfferLink"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )


class CardOffer(Base):
    """A manually maintained offer, cashback, discount, or lounge benefit."""

    __tablename__ = "card_offers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active','expired')",
            name="ck_card_offers_status",
        ),
        CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="ck_card_offers_discount_percent_range",
        ),
        CheckConstraint(
            "cashback_percent IS NULL OR (cashback_percent >= 0 AND cashback_percent <= 100)",
            name="ck_card_offers_cashback_percent_range",
        ),
        CheckConstraint(
            "flat_discount_amount IS NULL OR flat_discount_amount >= 0",
            name="ck_card_offers_flat_discount_non_negative",
        ),
        CheckConstraint(
            "max_benefit_amount IS NULL OR max_benefit_amount >= 0",
            name="ck_card_offers_max_benefit_non_negative",
        ),
        CheckConstraint(
            "min_transaction_amount IS NULL OR min_transaction_amount >= 0",
            name="ck_card_offers_min_tx_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    discount_percent: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    flat_discount_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    cashback_percent: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    max_benefit_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    min_transaction_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    usage_cap: Mapped[str | None] = mapped_column(String(120), nullable=True)
    eligible_platforms: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    card_links: Mapped[list["CardOfferLink"]] = relationship(
        back_populates="offer", cascade="all, delete-orphan"
    )


class CardOfferLink(Base):
    """Many-to-many association between bank cards and offers."""

    __tablename__ = "card_offer_links"
    __table_args__ = (
        UniqueConstraint(
            "card_id", "offer_id", name="uq_card_offer_links_card_offer"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    card_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bank_cards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    offer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("card_offers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    card: Mapped["BankCard"] = relationship(back_populates="offer_links")
    offer: Mapped["CardOffer"] = relationship(back_populates="card_links")


class CardCatalogue(Base):
    """Shared master catalogue of Indian credit/debit cards (CardAdvisor CC BY 4.0)."""

    __tablename__ = "card_catalogue"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    card_key: Mapped[str] = mapped_column(
        String(160), nullable=False, unique=True, index=True
    )
    issuer: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    card_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    card_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="credit", server_default="credit"
    )
    card_network: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    tier: Mapped[str | None] = mapped_column(String(32), nullable=True)
    availability: Mapped[str | None] = mapped_column(String(32), nullable=True)
    joining_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    annual_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    lifetime_free: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    fee_waiver_spend: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    forex_markup_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    reward_rate_min_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    reward_rate_max_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    min_salary_rs: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    min_age_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_age_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rewards_json: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    perks_json: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_provider: Mapped[str] = mapped_column(
        String(64), nullable=False, default="cardadvisor", server_default="cardadvisor"
    )
    source_license: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_verified: Mapped[date | None] = mapped_column(Date, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class CardSyncSource(Base):
    """Tracks external catalogue & offer data sources and sync health."""

    __tablename__ = "card_sync_sources"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provider_key: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    provider_name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(48), nullable=False)
    dataset_url: Mapped[str] = mapped_column(String(500), nullable=False)
    license_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    auth_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    last_success_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cards_imported: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    benefits_imported: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
