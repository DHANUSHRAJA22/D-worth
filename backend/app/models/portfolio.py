from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

ACCOUNT_TYPES = (
    "indian_broker",
    "us_broker",
    "mutual_fund_folio",
    "gold_physical",
    "cash",
    "cash_wallet",
    "fixed_deposit",
    "other",
)
MANUAL_ACCOUNT_TYPES = (
    "gold_physical",
    "cash",
    "cash_wallet",
    "fixed_deposit",
    "other",
)
ENTRY_MODES = ("automatic", "manual")

ASSET_CLASSES = (
    "indian_equity",
    "indian_mutual_fund",
    "us_equity",
    "etf",
    "gold_etf",
    "sgb",
    "physical_gold",
    "cash",
    "fixed_deposit",
    "other",
    "cryptocurrency",
)
# Shared CHECK expression (DATABASE_DESIGN). Reused by the provider instrument
# catalog so both asset-class CHECK constraints stay in sync. Kept
# byte-identical to the migration DDL (no space after commas).
ASSET_CLASS_CHECK_SQL = (
    "asset_class IN (" + ",".join(f"'{c}'" for c in ASSET_CLASSES) + ")"
)


class Portfolio(Base):
    __tablename__ = "portfolios"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_portfolios_user_name"),
        Index(
            "uq_portfolios_one_default_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_default = true"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    base_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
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


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "account_type IN ('indian_broker','us_broker','mutual_fund_folio','gold_physical','cash','cash_wallet','fixed_deposit','other')",
            name="ck_accounts_account_type",
        ),
        CheckConstraint(
            "entry_mode IN ('automatic','manual')", name="ck_accounts_entry_mode"
        ),
        CheckConstraint(
            "entry_mode = 'automatic' OR account_type IN ('gold_physical','cash','cash_wallet','fixed_deposit','other')",
            name="ck_accounts_manual_only_for_manual_asset_types",
        ),
        Index("ix_accounts_user_portfolio", "user_id", "portfolio_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("portfolios.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    account_type: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    institution_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    entry_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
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


class DataProvider(Base):
    __tablename__ = "data_providers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('available','planned','unsupported')",
            name="ck_data_providers_status",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="planned", server_default="planned"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProviderAccountLink(Base):
    __tablename__ = "provider_account_links"
    __table_args__ = (
        UniqueConstraint(
            "provider_code",
            "external_account_ref",
            name="uq_provider_account_links_external",
        ),
        CheckConstraint(
            "status IN ('active','disabled')", name="ck_provider_account_links_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    provider_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("data_providers.code", ondelete="RESTRICT"),
        nullable=False,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    external_account_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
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


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (
        CheckConstraint(
            ASSET_CLASS_CHECK_SQL,
            name="ck_instruments_asset_class",
        ),
        Index(
            "uq_instruments_isin",
            "isin",
            unique=True,
            postgresql_where=text("isin IS NOT NULL"),
        ),
        Index(
            "uq_instruments_exchange_ticker",
            "exchange",
            "ticker",
            unique=True,
            postgresql_where=text("exchange IS NOT NULL AND ticker IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    asset_class: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True)
    exchange: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ticker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )


class InstrumentProviderRef(Base):
    __tablename__ = "instrument_provider_refs"
    __table_args__ = (
        UniqueConstraint(
            "provider_code",
            "external_symbol",
            name="uq_instrument_provider_refs_symbol",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    provider_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("data_providers.code", ondelete="RESTRICT"),
        nullable=False,
    )
    external_symbol: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


