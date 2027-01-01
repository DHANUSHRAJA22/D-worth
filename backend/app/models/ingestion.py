from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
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

SYNC_SCOPES = (
    "accounts",
    "transactions",
    "holdings",
    "prices",
    "nav",
    "fx",
    "corporate_actions",
    "all",
)
SYNC_TRIGGERS = ("scheduled", "manual")
SYNC_STATUSES = ("running", "succeeded", "partial", "failed")
INGESTION_ENTITY_TYPES = (
    "transaction",
    "position_snapshot",
    "price",
    "fx_rate",
    "corporate_action",
    "account",
)


class SyncRun(Base):
    __tablename__ = "sync_runs"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('accounts','transactions','holdings','prices','nav','fx','corporate_actions','all')",
            name="ck_sync_runs_scope",
        ),
        CheckConstraint("trigger IN ('scheduled','manual')", name="ck_sync_runs_trigger"),
        CheckConstraint(
            "status IN ('running','succeeded','partial','failed')", name="ck_sync_runs_status"
        ),
        Index("ix_sync_runs_provider_started", "provider_code", "started_at"),
        # At most one running sync per provider + scope (+ account when set).
        Index(
            "uq_sync_runs_one_running_global",
            "provider_code",
            "scope",
            unique=True,
            postgresql_where=text("status = 'running' AND account_id IS NULL"),
        ),
        Index(
            "uq_sync_runs_one_running_account",
            "provider_code",
            "scope",
            "account_id",
            unique=True,
            postgresql_where=text("status = 'running' AND account_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    provider_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("data_providers.code", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running", server_default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cursor_before: Mapped[str | None] = mapped_column(Text, nullable=True)
    cursor_after: Mapped[str | None] = mapped_column(Text, nullable=True)
    stats: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class IngestionRecord(Base):
    __tablename__ = "ingestion_records"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('transaction','position_snapshot','price','fx_rate','corporate_action','account')",
            name="ck_ingestion_records_entity_type",
        ),
        UniqueConstraint(
            "provider_code",
            "account_id",
            "entity_type",
            "external_id",
            name="uq_ingestion_records_natural",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("data_providers.code", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    raw_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_sync_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sync_runs.id", ondelete="SET NULL"), nullable=True
    )
