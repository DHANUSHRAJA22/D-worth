"""MF SIP analytics (Phase 4).

XIRR for dated SIP installments, lumpsum equivalence, and related helpers.
All arithmetic is exact :class:`decimal.Decimal`; day-count fractions use a
365-day basis consistent with ``app.services.analytics.xirr``. No floats.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.decimals import ensure_decimal
from app.core.errors import AppError
from app.services.analytics.xirr import compute_xirr

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
DAYS_PER_YEAR = Decimal("365")

DEFAULT_GUESS = Decimal("0.1")


@dataclass(frozen=True)
class SipXirrResult:
    """SIP XIRR result."""

    xirr: Decimal
    xirr_percent: Decimal


@dataclass(frozen=True)
class SipLumpsumEquivalent:
    """Lumpsum invested at ``start_date`` equivalent to the SIP corpus.

    Both the SIP flows and the lumpsum compound at the SIP's own XIRR from
    their respective start dates to ``end_date``; the equivalent lumpsum is
    the amount whose future value equals the SIP's future value at
    ``end_date``.
    """

    equivalent_lumpsum: Decimal
    sip_terminal_value: Decimal
    lumpsum_terminal_value: Decimal
    difference: Decimal  # sip_terminal_value - lumpsum_terminal_value


def compute_sip_xirr(
    flows: list[tuple[date, Decimal]], *, guess: Decimal = DEFAULT_GUESS
) -> Decimal:
    """XIRR for dated SIP installments.

    Args:
        flows: ``(date, amount)`` pairs. SIP installments are negative
            (money out), dividends/partial withdrawals positive, and the
            terminal portfolio value is the final positive flow. Irregular
            dates, missed installments and mid-series withdrawals are all
            handled natively by the dated cash-flow solver.
        guess: Initial annual rate guess (default 10%).

    Returns:
        The annualised effective rate as a :class:`Decimal` fraction.

    Raises:
        AppError(422): fewer than two flows, all flows on one date, or no
            sign change (the SIP XIRR cannot be solved without a terminal
            value).
        TypeError: if any amount is a float (forbidden in financial paths).
    """
    if len(flows) < 2:
        raise AppError(
            422,
            "sip_insufficient_data",
            "SIP XIRR requires at least two dated cash flows",
        )
    return compute_xirr(flows, guess=guess)


def compute_sip_xirr_percentage(flows: list[tuple[date, Decimal]]) -> Decimal:
    """SIP XIRR expressed as a percentage (presentation boundary)."""
    return compute_sip_xirr(flows) * HUNDRED


def compute_sip_lumpsum_equivalent(
    sip_flows: list[tuple[date, Decimal]],
    lumpsum_amount: Decimal | int | str,
    start_date: date,
    end_date: date,
) -> SipLumpsumEquivalent:
    """Lumpsum at ``start_date`` with the same terminal value as the SIP.

    Args:
        sip_flows: Dated SIP cash flows (installments negative, terminal
            value positive).
        lumpsum_amount: Candidate lumpsum invested at ``start_date`` for
            comparison.
        start_date: SIP start / lumpsum investment date.
        end_date: Valuation date at which the two are compared.

    Returns:
        :class:`SipLumpsumEquivalent` with the equivalent lumpsum, both
        terminal values, and their difference at ``end_date``, all
        compounded at the SIP's XIRR.
    """
    if end_date <= start_date:
        raise AppError(
            422,
            "sip_invalid_range",
            "end_date must be after start_date",
        )
    lumpsum_amount = ensure_decimal(lumpsum_amount)
    if lumpsum_amount < ZERO:
        raise AppError(422, "sip_invalid_amount", "lumpsum_amount must not be negative")

    rate = compute_sip_xirr(sip_flows)  # propagates AppError when unsolvable
    base = ONE + rate

    sip_terminal = ZERO
    for flow_date, amount in sip_flows:
        amount = ensure_decimal(amount)
        days = (end_date - flow_date).days
        sip_terminal += amount * (base ** (Decimal(days) / DAYS_PER_YEAR))

    hold_days = (end_date - start_date).days
    growth = base ** (Decimal(hold_days) / DAYS_PER_YEAR)
    equivalent_lumpsum = sip_terminal / growth
    lumpsum_terminal = lumpsum_amount * growth
    difference = sip_terminal - lumpsum_terminal
    return SipLumpsumEquivalent(
        equivalent_lumpsum=equivalent_lumpsum,
        sip_terminal_value=sip_terminal,
        lumpsum_terminal_value=lumpsum_terminal,
        difference=difference,
    )
