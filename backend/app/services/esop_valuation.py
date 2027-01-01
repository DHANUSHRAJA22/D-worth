"""ESOP grant valuation service (Phase 6).

Computes the INR value of vested RSU and stock option grants using stored
price/FX data. Unvested shares are reported separately and NEVER added to
the vested value that feeds Net Worth.

All arithmetic uses exact Decimal; no floats. Missing price or FX yields
None monetary fields with explicit warnings -- share totals are still returned.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Sequence

from app.core.decimals import (
    PrecisionError,
    ensure_decimal,
    quantize_for_storage,
)


@dataclass(frozen=True)
class EsopValuation:
    """Valuation result for a collection of ESOP grants for one symbol/company."""

    symbol: str | None
    company_name: str | None
    price_usd: Decimal | None
    price_inr: Decimal | None
    usd_inr_fx: Decimal | None
    total_shares: Decimal
    vested_shares: Decimal
    unvested_shares: Decimal
    vested_value_inr: Decimal | None
    unvested_value_inr: Decimal | None
    estimated_gain_inr: Decimal | None
    warnings: tuple[str, ...]


def _ensure_non_negative(value: Decimal, field: str) -> None:
    if value < 0:
        raise ValueError(f"{field} must be non-negative")


def _extract_decimal(grant: Any, attr: str) -> Decimal | None:
    """Extract a Decimal attribute from grant-like object or dict."""
    if hasattr(grant, attr):
        val = getattr(grant, attr)
        return ensure_decimal(val) if val is not None else None
    if isinstance(grant, dict):
        val = grant.get(attr)
        return ensure_decimal(val) if val is not None else None
    raise ValueError(f"Grant object missing {attr}")


def _extract_str(grant: Any, attr: str) -> str | None:
    """Extract a string attribute from grant-like object or dict."""
    if hasattr(grant, attr):
        val = getattr(grant, attr)
        return str(val) if val is not None else None
    if isinstance(grant, dict):
        val = grant.get(attr)
        return str(val) if val is not None else None
    return None


def _grant_type(grant: Any) -> str:
    """Extract grant_type from a grant-like object."""
    if hasattr(grant, "grant_type"):
        return str(grant.grant_type).lower()
    if isinstance(grant, dict):
        return str(grant["grant_type"]).lower()
    raise ValueError("Grant object missing grant_type")


def value_esop_grants(
    grants: Sequence[Any],
    price_usd: Decimal | int | str | None,
    usd_inr_fx: Decimal | int | str | None,
    *,
    symbol: str | None = None,
    company_name: str | None = None,
) -> EsopValuation:
    """Value a collection of ESOP grants (RSUs and/or options) for one symbol.

    Args:
        grants: Iterable of grant-like objects/dicts with fields:
            - grant_type: "rsu" or "option"
            - total_shares: Decimal
            - vested_shares: Decimal
            - exercise_price_usd: Decimal | None (required for options)
        price_usd: Current market price per share in USD. If None, monetary
            values are None and a warning is emitted.
        usd_inr_fx: USD/INR exchange rate (1 USD = fx INR). If None (or price
            is None), monetary values are None and a warning is emitted.
        symbol: Override symbol (defaults to first grant's symbol).
        company_name: Override company name (defaults to first grant's company_name).

    Returns:
        EsopValuation with aggregated share counts and INR valuations.

    Rules:
        - RSU vested value = vested_shares * price_usd * usd_inr_fx
        - Option vested intrinsic value = vested_shares * max(price_usd - strike, 0) * usd_inr_fx
        - Unvested value is computed separately (same formulas) but NEVER added to
          vested_value_inr: Unvested value is reported in unvested_value_inr only.
        - estimated_gain_inr = sum of vested gains across grants:
            RSU: vested_shares * price_usd * fx
            Option: vested_shares * max(price_usd - strike, 0) * fx
        - price_inr: = price_usd * usd_inr_fx when both available.
        - Invalid grants (option missing strike, vested > total) are skipped with
          a warning; computation continues for valid grants.
        - All monetary values quantized to money scale (4 dp) using ROUND_HALF_UP
          at the presentation boundary.
    """
    # Validate and normalize inputs
    price_usd_dec = ensure_decimal(price_usd) if price_usd is not None else None
    usd_inr_fx_dec = ensure_decimal(usd_inr_fx) if usd_inr_fx is not None else None

    if price_usd_dec is not None:
        _ensure_non_negative(price_usd_dec, "price_usd")
        if not price_usd_dec.is_finite():
            raise ValueError("price_usd must be finite")
    if usd_inr_fx_dec is not None:
        _ensure_non_negative(usd_inr_fx_dec, "usd_inr_fx")
        if not usd_inr_fx_dec.is_finite():
            raise ValueError("usd_inr_fx must be finite")

    # Determine symbol and company_name from grants if not provided
    resolved_symbol = symbol
    resolved_company_name = company_name

    if not grants:
        return EsopValuation(
            symbol=resolved_symbol,
            company_name=resolved_company_name,
            price_usd=quantize_for_storage(price_usd_dec, "price")
            if price_usd_dec
            else None,
            price_inr=None,
            usd_inr_fx=quantize_for_storage(usd_inr_fx_dec, "fx")
            if usd_inr_fx_dec
            else None,
            total_shares=Decimal("0"),
            vested_shares=Decimal("0"),
            unvested_shares=Decimal("0"),
            vested_value_inr=None,
            unvested_value_inr=None,
            estimated_gain_inr=None,
            warnings=("No grants provided",),
        )

    first_grant = grants[0]
    if resolved_symbol is None:
        resolved_symbol = _extract_str(first_grant, "symbol")
    if resolved_company_name is None:
        resolved_company_name = _extract_str(first_grant, "company_name")

    # Accumulators (full precision until final quantization)
    total_shares_acc = Decimal("0")
    vested_shares_acc = Decimal("0")
    unvested_shares_acc = Decimal("0")
    vested_value_full = Decimal("0")
    unvested_value_full = Decimal("0")
    estimated_gain_full = Decimal("0")
    warnings_list: list[str] = []

    # Check for missing price/FX
    has_price = price_usd_dec is not None
    has_fx = usd_inr_fx_dec is not None
    can_value = has_price and has_fx

    if not has_price:
        warnings_list.append(
            "Market price (USD) not available; monetary values omitted"
        )
    if not has_fx:
        warnings_list.append("USD/INR FX rate not available; monetary values omitted")

    for idx, grant in enumerate(grants):
        try:
            g_type = _grant_type(grant)
            g_total = _extract_decimal(grant, "total_shares")
            g_vested = _extract_decimal(grant, "vested_shares")
            g_strike = _extract_decimal(grant, "exercise_price_usd")

            if g_total is None or g_vested is None:
                warnings_list.append(
                    f"Grant {idx}: missing total_shares or vested_shares; skipping"
                )
                continue

            _ensure_non_negative(g_total, f"grant[{idx}].total_shares")
            _ensure_non_negative(g_vested, f"grant[{idx}].vested_shares")

            if not g_total.is_finite() or not g_vested.is_finite():
                warnings_list.append(f"Grant {idx}: non-finite shares; skipping")
                continue

            if g_total <= Decimal("0"):
                warnings_list.append(
                    f"Grant {idx}: non-positive total_shares; skipping"
                )
                continue

            if g_vested > g_total:
                warnings_list.append(
                    f"Grant {idx} ({g_type}): vested_shares ({g_vested}) > "
                    f"total_shares ({g_total}); skipping"
                )
                continue

            if g_type == "option" and g_strike is None:
                warnings_list.append(
                    f"Grant {idx}: option grant missing exercise_price_usd; skipping"
                )
                continue

            if g_type not in ("rsu", "option"):
                warnings_list.append(
                    f"Grant {idx}: unknown grant_type '{g_type}'; skipping"
                )
                continue

            if g_strike is not None:
                _ensure_non_negative(g_strike, f"grant[{idx}].exercise_price_usd")
                if not g_strike.is_finite():
                    warnings_list.append(
                        f"Grant {idx}: non-finite exercise_price_usd; skipping"
                    )
                    continue

            g_unvested = g_total - g_vested

            total_shares_acc += g_total
            vested_shares_acc += g_vested
            unvested_shares_acc += g_unvested

            if not can_value:
                continue

            # Both price and FX available - compute values
            fx = usd_inr_fx_dec
            price = price_usd_dec

            if g_type == "rsu":
                # RSU: full value of vested shares
                vested_gain = g_vested * price * fx
                unvested_value = g_unvested * price * fx
                vested_value_full += vested_gain
                unvested_value_full += unvested_value
                estimated_gain_full += vested_gain
            else:  # option
                # Option: intrinsic value only
                strike = g_strike if g_strike is not None else Decimal("0")
                intrinsic_per_share = max(price - strike, Decimal("0"))
                vested_gain = g_vested * intrinsic_per_share * fx
                unvested_value = g_unvested * intrinsic_per_share * fx
                vested_value_full += vested_gain
                unvested_value_full += unvested_value
                estimated_gain_full += vested_gain

        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            warnings_list.append(f"Grant {idx}: invalid data ({exc}); skipping")
            continue

    # Quantize monetary outputs at money scale (4 dp) for presentation
    def _q_money(val: Decimal | None) -> Decimal | None:
        if val is None:
            return None
        try:
            return quantize_for_storage(val, "money")
        except PrecisionError:
            return None

    def _q_price(val: Decimal | None) -> Decimal | None:
        if val is None:
            return None
        try:
            return quantize_for_storage(val, "price")
        except PrecisionError:
            return None

    def _q_fx(val: Decimal | None) -> Decimal | None:
        if val is None:
            return None
        try:
            return quantize_for_storage(val, "fx")
        except PrecisionError:
            return None

    def _q_quantity(val: Decimal) -> Decimal:
        try:
            return quantize_for_storage(val, "quantity")
        except PrecisionError:
            return val

    price_inr_val = _q_price(price_usd_dec * usd_inr_fx_dec) if can_value else None

    return EsopValuation(
        symbol=resolved_symbol,
        company_name=resolved_company_name,
        price_usd=_q_price(price_usd_dec),
        price_inr=price_inr_val,
        usd_inr_fx=_q_fx(usd_inr_fx_dec),
        total_shares=_q_quantity(total_shares_acc),
        vested_shares=_q_quantity(vested_shares_acc),
        unvested_shares=_q_quantity(unvested_shares_acc),
        vested_value_inr=_q_money(vested_value_full) if can_value else None,
        unvested_value_inr=_q_money(unvested_value_full) if can_value else None,
        estimated_gain_inr=_q_money(estimated_gain_full) if can_value else None,
        warnings=tuple(warnings_list),
    )
