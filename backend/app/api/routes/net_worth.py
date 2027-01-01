"""Net Worth API routes (Phase 6).

Endpoints:
- GET    /api/v1/net-worth   true net worth = assets - liabilities (server-computed)
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.decimals import Decimal as _Dec
from app.schemas.common import DecimalStr, OptionalDecimalStr
from app.models.identity import User

router = APIRouter(
    prefix="/net-worth", tags=["net-worth"], dependencies=[Depends(enforce_csrf)]
)


class NetWorthOut(BaseModel):
    """Server-computed net worth summary. All monetary values as strings."""

    model_config = ConfigDict(extra="forbid")

    as_of: date
    total_assets_inr: DecimalStr
    portfolio_assets_inr: DecimalStr
    esop_vested_value_inr: DecimalStr
    total_liabilities_inr: DecimalStr
    net_worth_inr: DecimalStr
    is_partial: bool
    warnings: list[str]
    esop_unvested_shares: DecimalStr
    esop_unvested_value_inr: OptionalDecimalStr
    liability_count: int
    esop_grant_count: int
    generated_at: datetime


@router.get("", response_model=NetWorthOut)
def get_net_worth(
    as_of: date | None = Query(
        default=None, description="Valuation cutoff date (default: today)"
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NetWorthOut:
    """Get true net worth = assets - liabilities as of a date.

    All calculations performed server-side with exact Decimal arithmetic.
    Response fields are serialized as strings to preserve precision.
    """
    from datetime import datetime as _dt

    as_of = as_of or _dt.now(timezone.utc).date()
    generated_at = _dt.now(timezone.utc)

    # Try to use financial engineer's service; fall back to inline computation
    try:
        from app.services.net_worth import NetWorthSummary, compute_net_worth
        from app.core.config import get_settings

        settings = get_settings()
        net_worth: NetWorthSummary = compute_net_worth(db, settings, user, as_of=as_of)

        return NetWorthOut(
            as_of=net_worth.as_of,
            total_assets_inr=net_worth.total_assets_inr,
            portfolio_assets_inr=net_worth.portfolio_assets_inr,
            esop_vested_value_inr=net_worth.esop_vested_value_inr,
            total_liabilities_inr=net_worth.total_liabilities_inr,
            net_worth_inr=net_worth.net_worth_inr,
            is_partial=net_worth.is_partial,
            warnings=net_worth.warnings,
            esop_unvested_shares=net_worth.esop_unvested_shares,
            esop_unvested_value_inr=net_worth.esop_unvested_value_inr,
            liability_count=net_worth.liability_count,
            esop_grant_count=net_worth.esop_grant_count,
            generated_at=generated_at,
        )

    except (ImportError, SyntaxError):
        # Inline fallback computation
        warnings = ["Net worth service not available; using inline computation"]

        # Get portfolio assets
        from app.services.valuation import compute_valuation
        from app.core.config import get_settings

        settings = get_settings()
        valuation = compute_valuation(db, settings, user, valuation_date=as_of)

        portfolio_assets_inr = (
            _Dec(str(valuation.total_inr)) if valuation.total_inr else ZERO
        )

        # Get ESOP vested value
        from app.models.esop import EsopGrant
        from app.models.market import MarketInstrument, Price, FxRate

        grants = list(
            db.scalars(select(EsopGrant).where(EsopGrant.user_id == user.id)).all()
        )

        esop_vested_value_inr = ZERO
        esop_unvested_shares = ZERO
        esop_unvested_value_inr = ZERO
        esop_grant_count = len(grants)

        for g in grants:
            vested = _Dec(str(g.vested_shares))
            unvested = _Dec(str(g.total_shares)) - vested
            esop_unvested_shares += unvested

            if vested > ZERO:
                instrument = db.scalar(
                    select(MarketInstrument).where(
                        MarketInstrument.symbol == g.symbol,
                        MarketInstrument.market == "US",
                    )
                )
                if instrument:
                    price_row = db.scalar(
                        select(Price)
                        .where(
                            Price.instrument_id == instrument.id,
                            Price.price_date <= as_of,
                        )
                        .order_by(Price.price_date.desc())
                    )
                    if price_row and price_row.close_price:
                        price_usd = price_row.close_price
                        fx_row = db.scalar(
                            select(FxRate)
                            .where(
                                FxRate.base_currency == "USD",
                                FxRate.quote_currency == "INR",
                                FxRate.as_of <= as_of,
                            )
                            .order_by(FxRate.as_of.desc())
                        )
                        if fx_row and fx_row.rate:
                            vested_value = vested * price_usd * fx_row.rate
                            esop_vested_value_inr += vested_value
                            unvested_value = unvested * price_usd * fx_row.rate
                            esop_unvested_value_inr += unvested_value

        # Get liabilities
        from app.models.liabilities import Liability

        liabs = list(
            db.scalars(
                select(Liability).where(
                    Liability.user_id == user.id,
                    Liability.status == "active",
                )
            ).all()
        )

        total_liabilities_inr = ZERO
        liability_count = 0

        for l in liabs:
            liability_currency = l.currency or "INR"
            principal = _Dec(str(l.principal_outstanding))

            if liability_currency != "INR":
                fx_rate = db.scalar(
                    select(FxRate.rate)
                    .where(
                        FxRate.base_currency == liability_currency,
                        FxRate.quote_currency == "INR",
                        FxRate.as_of <= as_of,
                    )
                    .order_by(FxRate.as_of.desc())
                )
                if fx_rate is None:
                    warnings.append(
                        f"No FX rate for {liability_currency}/INR on or before {as_of}; "
                        f"liability '{l.label}' excluded from INR totals"
                    )
                    continue
                principal = principal * fx_rate

            total_liabilities_inr += principal
            liability_count += 1

        total_assets_inr = portfolio_assets_inr + esop_vested_value_inr
        net_worth_inr = total_assets_inr - total_liabilities_inr

        return NetWorthOut(
            as_of=as_of,
            total_assets_inr=total_assets_inr,
            portfolio_assets_inr=portfolio_assets_inr,
            esop_vested_value_inr=esop_vested_value_inr,
            total_liabilities_inr=total_liabilities_inr,
            net_worth_inr=net_worth_inr,
            is_partial=bool(warnings),
            warnings=warnings,
            esop_unvested_shares=esop_unvested_shares,
            esop_unvested_value_inr=esop_unvested_value_inr
            if esop_unvested_value_inr > ZERO
            else None,
            liability_count=liability_count,
            esop_grant_count=esop_grant_count,
            generated_at=generated_at,
        )
