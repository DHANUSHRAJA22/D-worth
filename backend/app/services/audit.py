"""Append-only audit writer (D-018 / O-09).

Audit rows are added to the caller's session so they commit or roll back in
the same transaction as the recorded business change. There is no update or
delete path in the application.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditLog

_SENSITIVE_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "api_key",
    "apikey",
    "credential",
    "password_hash",
    "session_token",
    "csrf",
)

NIL_UUID = uuid.UUID(int=0)


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            key_lower = str(key).lower()
            if any(fragment in key_lower for fragment in _SENSITIVE_FRAGMENTS):
                continue
            result[str(key)] = _sanitize(item)
        return result
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def sanitize_state(state: dict[str, Any] | None) -> dict[str, Any] | None:
    if state is None:
        return None
    return _sanitize(state)


def write_audit(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    actor: str,
    entity_type: str,
    entity_id: uuid.UUID,
    action: str,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    sync_run_id: uuid.UUID | None = None,
) -> AuditLog:
    """Stage an append-only audit row in the current transaction."""
    entry = AuditLog(
        user_id=user_id,
        actor=actor,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        before_state=sanitize_state(before_state),
        after_state=sanitize_state(after_state),
        sync_run_id=sync_run_id,
    )
    db.add(entry)
    return entry
