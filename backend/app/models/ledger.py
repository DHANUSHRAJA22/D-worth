from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

from decimal import Decimal as _Decimal  # noqa: F401

TRANSACTION_TYPES = (
    "buy",
    "sell",
    "dividend",
    "interest",
    "fee",
    "tax",
    "transfer_in",
    "transfer_out",
    "bonus",
    "split",
    "reverse_split",
    "maturity",
    "principal_in",
    "principal_out",
    "other",
)

# Allowed unit-price provenance sources. 'user' requires NULL as_of;
# provider-sourced prices require a non-null as_of date.
UNIT_PRICE_SOURCES = ("user", "provider_eod", "provider_quote")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('buy','sell','dividend','interest','fee','tax','transfer_in','transfer_out','bonus','split','reverse_split','maturity','principal_in','principal_out','other')",
            name="ck_transactions_type",
        ),
        CheckConstraint(
            "status IN ('posted','superseded','reversed')",
            name="ck_transactions_status",
        ),
        CheckConstraint(
            "quantity IS NULL OR quantity >= 0",
            name="ck_transactions_quantity_non_negative",
        ),
        CheckConstraint("fees_amount >= 0", name="ck_transactions_fees_non_negative"),
        CheckConstraint("taxes_amount >= 0", name="ck_transactions_taxes_non_negative"),
        CheckConstraint(
            "unit_price_source IS NULL OR unit_price_source IN ('user','provider_eod','provider_quote')",
            name="ck_transactions_unit_price_source_allowed",
        ),
        CheckConstraint(
            "unit_price_source IS NULL "
            "OR (unit_price_source = 'user' AND unit_price_as_of IS NULL) "
            "OR (unit_price_source IN ('provider_eod','provider_quote') AND unit_price_as_of IS NOT NULL)",
            name="ck_transactions_unit_price_provenance_semantics",
        ),
        CheckConstraint(
            "unit_price_as_of IS NULL OR unit_price_source IS NOT NULL",
            name="ck_transactions_unit_price_as_of_requires_source",
        ),
        Index(
            "uq_transactions_provider_external",
            "provider_code",
            "account_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index(
            "ix_transactions_user_account_trade_date",
            "user_id",
            "account_id",
            "trade_date",
        ),
        Index(
            "ix_transactions_user_instrument_trade_date",
            "user_id",
            "instrument_id",
            "trade_date",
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
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    unit_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=True
    )
    unit_price_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_price_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    gross_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=True
    )
    fees_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    taxes_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    net_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=True
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    provider_code: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("data_providers.code", ondelete="RESTRICT"),
        nullable=True,
    )
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sync_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sync_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="posted", server_default="posted"
    )
    supersedes_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transactions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    corporate_action_type: Mapped[str | None] = mapped_column(String(32))
    corporate_action_ex_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class PositionSnapshot(Base):
    __tablename__ = "position_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "instrument_id",
            "provider_code",
            "as_of",
            name="uq_position_snapshots_natural",
        ),
        CheckConstraint(
            "quantity >= 0", name="ck_position_snapshots_quantity_non_negative"
        ),
        Index("ix_position_snapshots_account_as_of", "account_id", "as_of"),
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
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=False
    )
    reported_cost_basis: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=True
    )
    cost_basis_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    market_value: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=True
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    provider_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("data_providers.code", ondelete="RESTRICT"),
        nullable=False,
    )
    sync_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sync_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
