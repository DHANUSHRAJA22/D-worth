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
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.portfolio import ASSET_CLASS_CHECK_SQL

PRICE_KINDS = ("eod_close", "nav", "last")
PRICE_FRESHNESS = ("live", "delayed", "eod")
FX_FRESHNESS = ("live", "delayed", "eod")
MARKET_INSTRUMENT_MARKETS = ("IN", "US", "MF", "CR")


class MarketInstrument(Base):
    """Catalog of instruments addressable by a market-data provider.

    This is a provider-universe mirror (for example TejHQ's ISIN-keyed
    NSE/BSE symbols for the free EOD stack), independent of the user-owned
    ``instruments`` asset master. User-instrument to provider-symbol
    resolution continues through ``instrument_provider_refs``; the catalog
    supports ISIN-first lookup, provider symbol validation and last/prev
    close snapshots with an explicit ``as_of`` date instead of silently
    missing data.
    """

    __tablename__ = "market_instruments"
    __table_args__ = (
        CheckConstraint(
            "market IN ('IN','US','MF','CR')", name="ck_market_instruments_market"
        ),
        CheckConstraint(
            ASSET_CLASS_CHECK_SQL, name="ck_market_instruments_asset_class"
        ),
        UniqueConstraint(
            "provider_code",
            "exchange",
            "symbol",
            name="uq_market_instruments_identity",
        ),
        Index("ix_market_instruments_market_exchange", "market", "exchange"),
        Index("ix_market_instruments_name", "name"),
        Index("ix_market_instruments_isin", "isin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provider_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("data_providers.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    market: Mapped[str] = mapped_column(String(8), nullable=False)
    exchange: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    series: Mapped[str | None] = mapped_column(String(16), nullable=True)
    asset_class: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    last_close: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=True
    )
    prev_close: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=True
    )
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Price(Base):
    __tablename__ = "prices"
    __table_args__ = (
        CheckConstraint(
            "price_kind IN ('eod_close','nav','last')", name="ck_prices_kind"
        ),
        CheckConstraint(
            "freshness IN ('live','delayed','eod')", name="ck_prices_freshness"
        ),
        CheckConstraint("value >= 0", name="ck_prices_value_non_negative"),
        UniqueConstraint(
            "instrument_id", "price_kind", "source", "as_of", name="uq_prices_natural"
        ),
        Index("ix_prices_instrument_as_of", "instrument_id", "as_of"),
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
    price_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    value: Mapped[Decimal] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    freshness: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FxRate(Base):
    __tablename__ = "fx_rates"
    __table_args__ = (
        CheckConstraint(
            "freshness IN ('live','delayed','eod')", name="ck_fx_rates_freshness"
        ),
        CheckConstraint("rate > 0", name="ck_fx_rates_rate_positive"),
        UniqueConstraint(
            "base_currency",
            "quote_currency",
            "source",
            "as_of",
            name="uq_fx_rates_natural",
        ),
        Index("ix_fx_rates_pair_as_of", "base_currency", "quote_currency", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    rate: Mapped[Decimal] = mapped_column(
        Numeric(24, 10, asdecimal=True), nullable=False
    )
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    freshness: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ManualValuation(Base):
    __tablename__ = "manual_valuations"
    __table_args__ = (
        CheckConstraint(
            "source_kind = 'MANUAL'", name="ck_manual_valuations_source_kind_manual"
        ),
        CheckConstraint(
            "freshness = 'manual'", name="ck_manual_valuations_freshness_manual"
        ),
        CheckConstraint(
            "status IN ('active','superseded')", name="ck_manual_valuations_status"
        ),
        CheckConstraint(
            "value_amount >= 0", name="ck_manual_valuations_value_non_negative"
        ),
        CheckConstraint(
            "quantity IS NULL OR quantity >= 0",
            name="ck_manual_valuations_quantity_non_negative",
        ),
        CheckConstraint(
            "quantity IS NULL OR quantity_unit IS NOT NULL",
            name="ck_manual_valuations_quantity_unit_required",
        ),
        Index(
            "uq_manual_valuations_active_account_date_no_instrument",
            "account_id",
            "valuation_date",
            unique=True,
            postgresql_where=text("status = 'active' AND instrument_id IS NULL"),
        ),
        Index(
            "uq_manual_valuations_active_account_instrument_date",
            "account_id",
            "instrument_id",
            "valuation_date",
            unique=True,
            postgresql_where=text("status = 'active' AND instrument_id IS NOT NULL"),
        ),
        Index(
            "ix_manual_valuations_user_account_date",
            "user_id",
            "account_id",
            "valuation_date",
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
    )
    valuation_date: Mapped[date] = mapped_column(Date, nullable=False)
    value_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    quantity_unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="MANUAL", server_default="MANUAL"
    )
    freshness: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", server_default="manual"
    )
    entered_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("manual_valuations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

