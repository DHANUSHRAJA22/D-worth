"""Safe observability helpers for audit and logs: never expose secrets."""

from __future__ import annotations

from app.core.logging import redact_text


def safe_error_summary(exc: BaseException | str, *, limit: int = 300) -> str:
    """Return a sanitized, length-bounded error summary for sync runs/logs."""
    message = str(exc) if not isinstance(exc, str) else exc
    if not message:
        message = exc.__class__.__name__ if isinstance(exc, BaseException) else "error"
    redacted = redact_text(message)
    if len(redacted) > limit:
        redacted = redacted[: limit - 3] + "..."
    return redacted
