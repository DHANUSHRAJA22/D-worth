"""Mutual fund allocation analytics (Phase 4).

Category-wise MF allocation. All arithmetic is exact Decimal; no floats.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from app.core.decimals import ensure_decimal
from app.core.errors import AppError

ZERO = Decimal("0")
HUNDRED = Decimal("100")

# Canonical MF categories. Categories outside this set are still accepted and
# grouped under their exact name; this list documents the common cases.
MF_CATEGORIES = ("equity", "debt", "hybrid", "liquid", "gold", "international", "other")


@dataclass(frozen=True)
class MfAllocationEntry:
    """One category line in an MF allocation."""

    category: str
    value: Decimal
    percent_of_total: Decimal


def _category_value(item: object) -> tuple[str, Decimal]:
    """Extract ``(category, value)`` from an attribute- or dict-style item."""
    if hasattr(item, "category"):
        category = item.category
        value = item.value
    else:
        category = item["category"]
        value = item["value"]
    category = str(category).strip()
    if not category:
        raise AppError(422, "validation_error", "MF category must not be empty")
    return category, ensure_decimal(value)


def compute_mf_allocation(holdings: Sequence[object]) -> list[MfAllocationEntry]:
    """Category-wise MF allocation with values and percentages of the total.

    Args:
        holdings: Items exposing ``category`` and ``value`` (attributes or
            mapping keys). Values are validated as Decimal but are not
            rounded here; callers quantize at the presentation boundary.

    Returns:
        Allocation entries sorted by category, each with value and
        ``percent_of_total``. Empty input returns an empty list.
    """
    totals: dict[str, Decimal] = {}
    for item in holdings:
        category, value = _category_value(item)
        if value < ZERO:
            raise AppError(
                422, "validation_error", f"MF holding value must not be negative: {category}"
            )
        totals[category] = totals.get(category, ZERO) + value

    total = sum(totals.values(), ZERO)
    entries = [
        MfAllocationEntry(
            category=category,
            value=value,
            percent_of_total=(value / total * HUNDRED) if total > ZERO else ZERO,
        )
        for category, value in sorted(totals.items())
    ]
    return entries


def compute_category_allocation(positions: Sequence[object]) -> dict[str, Decimal]:
    """Group positions by MF category: ``{category: total value}``.

    Thin wrapper around :func:`compute_mf_allocation` returning raw category
    totals (no percentages). Values remain unrounded Decimal.
    """
    return {
        entry.category: entry.value for entry in compute_mf_allocation(positions)
    }
