"""Phase 5 tax calculation engine (India financial-year capital gains).

All arithmetic is exact :class:`decimal.Decimal` — zero float, zero built-in
``round()``. Results are maintained at full working precision; callers quantize
once at the presentation boundary using ROUND_HALF_UP.

Every result is labelled as an **estimate** and carries a disclaimer: these
calculations are not professional tax advice. Tax rules are versioned by
financial year and loaded from the ``tax_rule_versions`` table; historical
gains are never taxed under current rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.decimals import ensure_decimal
from app.core.errors import AppError
from app.models.tax_rules import ASSET_CLASS_ALL, TaxRuleVersion

ZERO = Decimal("0")
HUNDRED = Decimal("100")

# Disclaimer shown on every tax output.
TAX_DISCLAIMER = (
    "Estimate only — not professional tax advice. Rates are indicative planning "
    "figures loaded from versioned financial-year rules; confirm against the "
    "applicable Finance Act and consult a qualified tax advisor before filing."
)


@dataclass(frozen=True)
class StcgLtcgResult:
    classification: str  # "stcg" | "ltcg" | "unclassified"
    threshold_days: int | None
    holding_period_days: int


@dataclass(frozen=True)
class CapitalGainsTaxResult:
    classification: str  # "stcg" | "ltcg"
    threshold_days: int | None
    taxable_gain: Decimal
    rate: Decimal
    tax_before_cess: Decimal
    surcharge: Decimal
    cess: Decimal
    tax_payable: Decimal


@dataclass(frozen=True)
class DividendTaxResult:
    dividend_amount: Decimal
    rate: Decimal
    tax_payable: Decimal


@dataclass(frozen=True)
class TaxLot:
    """One FIFO-matched sell lot used for tax classification."""

    sell_date: date
    buy_date: date | None
    gain: Decimal
    holding_period_days: int | None
    quantity: Decimal
    asset_class: str = "other"


def _get_rule(
    db: Session,
    financial_year: str,
    asset_class: str,
    rule_type: str,
) -> Decimal | None:
    """Load a rule value for (financial_year, asset_class, rule_type).

    Falls back to asset_class ``all`` (cross-asset rules such as cess) when no
    asset-class-specific rule exists. Returns None when no active rule is
    configured — callers must not fabricate a rate.
    """
    candidates: list[tuple[str, str]] = []
    if asset_class != ASSET_CLASS_ALL:
        candidates.append((asset_class, asset_class))
    candidates.append((ASSET_CLASS_ALL, ASSET_CLASS_ALL))
    seen = set()
    for ac, _label in candidates:
        if ac in seen:
            continue
        seen.add(ac)
        stmt = (
            select(TaxRuleVersion)
            .where(
                TaxRuleVersion.financial_year == financial_year,
                TaxRuleVersion.asset_class == ac,
                TaxRuleVersion.rule_type == rule_type,
                TaxRuleVersion.is_active.is_(True),
            )
            .order_by(
                TaxRuleVersion.effective_from.desc(),
                TaxRuleVersion.created_at.desc(),
            )
        )
        rule = db.scalar(stmt)
        if rule is not None:
            return ensure_decimal(rule.rule_value)
    return None


def _require_rule(
    db: Session,
    financial_year: str,
    asset_class: str,
    rule_type: str,
    context: str,
) -> Decimal:
    value = _get_rule(db, financial_year, asset_class, rule_type)
    if value is None:
        raise AppError(
            422,
            "tax_rule_not_configured",
            f"No active {rule_type} rule configured for asset_class "
            f"{asset_class!r} in financial year {financial_year}; {context} "
            "cannot be computed without a configured rate.",
        )
    return value


def compute_stcg_ltcg(
    gain_amount: Decimal | int | str,
    asset_class: str,
    holding_period_days: int,
    financial_year: str,
    db: Session,
) -> StcgLtcgResult:
    """Classify a gain as STCG or LTCG for an asset class and financial year.

    Uses the STCG/LTCG threshold (in days) configured for the asset class and
    financial year. Gains held for fewer days than the threshold are STCG;
    otherwise LTCG. When no threshold rule is configured the gain is
    ``unclassified`` and tax cannot be computed.
    """
    gain_amount = ensure_decimal(gain_amount)
    if holding_period_days < 0:
        raise AppError(422, "validation_error", "holding_period_days must be >= 0")
    threshold = _get_rule(db, financial_year, asset_class, "stcg_ltcg_threshold")
    if threshold is None:
        return StcgLtcgResult(
            classification="unclassified",
            threshold_days=None,
            holding_period_days=holding_period_days,
        )
    threshold_days = int(threshold)
    classification = "stcg" if holding_period_days < threshold_days else "ltcg"
    return StcgLtcgResult(
        classification=classification,
        threshold_days=threshold_days,
        holding_period_days=holding_period_days,
    )


def compute_capital_gains_tax(
    gain_amount: Decimal | int | str,
    asset_class: str,
    holding_period_days: int,
    financial_year: str,
    db: Session,
) -> CapitalGainsTaxResult:
    """Compute capital-gains tax payable on a gain.

    STCG: ``tax = gain * stcg_rate``.
    LTCG: ``taxable_gain = max(gain - ltcg_exemption, 0)``; ``tax =
    taxable_gain * ltcg_rate``.

    Surcharge and cess (cross-asset ``all`` rules, when configured) are then
    applied:
    ``surcharge = tax * surcharge_rate``; ``cess = (tax + surcharge) *
    cess_rate``; ``tax_payable = tax + surcharge + cess``.
    """
    gain_amount = ensure_decimal(gain_amount)
    if gain_amount < ZERO:
        raise AppError(422, "validation_error", "gain_amount must be >= 0")
    if holding_period_days < 0:
        raise AppError(422, "validation_error", "holding_period_days must be >= 0")

    classification = compute_stcg_ltcg(
        gain_amount, asset_class, holding_period_days, financial_year, db
    )
    if classification.classification == "unclassified":
        raise AppError(
            422,
            "tax_rule_not_configured",
            f"No STCG/LTCG threshold rule configured for asset_class "
            f"{asset_class!r} in financial year {financial_year}; cannot "
            "classify the gain.",
        )

    threshold_days = classification.threshold_days
    is_stcg = classification.classification == "stcg"

    if is_stcg:
        rate = _require_rule(db, financial_year, asset_class, "stcg_rate", "STCG tax")
        taxable_gain = gain_amount
    else:
        rate = _require_rule(db, financial_year, asset_class, "ltcg_rate", "LTCG tax")
        exemption = _get_rule(db, financial_year, asset_class, "ltcg_exemption") or ZERO
        taxable_gain = max(gain_amount - exemption, ZERO)

    tax_before_cess = taxable_gain * rate

    # Cross-asset surcharge and cess (asset_class "all"), when configured.
    surcharge_rate = (
        _get_rule(db, financial_year, ASSET_CLASS_ALL, "surcharge_rate") or ZERO
    )
    cess_rate = _get_rule(db, financial_year, ASSET_CLASS_ALL, "cess_rate") or ZERO
    surcharge = tax_before_cess * surcharge_rate
    cess = (tax_before_cess + surcharge) * cess_rate
    tax_payable = tax_before_cess + surcharge + cess

    return CapitalGainsTaxResult(
        classification="stcg" if is_stcg else "ltcg",
        threshold_days=threshold_days,
        taxable_gain=taxable_gain,
        rate=rate,
        tax_before_cess=tax_before_cess,
        surcharge=surcharge,
        cess=cess,
        tax_payable=tax_payable,
    )


def compute_dividend_tax(
    dividend_amount: Decimal | int | str,
    financial_year: str,
    db: Session,
) -> DividendTaxResult:
    """Compute dividend tax payable.

    Applies the cross-asset ``dividend_tax_rate`` rule (asset_class "all").
    When no rate is configured (rate 0 or absent), dividend tax is zero —
    dividends are otherwise taxed at slab rates which are not represented as a
    flat rule.
    """
    dividend_amount = ensure_decimal(dividend_amount)
    if dividend_amount < ZERO:
        raise AppError(422, "validation_error", "dividend_amount must be >= 0")
    rate = _get_rule(db, financial_year, ASSET_CLASS_ALL, "dividend_tax_rate") or ZERO
    tax_payable = dividend_amount * rate
    return DividendTaxResult(
        dividend_amount=dividend_amount,
        rate=rate,
        tax_payable=tax_payable,
    )


# ---------------------------------------------------------------------------
# Tax lot matching (FIFO) used by compute_tax_report
# ---------------------------------------------------------------------------


def _attr(obj: object, name: str, default=None):
    return getattr(obj, name, default)


def match_tax_lots(transactions: Iterable[object]) -> list[TaxLot]:
    """Match sells to buy lots FIFO per instrument, yielding tax lots.

    Each transaction object is expected to expose (via attributes):
    ``instrument_id``, ``transaction_type``, ``trade_date``, ``quantity``,
    ``unit_price``, ``gross_amount``, ``fees_amount``, ``taxes_amount``,
    ``net_amount``.

    For each sell, buy lots are consumed in FIFO order. Each consumed portion
    yields a TaxLot with the gain and holding period (sell date minus the
    matched buy lot's date). Bonus units create zero-cost lots. Sells without
    matching buy lots are treated as zero-cost (entire proceeds are gain).
    """
    by_instrument: dict[object, list[object]] = {}
    for txn in transactions:
        inst = _attr(txn, "instrument_id")
        by_instrument.setdefault(inst, []).append(txn)

    lots: list[TaxLot] = []
    for inst, txns in by_instrument.items():
        ordered = sorted(
            txns,
            key=lambda t: (getattr(t, "trade_date", date.min), 0),
        )
        # Buy lots: [remaining_qty, total_cost, buy_date]
        buy_lots: list[list[object]] = []
        for txn in ordered:
            ttype = str(_attr(txn, "transaction_type", ""))
            trade_date = _attr(txn, "trade_date")
            quantity = _attr(txn, "quantity", ZERO) or ZERO
            unit_price = _attr(txn, "unit_price", ZERO) or ZERO
            gross = _attr(txn, "gross_amount", None)
            if gross is None:
                gross = quantity * unit_price
            gross = gross or ZERO
            fees = _attr(txn, "fees_amount", ZERO) or ZERO
            taxes = _attr(txn, "taxes_amount", ZERO) or ZERO
            net = _attr(txn, "net_amount", None)

            if ttype in ("buy", "transfer_in", "bonus"):
                if quantity > ZERO:
                    cost = gross + fees + taxes if ttype != "bonus" else ZERO
                    buy_lots.append([quantity, cost, trade_date])
            elif ttype in ("sell", "transfer_out"):
                if quantity <= ZERO:
                    continue
                net_proceeds = net if net is not None else gross - fees - taxes
                sell_price_per_unit = (
                    net_proceeds / quantity if quantity > ZERO else ZERO
                )
                lot_asset_class = _attr(txn, "asset_class", "other") or "other"
                remaining_to_sell = quantity
                while remaining_to_sell > ZERO and buy_lots:
                    lot = buy_lots[0]
                    lot_qty, lot_cost, lot_date = lot
                    portion_qty = min(remaining_to_sell, lot_qty)
                    if lot_qty > ZERO:
                        portion_cost = lot_cost * (portion_qty / lot_qty)
                    else:
                        portion_cost = ZERO
                    portion_proceeds = portion_qty * sell_price_per_unit
                    gain = portion_proceeds - portion_cost
                    holding_days = None
                    if trade_date is not None and lot_date is not None:
                        holding_days = (trade_date - lot_date).days
                    lots.append(
                        TaxLot(
                            sell_date=trade_date,
                            buy_date=lot_date,
                            gain=max(gain, ZERO),
                            holding_period_days=holding_days,
                            quantity=portion_qty,
                            asset_class=lot_asset_class,
                        )
                    )
                    if lot_qty <= remaining_to_sell:
                        remaining_to_sell -= lot_qty
                        buy_lots.pop(0)
                    else:
                        lot[0] = lot_qty - portion_qty
                        lot[1] = lot_cost - portion_cost
                        remaining_to_sell = ZERO
                # Unmatched sells: treat entire proceeds as gain at zero cost.
                if remaining_to_sell > ZERO:
                    unmatched_proceeds = remaining_to_sell * sell_price_per_unit
                    lots.append(
                        TaxLot(
                            sell_date=trade_date,
                            buy_date=None,
                            gain=unmatched_proceeds,
                            holding_period_days=None,
                            quantity=remaining_to_sell,
                            asset_class=lot_asset_class,
                        )
                    )
            # dividend, interest, fee, tax, split, etc.: no lot impact
    return lots


def compute_tax_report(
    transactions: Sequence[object],
    *,
    from_date: date,
    to_date: date,
    financial_year: str,
    db: Session,
) -> dict:
    """Build a full capital-gains tax report for dated transactions.

    Args:
        transactions: Transaction-like objects (see :func:`match_tax_lots`).
            Only transactions with ``trade_date`` within
            ``[from_date, to_date]`` are included.
        from_date: Inclusive start date.
        to_date: Inclusive end date.
        financial_year: India financial year whose rules apply.
        db: Session used to load versioned tax rules.

    Returns:
        A dict with aggregated STCG/LTCG/dividend figures, total tax payable,
        per-line items, and an estimate disclaimer. All amounts are exact
        Decimal at full precision.
    """
    if from_date > to_date:
        raise AppError(
            422, "validation_error", "from_date must be on or before to_date"
        )

    lot_txns: list[object] = []
    dividend_txns: list[object] = []
    for txn in transactions:
        trade_date = _attr(txn, "trade_date")
        if trade_date is None:
            continue
        if not (from_date <= trade_date <= to_date):
            continue
        ttype = str(_attr(txn, "transaction_type", ""))
        if ttype in ("buy", "sell", "transfer_in", "transfer_out", "bonus"):
            lot_txns.append(txn)
        elif ttype in ("dividend", "interest"):
            dividend_txns.append(txn)

    tax_lots = match_tax_lots(lot_txns)

    total_stcg_gain = ZERO
    total_ltcg_gain = ZERO
    total_stcg_tax = ZERO
    total_ltcg_tax = ZERO
    line_items: list[dict] = []

    for lot in tax_lots:
        asset_class = lot.asset_class
        gain = lot.gain
        holding_days = lot.holding_period_days or 0
        if gain <= ZERO:
            # Loss: no tax, track classification for reporting but no tax payable.
            classification = compute_stcg_ltcg(
                gain, asset_class, holding_days, financial_year, db
            ).classification
            line_items.append(
                {
                    "sell_date": lot.sell_date,
                    "buy_date": lot.buy_date,
                    "asset_class": asset_class,
                    "quantity": lot.quantity,
                    "gain_amount": gain,
                    "holding_period_days": holding_days,
                    "classification": classification,
                    "tax_payable": ZERO,
                }
            )
            continue

        tax_result = compute_capital_gains_tax(
            gain, asset_class, holding_days, financial_year, db
        )
        if tax_result.classification == "stcg":
            total_stcg_gain += gain
            total_stcg_tax += tax_result.tax_payable
        else:
            total_ltcg_gain += gain
            total_ltcg_tax += tax_result.tax_payable
        line_items.append(
            {
                "sell_date": lot.sell_date,
                "buy_date": lot.buy_date,
                "asset_class": asset_class,
                "quantity": lot.quantity,
                "gain_amount": gain,
                "holding_period_days": holding_days,
                "classification": tax_result.classification,
                "taxable_gain": tax_result.taxable_gain,
                "rate": tax_result.rate,
                "tax_before_cess": tax_result.tax_before_cess,
                "surcharge": tax_result.surcharge,
                "cess": tax_result.cess,
                "tax_payable": tax_result.tax_payable,
            }
        )

    total_dividend = ZERO
    total_dividend_tax = ZERO
    for txn in dividend_txns:
        trade_date = _attr(txn, "trade_date")
        gross = _attr(txn, "gross_amount", ZERO) or ZERO
        dividend_amount = gross
        total_dividend += dividend_amount
        div_result = compute_dividend_tax(dividend_amount, financial_year, db)
        total_dividend_tax += div_result.tax_payable
        line_items.append(
            {
                "sell_date": trade_date,
                "buy_date": None,
                "asset_class": _attr(txn, "asset_class", None) or "other",
                "quantity": ZERO,
                "gain_amount": dividend_amount,
                "holding_period_days": None,
                "classification": "dividend",
                "tax_payable": div_result.tax_payable,
            }
        )

    total_tax_payable = total_stcg_tax + total_ltcg_tax + total_dividend_tax
    line_items.sort(key=lambda item: item["sell_date"] or date.min)

    return {
        "financial_year": financial_year,
        "from_date": from_date,
        "to_date": to_date,
        "total_stcg_gain": total_stcg_gain,
        "total_ltcg_gain": total_ltcg_gain,
        "total_dividend": total_dividend,
        "total_stcg_tax": total_stcg_tax,
        "total_ltcg_tax": total_ltcg_tax,
        "total_dividend_tax": total_dividend_tax,
        "total_tax_payable": total_tax_payable,
        "line_items": line_items,
        "is_estimate": True,
        "disclaimer": TAX_DISCLAIMER,
    }


__all__ = [
    "compute_stcg_ltcg",
    "compute_capital_gains_tax",
    "compute_dividend_tax",
    "compute_tax_report",
    "match_tax_lots",
    "TAX_DISCLAIMER",
]
