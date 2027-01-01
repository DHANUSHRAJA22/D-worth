"""Conservative validation for Indian market identifiers (NSE/BSE).

These helpers are shared by request schemas, the market service and the TejHQ
adapter so hostile exchange/symbol values are rejected before any provider
network I/O or URL path construction.
"""

from __future__ import annotations

import re

INDIAN_EXCHANGES = frozenset({"NSE", "BSE"})

# Real NSE/BSE tickers are alphanumeric with a few separators (M&M,
# BAJAJ-AUTO, etc.). Dots are permitted inside a ticker but never as a
# traversal component; control chars/whitespace/slashes/query markers are not.
_INDIAN_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9&\-_.]{0,63}$")


def normalize_indian_exchange(value: str | None) -> str | None:
    """Return the uppercase exchange when it is NSE/BSE, otherwise None."""
    if value is None:
        return None
    normalized = value.strip().upper()
    return normalized if normalized in INDIAN_EXCHANGES else None


def is_valid_indian_symbol(value: str | None) -> bool:
    if value is None:
        return False
    normalized = value.strip().upper()
    if not normalized or len(normalized) > 64:
        return False
    if ".." in normalized or normalized.endswith("."):
        return False
    return _INDIAN_SYMBOL_RE.fullmatch(normalized) is not None


def normalize_indian_symbol(value: str | None) -> str | None:
    """Return the normalized symbol when valid, otherwise None."""
    if value is None:
        return None
    normalized = value.strip().upper()
    return normalized if is_valid_indian_symbol(normalized) else None
