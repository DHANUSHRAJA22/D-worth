"""Phase 5 tax rules API routes.

All endpoints are user-authenticated. Tax rule management (create/update) is
exposed so an operator can seed/maintain versioned rules; rule values are never
fabricated by the application. Every tax computation result is labelled as an
estimate and carries a disclaimer.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.errors import AppError
from app.models.identity import User
from app.models.tax_rules import TaxRuleVersion
from app.schemas.tax import (
    CapitalGainsTaxRequest,
    CapitalGainsTaxResponse,
    DividendTaxRequest,
    DividendTaxResponse,
    StcgLtcgRequest,
    StcgLtcgResponse,
    TaxReportRequest,
    TaxReportResponse,
    TaxRuleCreate,
    TaxRuleUpdate,
    TaxRuleVersionOut,
    TaxLineItemOut,
)
from app.services.tax import (
    compute_capital_gains_tax,
    compute_dividend_tax,
    compute_stcg_ltcg,
    compute_tax_report,
)

router = APIRouter(prefix="/tax", tags=["tax"], dependencies=[Depends(enforce_csrf)])


def _rule_out(rule: TaxRuleVersion) -> TaxRuleVersionOut:
    return TaxRuleVersionOut(
        id=str(rule.id),
        financial_year=rule.financial_year,
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
        asset_class=rule.asset_class,
        rule_type=rule.rule_type,
        rule_value=rule.rule_value,
        rule_type_enum=rule.rule_type_enum,
        is_active=rule.is_active,
        created_at=rule.created_at.isoformat(),
    )


@router.get(
    "/rules", response_model=list[TaxRuleVersionOut], status_code=status.HTTP_200_OK
)
def list_tax_rules(
    financial_year: str | None = Query(default=None),
    asset_class: str | None = Query(default=None),
    rule_type: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TaxRuleVersionOut]:
    from sqlalchemy import select

    stmt = select(TaxRuleVersion)
    if financial_year is not None:
        stmt = stmt.where(TaxRuleVersion.financial_year == financial_year)
    if asset_class is not None:
        stmt = stmt.where(TaxRuleVersion.asset_class == asset_class)
    if rule_type is not None:
        stmt = stmt.where(TaxRuleVersion.rule_type == rule_type)
    if is_active is not None:
        stmt = stmt.where(TaxRuleVersion.is_active.is_(is_active))
    stmt = stmt.order_by(
        TaxRuleVersion.financial_year,
        TaxRuleVersion.asset_class,
        TaxRuleVersion.rule_type,
        TaxRuleVersion.created_at.desc(),
    )
    rules = list(db.scalars(stmt).all())
    return [_rule_out(r) for r in rules]


@router.post(
    "/rules",
    response_model=TaxRuleVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_tax_rule(
    payload: TaxRuleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TaxRuleVersionOut:
    rule = TaxRuleVersion(
        financial_year=payload.financial_year,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        asset_class=payload.asset_class,
        rule_type=payload.rule_type,
        rule_value=payload.rule_value,
        rule_type_enum=payload.rule_type_enum,
        is_active=True,
    )
    db.add(rule)
    db.flush()
    db.commit()
    db.refresh(rule)
    return _rule_out(rule)


@router.patch(
    "/rules/{rule_id}",
    response_model=TaxRuleVersionOut,
)
def update_tax_rule(
    rule_id: UUID,
    payload: TaxRuleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TaxRuleVersionOut:
    rule = db.get(TaxRuleVersion, rule_id)
    if rule is None:
        raise AppError(404, "not_found", "Tax rule not found")
    update_data = payload.model_dump(exclude_unset=True)
    if "rule_value" in update_data and update_data["rule_value"] is not None:
        if update_data["rule_value"] < 0:
            raise AppError(422, "validation_error", "rule_value must be >= 0")
    for field, value in update_data.items():
        setattr(rule, field, value)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_out(rule)


@router.post(
    "/classify", response_model=StcgLtcgResponse, status_code=status.HTTP_200_OK
)
def classify_gain(
    payload: StcgLtcgRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StcgLtcgResponse:
    """Classify a gain as STCG or LTCG for an asset class and financial year."""
    result = compute_stcg_ltcg(
        payload.gain_amount,
        payload.asset_class,
        payload.holding_period_days,
        payload.financial_year,
        db,
    )
    return StcgLtcgResponse(
        financial_year=payload.financial_year,
        asset_class=payload.asset_class,
        holding_period_days=payload.holding_period_days,
        threshold_days=result.threshold_days,
        classification=result.classification,
        gain_amount=payload.gain_amount,
        is_estimate=True,
    )


@router.post(
    "/capital-gains",
    response_model=CapitalGainsTaxResponse,
    status_code=status.HTTP_200_OK,
)
def capital_gains_tax(
    payload: CapitalGainsTaxRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CapitalGainsTaxResponse:
    """Compute capital-gains tax payable on a gain (estimate)."""
    result = compute_capital_gains_tax(
        payload.gain_amount,
        payload.asset_class,
        payload.holding_period_days,
        payload.financial_year,
        db,
    )
    return CapitalGainsTaxResponse(
        financial_year=payload.financial_year,
        asset_class=payload.asset_class,
        holding_period_days=payload.holding_period_days,
        classification=result.classification,
        threshold_days=result.threshold_days,
        taxable_gain=result.taxable_gain,
        rate=result.rate,
        tax_before_cess=result.tax_before_cess,
        surcharge=result.surcharge,
        cess=result.cess,
        tax_payable=result.tax_payable,
        is_estimate=True,
        disclaimer=(
            "Estimate only — not professional tax advice. Confirm rates against "
            "the applicable Finance Act."
        ),
    )


@router.post(
    "/dividend",
    response_model=DividendTaxResponse,
    status_code=status.HTTP_200_OK,
)
def dividend_tax(
    payload: DividendTaxRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DividendTaxResponse:
    """Compute dividend tax payable (estimate)."""
    result = compute_dividend_tax(payload.dividend_amount, payload.financial_year, db)
    return DividendTaxResponse(
        financial_year=payload.financial_year,
        dividend_amount=result.dividend_amount,
        rate=result.rate,
        tax_payable=result.tax_payable,
        is_estimate=True,
        disclaimer=(
            "Estimate only — not professional tax advice. Dividends are otherwise "
            "taxed at slab rates."
        ),
    )


@router.post(
    "/report",
    response_model=TaxReportResponse,
    status_code=status.HTTP_200_OK,
)
def tax_report(
    payload: TaxReportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TaxReportResponse:
    """Full capital-gains tax report for posted transactions in a date range."""
    from sqlalchemy import select as _select

    from app.models.ledger import Transaction as _Transaction
    from app.models.portfolio import Account, Instrument

    stmt = _select(_Transaction).where(
        _Transaction.user_id == user.id,
        _Transaction.status == "posted",
        _Transaction.trade_date >= payload.from_date,
        _Transaction.trade_date <= payload.to_date,
    )
    if payload.portfolio_id is not None:
        stmt = stmt.join(_Transaction.account).where(
            Account.portfolio_id == payload.portfolio_id
        )
    txns = list(db.scalars(stmt.order_by(_Transaction.trade_date)).all())

    inst_ids = {t.instrument_id for t in txns if t.instrument_id}
    inst_map = {}
    if inst_ids:
        rows = db.execute(
            select(Instrument.id, Instrument.asset_class).where(
                Instrument.id.in_(list(inst_ids))
            )
        ).all()
        inst_map = {r[0]: r[1] for r in rows}
    for t in txns:
        t.asset_class = inst_map.get(t.instrument_id)

    report = compute_tax_report(
        txns,
        from_date=payload.from_date,
        to_date=payload.to_date,
        financial_year=payload.financial_year,
        db=db,
    )

    line_items = [
        TaxLineItemOut(
            trade_date=li["sell_date"],
            instrument_id=None,
            symbol=None,
            asset_class=li.get("asset_class"),
            transaction_type=li.get("classification", "stcg"),
            gain_amount=li["gain_amount"],
            holding_period_days=li.get("holding_period_days"),
            classification=li.get("classification"),
            tax_payable=li["tax_payable"],
        )
        for li in report["line_items"]
    ]
    return TaxReportResponse(
        financial_year=report["financial_year"],
        from_date=report["from_date"],
        to_date=report["to_date"],
        total_stcg_gain=report["total_stcg_gain"],
        total_ltcg_gain=report["total_ltcg_gain"],
        total_dividend=report["total_dividend"],
        total_stcg_tax=report["total_stcg_tax"],
        total_ltcg_tax=report["total_ltcg_tax"],
        total_dividend_tax=report["total_dividend_tax"],
        total_tax_payable=report["total_tax_payable"],
        line_items=line_items,
        is_estimate=report["is_estimate"],
        disclaimer=report["disclaimer"],
    )


__all__ = ["router"]
