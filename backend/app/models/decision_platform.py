"""Models for D-worth Decision Platform (Milestones 1 through 12).

Covers Truth & Reconciliation, Liquidity Assumptions, Financial Digital Twin
scenarios, Decision Journal & Rehearsal, Wealth Exposure Profiles, Financial
Immune System findings, private Document Offer Analysis (with page/excerpt
provenance and prompt-injection flagging), AI Provider Config & Consent logs
(zero plaintext API keys in DB), and backend Entitlements / Usage tracking.

All monetary fields use exact ``Numeric(16, 2)`` / ``Decimal``.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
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
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


# ---------------------------------------------------------------------------
# Milestone 1: Financial Truth Engine
# ---------------------------------------------------------------------------


class ReconciliationBatch(Base):
    __tablename__ = "reconciliation_batches"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "content_sha256", name="uq_recon_batches_user_sha256"
        ),
        CheckConstraint(
            "source_kind IN ('broker_csv','cas','bank_statement','manual_batch')",
            name="ck_recon_batches_source_kind",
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
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflict_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmatched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    statement_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ReconciliationItem(Base):
    __tablename__ = "reconciliation_items"
    __table_args__ = (
        CheckConstraint(
            "match_status IN ('exact','high','uncertain','duplicate','conflict','unmatched')",
            name="ck_recon_items_match_status",
        ),
        CheckConstraint(
            "resolution IN ('pending','confirmed','dismissed')",
            name="ck_recon_items_resolution",
        ),
        Index("ix_recon_items_user_status", "user_id", "match_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("reconciliation_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)
    row_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tx_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    symbol_or_merchant: Mapped[str | None] = mapped_column(String(160), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    match_status: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0")
    )
    matched_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    matched_record_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    difference_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    resolution: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# Milestone 2: Liquidity Assumptions
# ---------------------------------------------------------------------------


class LiquidityProfile(Base):
    __tablename__ = "liquidity_profiles"
    __table_args__ = (
        CheckConstraint("payday_of_month BETWEEN 1 AND 31", name="ck_liq_payday"),
        CheckConstraint(
            "emergency_months BETWEEN 1 AND 36", name="ck_liq_emergency_months"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    cash_today: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    settlement_7d_amount: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    liquid_30d_amount: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    locked_beyond_30d: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    withdrawal_penalty_est: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    known_taxes_fees: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    emergency_reserve: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    reserved_for_goals: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    monthly_essential_expenses: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    emergency_months: Mapped[int] = mapped_column(
        Integer, nullable=False, default=6, server_default="6"
    )
    payday_of_month: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# ---------------------------------------------------------------------------
# Milestone 3: Financial Digital Twin
# ---------------------------------------------------------------------------


class FinancialScenario(Base):
    __tablename__ = "financial_scenarios"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    calc_version: Mapped[str] = mapped_column(
        String(16), nullable=False, default="twin-v1", server_default="twin-v1"
    )
    horizon_months: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    assumptions_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    events_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    results_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# ---------------------------------------------------------------------------
# Milestone 4: Decision Journal & Rehearsal
# ---------------------------------------------------------------------------


class DecisionEntry(Base):
    __tablename__ = "decision_entries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned','executed','reviewed','cancelled')",
            name="ck_decision_entries_status",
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
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    alternatives_considered: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    assumptions: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_monthly_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2), nullable=True
    )
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    deviation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="planned", server_default="planned"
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


# ---------------------------------------------------------------------------
# Milestone 5: Wealth Exposure Profile
# ---------------------------------------------------------------------------


class ExposureProfile(Base):
    __tablename__ = "exposure_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    employer_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    employer_sector: Mapped[str | None] = mapped_column(String(80), nullable=True)
    employer_country: Mapped[str] = mapped_column(
        String(64), nullable=False, default="India", server_default="India"
    )
    employer_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    single_asset_threshold_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("25.00"), server_default="25.00"
    )
    sector_threshold_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("35.00"), server_default="35.00"
    )
    currency_threshold_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("85.00"), server_default="85.00"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# ---------------------------------------------------------------------------
# Milestone 7: Financial Immune System
# ---------------------------------------------------------------------------


class ImmuneFinding(Base):
    __tablename__ = "immune_findings"
    __table_args__ = (
        CheckConstraint(
            "finding_type IN ('duplicate_charge','unusual_fee','subscription_increase',"
            "'missed_refund','insurance_renewal','unmatched_payment')",
            name="ck_immune_findings_type",
        ),
        CheckConstraint(
            "status IN ('open','investigating','resolved','dismissed')",
            name="ck_immune_findings_status",
        ),
        CheckConstraint(
            "severity IN ('low','medium','high')",
            name="ck_immune_findings_severity",
        ),
        UniqueConstraint("user_id", "dedupe_key", name="uq_immune_findings_user_dedupe"),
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
    dedupe_key: Mapped[str] = mapped_column(String(120), nullable=False)
    finding_type: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_savings: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    confirmed_savings: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default="open"
    )
    evidence_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# ---------------------------------------------------------------------------
# Milestone 8: Private Document Offer Analysis
# ---------------------------------------------------------------------------


class AnalyzedDocument(Base):
    __tablename__ = "analyzed_documents"
    __table_args__ = (
        CheckConstraint(
            "doc_type IN ('loan_offer','insurance_policy','other')",
            name="ck_analyzed_docs_type",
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
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(String(240), nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_used: Mapped[str] = mapped_column(String(48), nullable=False)
    injection_flagged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    injection_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_conditions_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentClaim(Base):
    __tablename__ = "document_claims"
    __table_args__ = (
        CheckConstraint(
            "confirmation_status IN ('unconfirmed','confirmed','rejected')",
            name="ck_doc_claims_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analyzed_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_key: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_value: Mapped[str] = mapped_column(String(240), nullable=False)
    source_page: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.70")
    )
    confirmation_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unconfirmed", server_default="unconfirmed"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# Milestone 10: AI Provider Configuration & Consent Logs (NO plaintext keys!)
# ---------------------------------------------------------------------------


class AIProviderConfig(Base):
    __tablename__ = "ai_provider_configs"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('deterministic','ollama','byok_openai','byok_anthropic','byok_gemini')",
            name="ck_ai_provider_configs_provider",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    provider: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="deterministic",
        server_default="deterministic",
    )
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ollama_endpoint: Mapped[str | None] = mapped_column(String(200), nullable=True)
    external_data_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class AIConsentLog(Base):
    __tablename__ = "ai_consent_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    data_categories_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    consented: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# Milestone 12: Backend Entitlements & Usage Tracking
# ---------------------------------------------------------------------------


class UserEntitlement(Base):
    __tablename__ = "user_entitlements"
    __table_args__ = (
        CheckConstraint(
            "tier IN ('free','pro','household')",
            name="ck_user_entitlements_tier",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    tier: Mapped[str] = mapped_column(
        String(20), nullable=False, default="free", server_default="free"
    )
    is_test_entitlement: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    household_members_json: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class FeatureUsageLog(Base):
    __tablename__ = "feature_usage_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    feature_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    period_key: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    units: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
