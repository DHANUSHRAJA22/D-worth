"""Time-weighted return (TWR) calculator (Phase 2+).

TWR links sub-period returns geometrically, removing the effect of external
cash-flow timing::

    TWR = product(1 + r_i) - 1

where each sub-period return ``r_i`` is computed between consecutive external
cash flows or valuation dates, separating inflows/outflows so that portfolio
performance is not distorted by the size or timing of deposits/withdrawals.

All arithmetic uses :class:`decimal.Decimal` with full working precision; no
floats (D-017 / D-008).
"""

from __future__ import annotations

from decimal import Decimal, localcontext

from app.core.errors import AppError

__all__ = [
    "compute_twr",
    "sub_period_return",
    "TwrError",
    "TwrInsufficientData",
    "TwrDomainError",
]


class TwrError(ValueError):
    """Base TWR error."""


class TwrInsufficientData(TwrError):
    """No sub-period returns provided."""


class TwrDomainError(TwrError):
    """A sub-period linking factor is <= 0 (100%+ loss in a period)."""


ZERO = Decimal("0")
ONE = Decimal("1")


def sub_period_return(
    value_before: Decimal,
    value_after: Decimal,
    external_flow: Decimal = ZERO,
) -> Decimal:
    """Compute a flow-adjusted sub-period return.

    ``r_i = (value_after - external_flow) / value_before - 1``

    This removes the effect of external flows so TWR measures pure market
    performance independent of deposit/withdrawal timing.

    Args:
        value_before: Portfolio value immediately before the external flow.
        value_after: Portfolio value immediately after the external flow.
        external_flow: External cash flow during the sub-period
            (positive = inflow to portfolio, negative = withdrawal).

    Returns:
        Sub-period return as a Decimal fraction.

    Raises:
        TwrDomainError: If ``value_before <= 0`` (cannot compute a return
            from a non-positive base).
    """
    if value_before <= ZERO:
        raise TwrDomainError(
            "value_before must be positive to compute a sub-period return"
        )
    return (value_after - external_flow) / value_before - ONE


def compute_twr(
    sub_period_returns: Sequence[Decimal],
) -> Decimal:
    """Link sub-period returns into a horizon TWR.

    Args:
        sub_period_returns: List of sub-period returns as Decimal fractions
            (e.g. ``Decimal("0.10")`` for +10%). Each element must be > -1
            (linking factor > 0).

    Returns:
        Horizon TWR as a Decimal fraction.

    Raises:
        TwrInsufficientData: Empty list.
        TwrDomainError: Any linking factor <= 0.
    """
    if not sub_period_returns:
        raise TwrInsufficientData("TWR requires at least one sub-period return")

    with localcontext() as ctx:
        ctx.prec = 40
        product = ONE
        for r in sub_period_returns:
            factor = ONE + r
            if factor <= ZERO:
                raise TwrDomainError(
                    f"Sub-period return {r} yields non-positive linking factor "
                    "(1 + r <= 0)"
                )
            product *= factor
        return product - ONE


def twr_percentage(
    sub_period_returns: Sequence[Decimal],
) -> Decimal:
    """Convenience wrapper returning TWR as a percentage."""
    return compute_twr(sub_period_returns) * Decimal("100")
