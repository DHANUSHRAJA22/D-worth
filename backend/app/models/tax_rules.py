"""Tax rule models for capital gains computation (Phase 4).

Rules classify realized gains as short-term or long-term by holding period
and apply configurable rates; an exemption can be applied to long-term gains.
A rule with a NULL user_id is a system-wide default; user rows override it.

Phase 5 (migration 0006) additionally versions tax rules by financial year in
``tax_rule_versions``; :class:`TaxRuleVersion` maps that table.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TaxRule(Base):
    __tablename__ = "tax_rules"
    __table_args__ = (
        CheckConstraint("long_term_minimum_days > 0", name="ck_tax_rules_min_days_positive"),
        CheckConstraint("short_term_rate >= 0", name="ck_tax_rules_short_term_rate_non_negative"),
        CheckConstraint("long_term_rate >= 0", name="ck_tax_rules_long_term_rate_non_negative"),
        CheckConstraint("exemption_amount >= 0", name="ck_tax_rules_exemption_non_negative"),
        Index("ix_tax_rules_user_asset_class", "user_id", "asset_class"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    asset_class: Mapped[str | None] = mapped_column(
        String(32), nullable=True, index=True
    )
    long_term_minimum_days: Mapped[int] = mapped_column(Integer, nullable=False)
    short_term_rate: Mapped[Decimal] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=False
    )
    long_term_rate: Mapped[Decimal] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=False
    )
    exemption_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4, asdecimal=True),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TaxRuleVersion(Base):
    """A single versioned tax rule for one financial year and asset class.

    Mirrors the ``tax_rule_versions`` table created by migration 0006.
    Seeded rates are indicative planning figures, not professional tax advice.
    """

    __tablename__ = "tax_rule_versions"
    __table_args__ = (
        CheckConstraint(
            "financial_year ~ '^[0-9]{4}-[0-9]{2}$'",
            name="ck_tax_rule_versions_fy_format",
        ),
        CheckConstraint("rule_value >= 0", name="ck_tax_rule_versions_value_non_negative"),
        CheckConstraint(
            "rule_type IN ('stcg_ltcg_threshold','stcg_rate','ltcg_rate','ltcg_exemption','dividend_tax_rate','surcharge_rate','cess_rate')",
            name="ck_tax_rule_versions_rule_type",
        ),
        CheckConstraint(
            "rule_type_enum IN ('threshold','rate','exemption_amount')",
            name="ck_tax_rule_versions_rule_type_enum",
        ),
        Index("ix_tax_rule_versions_fy_asset_class", "financial_year", "asset_class"),
        Index("ix_tax_rule_versions_active", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # India financial year, e.g. "2025-26" (1 April 2025 - 31 March 2026).
    financial_year: Mapped[str] = mapped_column(String(9), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    asset_class: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_value: Mapped[Decimal] = mapped_column(
        Numeric(20, 6, asdecimal=True), nullable=False
    )
    rule_type_enum: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
# Phase 5: versioned India financial-year tax rules

ASSET_CLASS_ALL = "all"

