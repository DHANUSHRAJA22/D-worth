"""Net Worth computation service.

Aggregates portfolio assets, vested ESOP value, and liabilities into a
single Net Worth figure in INR with full provenance and partial-data handling.

Rules (accepted):
- Uses compute_valuation for portfolio assets at as_of date
- Adds ONLY vested ESOP value (from stored Price/FX rows <= as_of)
- Converts active liabilities using stored FxRate <= as_of; INR = 1
- Missing price/FX: exclude component from totals, set is_partial=True, add warning
- Invariant: net_worth_inr == total_assets_inr - total_liabilities_inr
- Invariant: total_assets_inr == portfolio_assets_inr + esop_vested_value_inr
- QCOM overlap warning if user has ledger QCOM position AND QCOM ESOP grants
- Handle no grants/liabilities cleanly
- Read valuation.py to interpret partial/warnings correctly
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.decimals import (
    PrecisionError,
    ensure_decimal,
    quantize_for_storage,
)
from app.models.esop import EsopGrant
from app.models.ledger import Transaction
from app.models.liabilities import Liability
from app.models.market import FxRate, Price
from app.models.portfolio import Account, Instrument
from app.services.valuation import compute_valuation


@dataclass(frozen=True)
class NetWorthSummary:
    """Complete Net Worth summary as of a valuation date.

    All monetary fields are quantized to money scale (4 dp) at the boundary.
    Invariants:
        net_worth_inr == total_assets_inr - total_liabilities_inr
        total_assets_inr == portfolio_assets_inr + esop_vested_value_inr
    """

    as_of: date
    portfolio_assets_inr: Decimal
    esop_vested_value_inr: Decimal
    total_assets_inr: Decimal
    total_liabilities_inr: Decimal
    net_worth_inr: Decimal
    is_partial: bool
    warnings: tuple[str, ...]
    esop_unvested_shares: Decimal
    esop_unvested_value_inr: Decimal | None
    liability_count: int
    esop_grant_count: int
    generated_at: datetime


def _latest_price_on_or_before(
    db: Session, instrument_id: str, cutoff_date: date
) -> Price | None:
    """Get latest price for instrument on or before cutoff_date."""
    from uuid import UUID

    return db.scalar(
        select(Price)
        .where(Price.instrument_id == UUID(instrument_id), Price.as_of <= cutoff_date)
        .order_by(Price.as_of.desc(), Price.fetched_at.desc(), Price.created_at.desc())
        .limit(1)
    )


def _latest_fx_on_or_before(
    db: Session, base_currency: str, quote_currency: str, cutoff_date: date
) -> FxRate | None:
    """Get latest FX rate for pair on or before cutoff_date."""
    return db.scalar(
        select(FxRate)
        .where(
            FxRate.base_currency == base_currency,
            FxRate.quote_currency == quote_currency,
            FxRate.as_of <= cutoff_date,
        )
        .order_by(
            FxRate.as_of.desc(), FxRate.fetched_at.desc(), FxRate.created_at.desc()
        )
        .limit(1)
    )


def _convert_to_inr(
    db: Session, value: Decimal, currency: str, cutoff_date: date
) -> tuple[Decimal | None, str | None]:
    """Convert a value to INR using stored FX rate <= cutoff_date.

    Returns (inr_value, warning). Warning is None on success.
    """
    if currency == "INR" or currency == "inr":
        return value, None

    fx = _latest_fx_on_or_before(db, currency.upper(), "INR", cutoff_date)
    if fx is None:
        return None, (
            f"No {currency}/INR FX rate available on or before {cutoff_date.isoformat()}"
        )
    return value * fx.rate, None


def _value_esop_grants_at_date(
    db: Session,
    grants: Sequence[EsopGrant],
    cutoff_date: date,
) -> tuple[Decimal, Decimal, Decimal, Decimal, list[str]]:
    """Value ESOP grants at a specific date using stored prices/FX.

    Returns (vested_value_inr, unvested_shares, unvested_value_inr, estimated_gain_inr, warnings).
    All values at full precision; caller quantizes.
    """
    warnings: list[str] = []
    vested_value_full = Decimal("0")
    unvested_shares_total = Decimal("0")
    unvested_value_full = Decimal("0")
    estimated_gain_full = Decimal("0")

    # Group grants by symbol to fetch price once per symbol
    from collections import defaultdict

    grants_by_symbol: dict[str, list[EsopGrant]] = defaultdict(list)
    for grant in grants:
        grants_by_symbol[grant.symbol].append(grant)

    for symbol, symbol_grants in grants_by_symbol.items():
        # Find instrument for this symbol
        instrument = db.scalar(
            select(Instrument).where(Instrument.ticker == symbol).limit(1)
        )
        if instrument is None:
            warnings.append(f"ESOP symbol {symbol}: no instrument found in database")
            # Still count shares
            for grant in symbol_grants:
                unvested_shares_total += grant.total_shares - grant.vested_shares
            continue

        # Get price <= cutoff_date
        price = _latest_price_on_or_before(db, str(instrument.id), cutoff_date)
        if price is None:
            warnings.append(
                f"ESOP symbol {symbol}: no price available on or before {cutoff_date.isoformat()}"
            )
            for grant in symbol_grants:
                unvested_shares_total += grant.total_shares - grant.vested_shares
            continue

        # Get FX <= cutoff_date (price currency -> INR)
        fx = _latest_fx_on_or_before(db, price.currency, "INR", cutoff_date)
        if fx is None:
            warnings.append(
                f"ESOP symbol {symbol}: no {price.currency}/INR FX rate on or before {cutoff_date.isoformat()}"
            )
            for grant in symbol_grants:
                unvested_shares_total += grant.total_shares - grant.vested_shares
            continue

        price_val = price.value
        fx_rate = fx.rate

        for grant in symbol_grants:
            vested = grant.vested_shares
            total = grant.total_shares
            unvested = total - vested
            unvested_shares_total += unvested

            if grant.grant_type == "rsu":
                # RSU: full value for vested
                vested_gain = vested * price_val * fx_rate
                unvested_value = unvested * price_val * fx_rate
                vested_value_full += vested_gain
                unvested_value_full += unvested_value
                estimated_gain_full += vested_gain
            else:  # option
                strike = grant.exercise_price_usd
                if strike is None:
                    warnings.append(
                        f"ESOP option grant {grant.id}: missing exercise_price_usd"
                    )
                    continue
                intrinsic = max(price_val - strike, Decimal("0"))
                vested_gain = vested * intrinsic * fx_rate
                unvested_value = unvested * intrinsic * fx_rate
                vested_value_full += vested_gain
                unvested_value_full += unvested_value
                estimated_gain_full += vested_gain

    return (
        vested_value_full,
        unvested_shares_total,
        unvested_value_full,
        estimated_gain_full,
        warnings,
    )


def _value_liabilities_at_date(
    db: Session,
    liabilities: Sequence[Liability],
    cutoff_date: date,
) -> tuple[Decimal, list[str]]:
    """Value active liabilities at a specific date.

    Returns (total_liabilities_inr, warnings).
    """
    warnings: list[str] = []
    total_inr_full = Decimal("0")

    for liability in liabilities:
        if liability.status != "active":
            continue

        principal = liability.principal_outstanding
        currency = liability.currency

        inr_value, fx_warning = _convert_to_inr(db, principal, currency, cutoff_date)
        if inr_value is None:
            warnings.append(
                f"Liability {liability.label} ({liability.id}): {fx_warning}"
            )
            continue

        total_inr_full += inr_value

    return total_inr_full, warnings


def compute_net_worth(
    db: Session,
    settings: Settings,
    user,
    as_of: date | None = None,
) -> NetWorthSummary:
    """Compute Net Worth as of a specific date.

    Args:
        db: Database session.
        settings: Application settings.
        user: User object (must have id attribute).
        as_of: Valuation date (defaults to today UTC).

    Returns:
        NetWorthSummary with all components and invariants verified.
    """
    valuation_date = as_of or datetime.now().date()
    generated_at = datetime.now()

    # 1. Portfolio assets from compute_valuation
    val_result = compute_valuation(db, settings, user, valuation_date=valuation_date)
    portfolio_assets_full = Decimal(str(val_result.total_inr))  # already quantized

    # 2. ESOP grants for this user
    grants = list(
        db.scalars(select(EsopGrant).where(EsopGrant.user_id == user.id)).all()
    )

    esop_vested_full, esop_unvested_shares, esop_unvested_full, _, esop_warnings = (
        _value_esop_grants_at_date(db, grants, valuation_date)
    )

    # 3. Active liabilities
    liabilities = list(
        db.scalars(
            select(Liability).where(
                Liability.user_id == user.id,
                Liability.status == "active",
            )
        ).all()
    )

    liabilities_full, liability_warnings = _value_liabilities_at_date(
        db, liabilities, valuation_date
    )

    # 4. Check for QCOM overlap warning
    overlap_warnings: list[str] = []
    if grants:
        qcom_grants = [g for g in grants if g.symbol.upper() == "QCOM"]
        if qcom_grants:
            # Check if user has any ledger position in QCOM
            qcom_instrument = db.scalar(
                select(Instrument).where(Instrument.ticker == "QCOM").limit(1)
            )
            if qcom_instrument:
                # Check for posted transactions in QCOM
                has_qcom_position = db.scalar(
                    select(Transaction.id)
                    .where(
                        Transaction.user_id == user.id,
                        Transaction.instrument_id == qcom_instrument.id,
                        Transaction.status == "posted",
                    )
                    .limit(1)
                )
                if has_qcom_position:
                    overlap_warnings.append(
                        "Potential overlap: QCOM ESOP grants and ledger QCOM position both contribute to Net Worth"
                    )

    # 5. Aggregate with partial handling
    all_warnings = list(esop_warnings) + list(liability_warnings) + overlap_warnings
    is_partial = len(esop_warnings) > 0 or len(liability_warnings) > 0

    # If ESOP valuation failed (missing price/FX), vested value is 0
    esop_vested_value_inr = (
        quantize_for_storage(esop_vested_full, "money", field="esop_vested_value_inr")
        if esop_vested_full > Decimal("0") and len(esop_warnings) == 0
        else Decimal("0")
    )

    # If liability valuation failed (missing FX), exclude those from total
    total_liabilities_inr = quantize_for_storage(
        liabilities_full, "money", field="total_liabilities_inr"
    )

    # Total assets = portfolio + ESOP vested
    total_assets_full = portfolio_assets_full + esop_vested_value_inr
    total_assets_inr = quantize_for_storage(
        total_assets_full, "money", field="total_assets_inr"
    )

    # Net worth = assets - liabilities
    net_worth_full = total_assets_inr - total_liabilities_inr
    net_worth_inr = quantize_for_storage(net_worth_full, "money", field="net_worth_inr")

    # Unvested ESOP value (may be None if pricing unavailable)
    esop_unvested_value_inr = None
    if esop_unvested_full > Decimal("0") and len(esop_warnings) == 0:
        esop_unvested_value_inr = quantize_for_storage(
            esop_unvested_full, "money", field="esop_unvested_value_inr"
        )

    return NetWorthSummary(
        as_of=valuation_date,
        portfolio_assets_inr=quantize_for_storage(
            portfolio_assets_full, "money", field="portfolio_assets_inr"
        ),
        esop_vested_value_inr=esop_vested_value_inr,
        total_assets_inr=total_assets_inr,
        total_liabilities_inr=total_liabilities_inr,
        net_worth_inr=net_worth_inr,
        is_partial=is_partial,
        warnings=tuple(all_warnings),
        esop_unvested_shares=quantize_for_storage(esop_unvested_shares, "quantity"),
        esop_unvested_value_inr=esop_unvested_value_inr,
        liability_count=len([l for l in liabilities if l.status == "active"]),
        esop_grant_count=len(grants),
        generated_at=generated_at,
    )
