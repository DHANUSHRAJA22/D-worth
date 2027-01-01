from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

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


class SyncRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_code: str = Field(default="fixture", min_length=1, max_length=64)
    scope: Literal[
        "accounts",
        "transactions",
        "holdings",
        "prices",
        "nav",
        "fx",
        "corporate_actions",
        "all",
    ] = "all"
    account_id: uuid.UUID | None = None


class SyncRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    provider_code: str
    account_id: uuid.UUID | None
    scope: str
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    stats: dict[str, Any]
    error_summary: str | None


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    actor: str
    entity_type: str
    entity_id: uuid.UUID
    action: str
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    sync_run_id: uuid.UUID | None
    occurred_at: datetime
