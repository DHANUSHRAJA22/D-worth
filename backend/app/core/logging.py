from __future__ import annotations

import logging
import re
import traceback
from typing import Any

_SENSITIVE_PATTERNS = [
    re.compile(r"(?i)(dworth_session=)[^;\s]+"),
    re.compile(r"(?i)(dworth_csrf=)[^;\s]+"),
    re.compile(r"\$argon2[a-z]{0,6}\$[^\s'\"]+"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(
        r"(?i)\b(password|passwd|secret|token|authorization|cookie|apikey|"
        r"api[_-]?key|x-api-key|access[_-]?key|secret[_-]?key|key)"
        r"(['\"]?\s*[:=]\s*['\"]?)([^'\"\s,;}&]+)"
    ),
    re.compile(
        r"(?i)([?&](?:api[_-]?key|apikey|access[_-]?token|token|secret|key)=)"
        r"([^&\s'\"#]+)"
    ),
]


def redact_text(text: str) -> str:
    redacted = text
    redacted = _SENSITIVE_PATTERNS[0].sub(r"\1[REDACTED]", redacted)
    redacted = _SENSITIVE_PATTERNS[1].sub(r"\1[REDACTED]", redacted)
    redacted = _SENSITIVE_PATTERNS[2].sub("[REDACTED_HASH]", redacted)
    redacted = _SENSITIVE_PATTERNS[3].sub("Bearer [REDACTED]", redacted)
    redacted = _SENSITIVE_PATTERNS[4].sub(
        lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", redacted
    )
    redacted = _SENSITIVE_PATTERNS[5].sub(r"\1[REDACTED]", redacted)
    return redacted


class RedactionFilter(logging.Filter):
    """Redact credentials, session tokens, hashes and tracebacks from logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = redact_text(message)
        record.args = ()
        if record.exc_info:
            try:
                tb_text = "".join(traceback.format_exception(*record.exc_info))
            except Exception:
                exc = record.exc_info[1] if len(record.exc_info) > 1 else None
                tb_text = str(exc) if exc is not None else ""
            record.exc_text = redact_text(tb_text)
            # Prevent the formatter from re-rendering the unredacted traceback.
            record.exc_info = None
        elif record.exc_text:
            record.exc_text = redact_text(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_text(str(record.stack_info))
        return True


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if any(getattr(h, "_dworth_handler", False) for h in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    handler.addFilter(RedactionFilter())
    handler._dworth_handler = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(level)
    # Avoid duplicate/verbose third-party loggers leaking request bodies.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


class RedactingFilterForTests:
    """Helper used by tests to assert redaction behaviour."""

    @staticmethod
    def apply(value: Any) -> str:
        return redact_text(str(value))
