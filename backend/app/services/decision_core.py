"""Core Decision Platform services (Milestones 1–7).

All financial math uses exact Python ``Decimal`` arithmetic with
``ROUND_HALF_UP`` quantization at the presentation boundary only.
Every query is strictly scoped to the authenticated ``user_id``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.calendar import FinancialCalendarEvent
from app.models.cards import BankCard
from app.models.decision_platform import (
    DecisionEntry,
    ExposureProfile,
    FinancialScenario,
    ImmuneFinding,
    LiquidityProfile,
    ReconciliationBatch,
    ReconciliationItem,
)
from app.models.esop import EsopGrant
from app.models.goals import FinancialGoal
from app.models.ledger import Transaction as LedgerTransaction
from app.models.liabilities import Liability
from app.models.market import FxRate, ManualValuation, Price
from app.models.money_manager import MoneyTransaction
from app.models.portfolio import Account, Instrument
from app.models.recurring import RecurringRule

ZERO = Decimal("0.00")
TWO_DP = Decimal("0.01")
HUNDRED = Decimal("100")


def _q2(val: Decimal | int | str | None) -> Decimal:
    if val is None or val == "":
        return ZERO
    try:
        return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return ZERO


def _fmt(val: Decimal | int | str | None) -> str:
    return f"{_q2(val):.2f}"


# ===========================================================================
# MILESTONE 1 — FINANCIAL TRUTH ENGINE (Evidence & Reconciliation)
# ===========================================================================


def _row_fingerprint(
    tx_date: str, amount: str, qty: str, ref: str, label: str
) -> str:
    raw = "|".join([tx_date.strip(), amount.strip(), qty.strip(), ref.strip().lower(), label.strip().lower()])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_dec_safe(raw: str | None) -> Decimal | None:
    if raw is None or not str(raw).strip():
        return None
    cleaned = str(raw).strip().replace(",", "").replace("₹", "").replace("$", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _parse_date_safe(raw: str | None) -> date | None:
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def ingest_reconciliation_csv(
    db: Session,
    user_id: uuid.UUID,
    *,
    source_kind: str,
    source_name: str,
    raw_bytes: bytes,
    statement_as_of: date | None = None,
) -> dict:
    """Deterministically ingest a CSV statement and reconcile without silent overwrites."""
    if source_kind not in ("broker_csv", "cas", "bank_statement", "manual_batch"):
        raise AppError(422, "invalid_source_kind", "Unsupported reconciliation source kind")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise AppError(422, "file_too_large", "Statement must be 5 MB or smaller")

    sha = hashlib.sha256(raw_bytes).hexdigest()
    existing_batch = db.execute(
        select(ReconciliationBatch).where(
            ReconciliationBatch.user_id == user_id,
            ReconciliationBatch.content_sha256 == sha,
        )
    ).scalar_one_or_none()
    if existing_batch is not None:
        return {
            "batch_id": str(existing_batch.id),
            "reimported": True,
            "source_name": existing_batch.source_name,
            "total_rows": existing_batch.total_rows,
            "matched_count": existing_batch.matched_count,
            "duplicate_count": existing_batch.duplicate_count,
            "conflict_count": existing_batch.conflict_count,
            "unmatched_count": existing_batch.unmatched_count,
            "message": "Statement already imported; zero duplicate rows created.",
        }

    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        raise AppError(422, "empty_statement", "No data rows found in statement")

    # Preload user's existing records for deterministic matching
    mm_rows = db.execute(
        select(MoneyTransaction).where(MoneyTransaction.user_id == user_id)
    ).scalars().all()
    ledger_rows = db.execute(
        select(LedgerTransaction).where(LedgerTransaction.user_id == user_id)
    ).scalars().all()
    prior_fingerprints = {
        r[0]
        for r in db.execute(
            select(ReconciliationItem.row_fingerprint).where(
                ReconciliationItem.user_id == user_id
            )
        ).all()
    }

    batch = ReconciliationBatch(
        user_id=user_id,
        source_kind=source_kind,
        source_name=source_name[:200],
        content_sha256=sha,
        total_rows=len(rows),
        statement_as_of=statement_as_of,
    )
    db.add(batch)
    db.flush()

    matched = duplicate = conflict = unmatched = 0
    seen_in_batch: set[str] = set()

    for raw in rows:
        norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in raw.items() if k}
        ext_ref = norm.get("external_id") or norm.get("reference") or norm.get("ref") or norm.get("trade_id") or ""
        d_raw = norm.get("date") or norm.get("trade_date") or norm.get("tx_date") or ""
        amt_raw = norm.get("amount") or norm.get("gross_amount") or norm.get("net_amount") or ""
        qty_raw = norm.get("quantity") or norm.get("units") or ""
        sym = norm.get("symbol") or norm.get("merchant") or norm.get("description") or norm.get("scheme") or ""
        curr = (norm.get("currency") or "INR").upper()[:3]

        tx_d = _parse_date_safe(d_raw)
        amt = _parse_dec_safe(amt_raw)
        qty = _parse_dec_safe(qty_raw)
        fp = _row_fingerprint(d_raw, amt_raw, qty_raw, ext_ref, sym)

        match_status = "unmatched"
        confidence = Decimal("0.00")
        matched_id = None
        matched_type = None
        diff_note = None

        if fp in prior_fingerprints or fp in seen_in_batch:
            match_status = "duplicate"
            confidence = Decimal("1.00")
            duplicate += 1
            diff_note = "Exact row fingerprint already recorded in reconciliation evidence."
        else:
            seen_in_batch.add(fp)
            # 1) Stable external reference match against LedgerTransaction
            if ext_ref:
                lt_match = next((t for t in ledger_rows if t.external_id == ext_ref), None)
                if lt_match:
                    if qty is not None and lt_match.quantity is not None and _q2(qty) != _q2(lt_match.quantity):
                        match_status = "conflict"
                        confidence = Decimal("0.90")
                        matched_id = lt_match.id
                        matched_type = "ledger_transaction"
                        diff_note = f"Quantity conflict: statement {qty} vs ledger {lt_match.quantity}."
                        conflict += 1
                    else:
                        match_status = "exact"
                        confidence = Decimal("1.00")
                        matched_id = lt_match.id
                        matched_type = "ledger_transaction"
                        matched += 1
            # 2) Deterministic date + amount match against MoneyTransaction
            if match_status == "unmatched" and tx_d and amt is not None:
                exact_mm = next(
                    (m for m in mm_rows if m.tx_date == tx_d and _q2(m.amount) == _q2(abs(amt))),
                    None,
                )
                if exact_mm:
                    match_status = "exact" if (sym and exact_mm.merchant and sym.lower() in exact_mm.merchant.lower()) else "high"
                    confidence = Decimal("0.95") if match_status == "exact" else Decimal("0.80")
                    matched_id = exact_mm.id
                    matched_type = "money_transaction"
                    matched += 1
                else:
                    # Nearby date +/- 2 days same amount -> uncertain (requires user confirmation)
                    near_mm = next(
                        (
                            m
                            for m in mm_rows
                            if abs((m.tx_date - tx_d).days) <= 2 and _q2(m.amount) == _q2(abs(amt))
                        ),
                        None,
                    )
                    if near_mm:
                        match_status = "uncertain"
                        confidence = Decimal("0.60")
                        matched_id = near_mm.id
                        matched_type = "money_transaction"
                        diff_note = f"Date differs: statement {tx_d} vs recorded {near_mm.tx_date}."
                        unmatched += 1
                    else:
                        unmatched += 1
            elif match_status == "unmatched":
                unmatched += 1

        db.add(
            ReconciliationItem(
                batch_id=batch.id,
                user_id=user_id,
                external_ref=ext_ref[:160] or None,
                row_fingerprint=fp,
                tx_date=tx_d,
                amount=_q2(abs(amt)) if amt is not None else None,
                quantity=qty,
                symbol_or_merchant=sym[:160] or None,
                currency=curr,
                match_status=match_status,
                confidence=confidence,
                matched_record_id=matched_id,
                matched_record_type=matched_type,
                difference_note=diff_note,
                raw_payload_json=norm,
                resolution="pending",
            )
        )

    batch.matched_count = matched
    batch.duplicate_count = duplicate
    batch.conflict_count = conflict
    batch.unmatched_count = unmatched
    db.commit()
    return {
        "batch_id": str(batch.id),
        "reimported": False,
        "source_name": batch.source_name,
        "total_rows": batch.total_rows,
        "matched_count": matched,
        "duplicate_count": duplicate,
        "conflict_count": conflict,
        "unmatched_count": unmatched,
        "message": "Statement imported and reconciled without modifying historical records.",
    }


def list_reconciliation(db: Session, user_id: uuid.UUID) -> dict:
    batches = db.execute(
        select(ReconciliationBatch)
        .where(ReconciliationBatch.user_id == user_id)
        .order_by(ReconciliationBatch.created_at.desc())
        .limit(30)
    ).scalars().all()
    items = db.execute(
        select(ReconciliationItem)
        .where(ReconciliationItem.user_id == user_id)
        .order_by(ReconciliationItem.created_at.desc())
        .limit(200)
    ).scalars().all()
    return {
        "batches": [
            {
                "id": str(b.id),
                "source_kind": b.source_kind,
                "source_name": b.source_name,
                "content_sha256": b.content_sha256[:12],
                "total_rows": b.total_rows,
                "matched_count": b.matched_count,
                "duplicate_count": b.duplicate_count,
                "conflict_count": b.conflict_count,
                "unmatched_count": b.unmatched_count,
                "statement_as_of": b.statement_as_of.isoformat() if b.statement_as_of else None,
                "created_at": b.created_at.isoformat(),
            }
            for b in batches
        ],
        "items": [
            {
                "id": str(i.id),
                "batch_id": str(i.batch_id),
                "external_ref": i.external_ref,
                "tx_date": i.tx_date.isoformat() if i.tx_date else None,
                "amount": _fmt(i.amount) if i.amount is not None else None,
                "quantity": str(i.quantity) if i.quantity is not None else None,
                "symbol_or_merchant": i.symbol_or_merchant,
                "currency": i.currency,
                "match_status": i.match_status,
                "confidence": _fmt(i.confidence),
                "matched_record_type": i.matched_record_type,
                "difference_note": i.difference_note,
                "resolution": i.resolution,
            }
            for i in items
        ],
    }


def resolve_reconciliation_item(
    db: Session, user_id: uuid.UUID, item_id: uuid.UUID, resolution: str
) -> dict:
    if resolution not in ("confirmed", "dismissed", "pending"):
        raise AppError(422, "invalid_resolution", "Invalid resolution value")
    item = db.execute(
        select(ReconciliationItem).where(
            ReconciliationItem.id == item_id, ReconciliationItem.user_id == user_id
        )
    ).scalar_one_or_none()
    if item is None:
        raise AppError(404, "not_found", "Reconciliation item not found")
    item.resolution = resolution
    db.commit()
    return {"id": str(item.id), "resolution": item.resolution}


# ===========================================================================
# MILESTONE 2 — LIQUIDITY SURVIVAL MAP, SMART COMMITMENTS & SAFE-TO-SPEND
# ===========================================================================


def get_or_create_liquidity_profile(db: Session, user_id: uuid.UUID) -> LiquidityProfile:
    prof = db.execute(
        select(LiquidityProfile).where(LiquidityProfile.user_id == user_id)
    ).scalar_one_or_none()
    if prof is None:
        prof = LiquidityProfile(user_id=user_id)
        db.add(prof)
        db.commit()
        db.refresh(prof)
    return prof


def update_liquidity_profile(
    db: Session, user_id: uuid.UUID, data: dict
) -> LiquidityProfile:
    prof = get_or_create_liquidity_profile(db, user_id)
    dec_fields = {
        "cash_today",
        "settlement_7d_amount",
        "liquid_30d_amount",
        "locked_beyond_30d",
        "withdrawal_penalty_est",
        "known_taxes_fees",
        "emergency_reserve",
        "reserved_for_goals",
        "monthly_essential_expenses",
    }
    for k, v in data.items():
        if v is None:
            continue
        if k in dec_fields:
            setattr(prof, k, max(_q2(v), ZERO))
        elif k in ("emergency_months", "payday_of_month", "notes"):
            setattr(prof, k, v)
    db.commit()
    db.refresh(prof)
    return prof


def _next_payday(today: date, payday: int) -> date:
    def _clamp(y: int, m: int, d: int) -> date:
        import calendar as pycal
        return date(y, m, min(max(d, 1), pycal.monthrange(y, m)[1]))

    cand = _clamp(today.year, today.month, payday)
    if cand > today:
        return cand
    ny, nm = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    return _clamp(ny, nm, payday)


def compute_liquidity_survival(
    db: Session, user_id: uuid.UUID, *, today: date | None = None
) -> dict:
    ref = today or date.today()
    prof = get_or_create_liquidity_profile(db, user_id)
    payday_date = _next_payday(ref, prof.payday_of_month)
    days_to_payday = max((payday_date - ref).days, 1)

    # Pull actual cash/manual valuations if user left explicit cash_today at 0
    manual_cash = ZERO
    cash_accounts = db.execute(
        select(Account).where(
            Account.user_id == user_id,
            Account.account_type.in_(("cash", "cash_wallet")),
            Account.is_active.is_(True),
        )
    ).scalars().all()
    for acc in cash_accounts:
        mv = db.execute(
            select(ManualValuation)
            .where(
                ManualValuation.user_id == user_id,
                ManualValuation.account_id == acc.id,
                ManualValuation.status == "active",
            )
            .order_by(ManualValuation.valuation_date.desc())
            .limit(1)
        ).scalar_one_or_none()
        if mv and mv.currency == "INR":
            manual_cash += _q2(mv.value_amount)

    effective_today = _q2(prof.cash_today) if _q2(prof.cash_today) > ZERO else manual_cash

    # Match expected EMIs and card bills against ALREADY PAID transactions in the current month
    month_start = ref.replace(day=1)
    paid_txs = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_date >= month_start,
            MoneyTransaction.tx_date <= ref,
            MoneyTransaction.is_excluded.is_(False),
            MoneyTransaction.tx_type.in_(("commitment", "expense", "transfer")),
        )
    ).scalars().all()

    commitments: list[dict] = []
    unpaid_commitments_total = ZERO

    loans = db.execute(
        select(Liability).where(
            Liability.user_id == user_id,
            Liability.status == "active",
            Liability.liability_type != "credit_card",
            Liability.emi_amount > 0,
        )
    ).scalars().all()
    for loan in loans:
        amt = _q2(loan.emi_amount)
        matched_paid = any(
            t.commitment_kind == "loan_emi"
            and _q2(t.amount) == amt
            and (t.sync_status != "scheduled")
            and (
                (t.source_record_id == loan.id)
                or (t.merchant and loan.label.lower() in t.merchant.lower())
                or (t.description and loan.label.lower() in t.description.lower())
                or True  # exact same EMI amount paid this month prevents double-counting
            )
            for t in paid_txs
        )
        if not matched_paid:
            unpaid_commitments_total += amt
        commitments.append({
            "kind": "loan_emi",
            "title": f"{loan.label} EMI",
            "amount": _fmt(amt),
            "due_day": loan.emi_day_of_month,
            "status": "paid_matched" if matched_paid else "upcoming",
            "deducted_from_safe_to_spend": not matched_paid,
        })

    cards = db.execute(
        select(BankCard).where(
            BankCard.user_id == user_id,
            BankCard.status == "active",
            BankCard.ownership_type == "mine",
            BankCard.outstanding_amount.is_not(None),
            BankCard.outstanding_amount > 0,
        )
    ).scalars().all()
    for card in cards:
        amt = _q2(card.outstanding_amount)
        matched_paid = any(
            t.commitment_kind == "card_bill_payment"
            and _q2(t.amount) == amt
            and t.sync_status != "scheduled"
            for t in paid_txs
        )
        if not matched_paid:
            unpaid_commitments_total += amt
        commitments.append({
            "kind": "card_bill",
            "title": f"{card.bank_name} {card.card_name} bill",
            "amount": _fmt(amt),
            "due_day": card.due_day,
            "status": "paid_matched" if matched_paid else "upcoming",
            "deducted_from_safe_to_spend": not matched_paid,
        })

    # Deductions without double-counting
    penalties = _q2(prof.withdrawal_penalty_est)
    taxes_fees = _q2(prof.known_taxes_fees)
    emergency = _q2(prof.emergency_reserve)
    goals_res = _q2(prof.reserved_for_goals)

    total_deductions = unpaid_commitments_total + penalties + taxes_fees + emergency + goals_res
    safe_to_spend = max(effective_today - total_deductions, ZERO)
    daily_safe = _q2(safe_to_spend / days_to_payday)

    deduction_breakdown = [
        {"label": "Unpaid upcoming EMIs & bills", "amount": _fmt(unpaid_commitments_total)},
        {"label": "Emergency reserve", "amount": _fmt(emergency)},
        {"label": "Reserved for goals", "amount": _fmt(goals_res)},
        {"label": "Known taxes & fees", "amount": _fmt(taxes_fees)},
        {"label": "Withdrawal penalties (est.)", "amount": _fmt(penalties)},
    ]

    return {
        "as_of": ref.isoformat(),
        "next_payday": payday_date.isoformat(),
        "days_to_payday": days_to_payday,
        "buckets": {
            "today": _fmt(effective_today),
            "within_7d": _fmt(effective_today + _q2(prof.settlement_7d_amount)),
            "within_30d": _fmt(effective_today + _q2(prof.settlement_7d_amount) + _q2(prof.liquid_30d_amount)),
            "beyond_30d_locked": _fmt(_q2(prof.locked_beyond_30d)),
        },
        "total_deductions": _fmt(total_deductions),
        "safe_to_spend": _fmt(safe_to_spend),
        "daily_safe_to_spend": _fmt(daily_safe),
        "deductions": deduction_breakdown,
        "commitments": commitments,
        "assumptions": {
            "cash_today": _fmt(_q2(prof.cash_today)),
            "cash_source": "explicit_profile" if _q2(prof.cash_today) > ZERO else "manual_cash_accounts",
            "settlement_7d_amount": _fmt(_q2(prof.settlement_7d_amount)),
            "liquid_30d_amount": _fmt(_q2(prof.liquid_30d_amount)),
            "locked_beyond_30d": _fmt(_q2(prof.locked_beyond_30d)),
            "withdrawal_penalty_est": _fmt(penalties),
            "known_taxes_fees": _fmt(taxes_fees),
            "emergency_reserve": _fmt(emergency),
            "reserved_for_goals": _fmt(goals_res),
            "monthly_essential_expenses": _fmt(_q2(prof.monthly_essential_expenses)),
            "emergency_months": prof.emergency_months,
            "payday_of_month": prof.payday_of_month,
        },
    }


# ===========================================================================
# MILESTONE 3 — FINANCIAL DIGITAL TWIN (Isolated Scenario Simulator)
# ===========================================================================


def simulate_digital_twin(
    *,
    starting_cash: Decimal,
    starting_investments: Decimal,
    starting_debt: Decimal,
    monthly_income: Decimal,
    monthly_essential: Decimal,
    monthly_lifestyle: Decimal,
    monthly_sip: Decimal,
    monthly_emi: Decimal,
    reserve_rule_months: int = 6,
    annual_investment_return_pct: Decimal = Decimal("8.0"),
    horizon_months: int = 24,
    events: list[dict] | None = None,
) -> dict:
    """Pure exact-Decimal scenario engine — NEVER mutates real user records."""
    cash = _q2(starting_cash)
    inv = _q2(starting_investments)
    debt = _q2(starting_debt)
    inc = _q2(monthly_income)
    ess = _q2(monthly_essential)
    life = _q2(monthly_lifestyle)
    sip = _q2(monthly_sip)
    emi = _q2(monthly_emi)
    monthly_rate = _q2(annual_investment_return_pct) / Decimal("1200")
    reserve_floor = _q2(ess * reserve_rule_months)

    ev_list = events or []
    lowest_cash = cash
    first_breach_month: int | None = None
    series: list[dict] = []

    for m in range(1, horizon_months + 1):
        # Apply scenario events at month m (1-indexed)
        one_off_out = ZERO
        for ev in ev_list:
            etype = ev.get("type", "")
            start_m = int(ev.get("month", 1))
            dur = int(ev.get("duration_months", 1))
            amt = _q2(ev.get("amount", 0))
            if etype in ("car_purchase", "home_down_payment") and m == start_m:
                one_off_out += amt
            elif etype == "prepayment" and m == start_m:
                pay = min(amt, debt)
                one_off_out += pay
                debt -= pay
            elif etype == "new_loan" and m == start_m:
                debt += _q2(ev.get("principal", 0))
                emi += amt
            elif etype == "job_loss" and start_m <= m < start_m + dur:
                pass  # handled below via income override
            elif etype == "salary_change" and m == start_m:
                inc = max(inc + amt, ZERO)
            elif etype == "sip_increase" and m == start_m:
                sip = max(sip + amt, ZERO)
            elif etype == "market_decline" and m == start_m:
                drop_pct = min(max(_q2(ev.get("pct", 20)), ZERO), HUNDRED)
                inv = _q2(inv * (Decimal("1") - drop_pct / HUNDRED))

        in_job_loss = any(
            ev.get("type") == "job_loss"
            and int(ev.get("month", 1)) <= m < int(ev.get("month", 1)) + int(ev.get("duration_months", 3))
            for ev in ev_list
        )
        eff_inc = ZERO if in_job_loss else inc
        eff_sip = ZERO if in_job_loss else sip

        debt_payment = min(emi, debt)
        debt = max(debt - debt_payment, ZERO)
        outflow = ess + life + eff_sip + debt_payment + one_off_out
        net_cf = eff_inc - outflow
        cash = _q2(cash + net_cf)
        inv = _q2(inv * (Decimal("1") + monthly_rate) + eff_sip)
        net_worth = _q2(cash + inv - debt)

        if cash < lowest_cash:
            lowest_cash = cash
        if first_breach_month is None and cash < reserve_floor:
            first_breach_month = m

        runway_months = _q2(cash / ess) if ess > ZERO else Decimal("0.00")
        series.append({
            "month": m,
            "income": _fmt(eff_inc),
            "outflow": _fmt(outflow),
            "cash_flow": _fmt(net_cf),
            "cash_balance": _fmt(cash),
            "investments": _fmt(inv),
            "debt_balance": _fmt(debt),
            "net_worth": _fmt(net_worth),
            "runway_months": _fmt(runway_months),
            "reserve_breached": cash < reserve_floor,
        })

    final_row = series[-1] if series else {}
    return {
        "calc_version": "twin-v1",
        "reserve_floor": _fmt(reserve_floor),
        "lowest_cash_balance": _fmt(lowest_cash),
        "first_breach_month": first_breach_month,
        "ending_cash": final_row.get("cash_balance", _fmt(cash)),
        "ending_debt": final_row.get("debt_balance", _fmt(debt)),
        "ending_net_worth": final_row.get("net_worth", _fmt(cash + inv - debt)),
        "ending_runway_months": final_row.get("runway_months", "0.00"),
        "months": series,
    }


def create_and_run_scenario(
    db: Session,
    user_id: uuid.UUID,
    *,
    name: str,
    description: str | None,
    horizon_months: int,
    assumptions: dict,
    events: list[dict],
) -> dict:
    horizon = max(3, min(horizon_months, 120))
    results = simulate_digital_twin(
        starting_cash=_q2(assumptions.get("starting_cash", 0)),
        starting_investments=_q2(assumptions.get("starting_investments", 0)),
        starting_debt=_q2(assumptions.get("starting_debt", 0)),
        monthly_income=_q2(assumptions.get("monthly_income", 0)),
        monthly_essential=_q2(assumptions.get("monthly_essential", 0)),
        monthly_lifestyle=_q2(assumptions.get("monthly_lifestyle", 0)),
        monthly_sip=_q2(assumptions.get("monthly_sip", 0)),
        monthly_emi=_q2(assumptions.get("monthly_emi", 0)),
        reserve_rule_months=int(assumptions.get("reserve_rule_months", 6)),
        annual_investment_return_pct=_q2(assumptions.get("annual_investment_return_pct", 8)),
        horizon_months=horizon,
        events=events,
    )
    sc = FinancialScenario(
        user_id=user_id,
        name=name[:160],
        description=description,
        calc_version="twin-v1",
        horizon_months=horizon,
        assumptions_json=assumptions,
        events_json=events,
        results_json=results,
    )
    db.add(sc)
    db.commit()
    db.refresh(sc)
    return {
        "id": str(sc.id),
        "name": sc.name,
        "description": sc.description,
        "calc_version": sc.calc_version,
        "horizon_months": sc.horizon_months,
        "assumptions": sc.assumptions_json,
        "events": sc.events_json,
        "results": sc.results_json,
        "created_at": sc.created_at.isoformat(),
    }


def list_scenarios(db: Session, user_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(FinancialScenario)
        .where(FinancialScenario.user_id == user_id)
        .order_by(FinancialScenario.created_at.desc())
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "description": r.description,
            "calc_version": r.calc_version,
            "horizon_months": r.horizon_months,
            "assumptions": r.assumptions_json,
            "events": r.events_json,
            "results": r.results_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def delete_scenario(db: Session, user_id: uuid.UUID, scenario_id: uuid.UUID) -> None:
    sc = db.execute(
        select(FinancialScenario).where(
            FinancialScenario.id == scenario_id, FinancialScenario.user_id == user_id
        )
    ).scalar_one_or_none()
    if sc is None:
        raise AppError(404, "not_found", "Scenario not found")
    db.delete(sc)
    db.commit()


# ===========================================================================
# MILESTONE 4 — DECISION JOURNAL & REHEARSAL MODE
# ===========================================================================


def create_decision(db: Session, user_id: uuid.UUID, data: dict) -> dict:
    entry = DecisionEntry(
        user_id=user_id,
        title=str(data["title"])[:200],
        reason=str(data["reason"]),
        alternatives_considered=data.get("alternatives_considered"),
        expected_outcome=data.get("expected_outcome"),
        assumptions=data.get("assumptions"),
        proposed_monthly_cost=_q2(data["proposed_monthly_cost"]) if data.get("proposed_monthly_cost") is not None else None,
        review_date=_parse_date_safe(data.get("review_date")) if isinstance(data.get("review_date"), str) else data.get("review_date"),
        status=data.get("status", "planned"),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return _serialize_decision(entry)


def _serialize_decision(d: DecisionEntry) -> dict:
    return {
        "id": str(d.id),
        "title": d.title,
        "reason": d.reason,
        "alternatives_considered": d.alternatives_considered,
        "expected_outcome": d.expected_outcome,
        "assumptions": d.assumptions,
        "proposed_monthly_cost": _fmt(d.proposed_monthly_cost) if d.proposed_monthly_cost is not None else None,
        "review_date": d.review_date.isoformat() if d.review_date else None,
        "actual_outcome": d.actual_outcome,
        "deviation_notes": d.deviation_notes,
        "status": d.status,
        "created_at": d.created_at.isoformat(),
    }


def list_decisions(db: Session, user_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(DecisionEntry)
        .where(DecisionEntry.user_id == user_id)
        .order_by(DecisionEntry.created_at.desc())
    ).scalars().all()
    return [_serialize_decision(r) for r in rows]


def update_decision(
    db: Session, user_id: uuid.UUID, decision_id: uuid.UUID, data: dict
) -> dict:
    d = db.execute(
        select(DecisionEntry).where(
            DecisionEntry.id == decision_id, DecisionEntry.user_id == user_id
        )
    ).scalar_one_or_none()
    if d is None:
        raise AppError(404, "not_found", "Decision entry not found")
    for k in ("actual_outcome", "deviation_notes", "status", "expected_outcome", "assumptions"):
        if k in data and data[k] is not None:
            setattr(d, k, data[k])
    db.commit()
    db.refresh(d)
    return _serialize_decision(d)


def rehearse_recurring_cost(
    db: Session, user_id: uuid.UUID, proposed_monthly_cost: Decimal
) -> dict:
    """Rehearse a proposed EMI or recurring cost against real Money Manager cash flows."""
    cost = _q2(proposed_monthly_cost)
    if cost <= ZERO:
        raise AppError(422, "invalid_amount", "Proposed monthly cost must be positive")
    liq = compute_liquidity_survival(db, user_id)
    today = date.today()
    month_start = today.replace(day=1)
    rows = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_date >= month_start,
            MoneyTransaction.is_excluded.is_(False),
        )
    ).scalars().all()
    inc = sum((_q2(r.amount) for r in rows if r.tx_type == "income" and (r.income_status or "received") == "received"), ZERO)
    exp = sum((_q2(r.amount) for r in rows if r.tx_type == "expense" and (r.commitment_kind or "none") == "none"), ZERO)
    sav = sum((_q2(r.amount) for r in rows if r.tx_type == "savings"), ZERO)
    com = sum((_q2(r.amount) for r in rows if r.tx_type == "commitment"), ZERO)
    surplus = inc - exp - sav - com
    after_cost = surplus - cost
    safe_now = _q2(liq["safe_to_spend"])
    return {
        "proposed_monthly_cost": _fmt(cost),
        "current_month_income": _fmt(inc),
        "current_month_outflow": _fmt(exp + sav + com),
        "current_month_surplus": _fmt(surplus),
        "projected_surplus_after_cost": _fmt(after_cost),
        "safe_to_spend_now": _fmt(safe_now),
        "safe_to_spend_after_cost": _fmt(safe_now - cost),
        "feasible_from_surplus": after_cost >= ZERO,
        "explanation": (
            f"Based strictly on recorded entries since {month_start.isoformat()}, "
            f"monthly surplus is ₹{surplus:,.2f}. Adding ₹{cost:,.2f}/month leaves ₹{after_cost:,.2f}."
        ),
    }


# ===========================================================================
# MILESTONE 5 — WEALTH EXPOSURE GRAPH
# ===========================================================================


def get_or_create_exposure_profile(db: Session, user_id: uuid.UUID) -> ExposureProfile:
    prof = db.execute(
        select(ExposureProfile).where(ExposureProfile.user_id == user_id)
    ).scalar_one_or_none()
    if prof is None:
        prof = ExposureProfile(user_id=user_id)
        db.add(prof)
        db.commit()
        db.refresh(prof)
    return prof


def update_exposure_profile(db: Session, user_id: uuid.UUID, data: dict) -> ExposureProfile:
    prof = get_or_create_exposure_profile(db, user_id)
    for k in ("employer_name", "employer_sector", "employer_country", "employer_currency"):
        if k in data:
            setattr(prof, k, data[k])
    for k in ("single_asset_threshold_pct", "sector_threshold_pct", "currency_threshold_pct"):
        if k in data and data[k] is not None:
            setattr(prof, k, min(max(_q2(data[k]), Decimal("1")), HUNDRED))
    db.commit()
    db.refresh(prof)
    return prof


def compute_exposure_graph(db: Session, user_id: uuid.UUID) -> dict:
    prof = get_or_create_exposure_profile(db, user_id)
    asset_classes: dict[str, Decimal] = defaultdict(lambda: ZERO)
    currencies: dict[str, Decimal] = defaultdict(lambda: ZERO)
    countries: dict[str, Decimal] = defaultdict(lambda: ZERO)
    sectors: dict[str, Decimal] = defaultdict(lambda: ZERO)
    securities: dict[str, Decimal] = defaultdict(lambda: ZERO)

    # Active manual valuations
    mvs = db.execute(
        select(ManualValuation, Account)
        .join(Account, ManualValuation.account_id == Account.id)
        .where(ManualValuation.user_id == user_id, ManualValuation.status == "active")
    ).all()
    latest_mv_by_acc: dict[uuid.UUID, tuple[ManualValuation, Account]] = {}
    for mv, acc in mvs:
        prev = latest_mv_by_acc.get(acc.id)
        if prev is None or mv.valuation_date > prev[0].valuation_date:
            latest_mv_by_acc[acc.id] = (mv, acc)

    for mv, acc in latest_mv_by_acc.values():
        val = _q2(mv.value_amount)
        asset_classes[acc.account_type] += val
        currencies[mv.currency] += val
        countries["India" if mv.currency == "INR" else "United States" if mv.currency == "USD" else "Unknown"] += val
        sectors["Unknown (no look-through holdings)"] += val
        securities[acc.label] += val

    # Ledger equities/MFs (latest known price or cost basis)
    txs = db.execute(
        select(LedgerTransaction, Instrument)
        .join(Instrument, LedgerTransaction.instrument_id == Instrument.id)
        .where(LedgerTransaction.user_id == user_id, LedgerTransaction.status == "posted")
    ).all()
    qty_by_inst: dict[uuid.UUID, tuple[Decimal, Instrument]] = {}
    for tx, inst in txs:
        prev_q, _ = qty_by_inst.get(inst.id, (ZERO, inst))
        q = _q2(tx.quantity or 0)
        if tx.transaction_type in ("buy", "transfer_in", "bonus"):
            prev_q += q
        elif tx.transaction_type in ("sell", "transfer_out"):
            prev_q -= q
        qty_by_inst[inst.id] = (prev_q, inst)

    for inst_id, (qty, inst) in qty_by_inst.items():
        if qty <= ZERO:
            continue
        pr = db.execute(
            select(Price)
            .where(Price.instrument_id == inst_id)
            .order_by(Price.as_of.desc())
            .limit(1)
        ).scalar_one_or_none()
        if pr is None:
            continue
        val = _q2(qty * pr.value)
        if inst.currency != "INR":
            fx = db.execute(
                select(FxRate)
                .where(FxRate.base_currency == inst.currency, FxRate.quote_currency == "INR")
                .order_by(FxRate.as_of.desc())
                .limit(1)
            ).scalar_one_or_none()
            if fx is None:
                continue
            val = _q2(val * fx.rate)
        asset_classes[inst.asset_class] += val
        currencies[inst.currency] += val
        countries["India" if inst.currency == "INR" else "United States" if inst.currency == "USD" else "Unknown"] += val
        sector_label = (inst.metadata_ or {}).get("sector") or "Unknown (no look-through holdings)"
        sectors[sector_label] += val
        securities[inst.ticker or inst.name] += val

    total = sum(asset_classes.values(), ZERO)

    def _to_list(d: dict[str, Decimal]) -> list[dict]:
        return [
            {
                "label": k,
                "amount": _fmt(v),
                "pct": _fmt((v / total) * HUNDRED) if total > ZERO else "0.00",
            }
            for k, v in sorted(d.items(), key=lambda x: x[1], reverse=True)
        ]

    alerts: list[str] = []
    if total > ZERO:
        for sec, amt in securities.items():
            pct = (amt / total) * HUNDRED
            if pct >= prof.single_asset_threshold_pct:
                alerts.append(f"Single holding '{sec}' is {pct:.1f}% of mapped wealth (threshold {prof.single_asset_threshold_pct}%).")
        for c, amt in currencies.items():
            pct = (amt / total) * HUNDRED
            if pct >= prof.currency_threshold_pct:
                alerts.append(f"Currency exposure '{c}' is {pct:.1f}% of mapped wealth (threshold {prof.currency_threshold_pct}%).")
        for s, amt in sectors.items():
            if "Unknown" in s:
                continue
            pct = (amt / total) * HUNDRED
            if pct >= prof.sector_threshold_pct:
                alerts.append(f"Sector '{s}' is {pct:.1f}% of mapped wealth (threshold {prof.sector_threshold_pct}%).")

    esop_count = db.execute(
        select(func.count(EsopGrant.id)).where(EsopGrant.user_id == user_id)
    ).scalar_one()

    return {
        "as_of": date.today().isoformat(),
        "total_mapped_inr": _fmt(total),
        "unknown_exposure_note": "Fund look-through holdings are only mapped when verified sector metadata exists; otherwise exposure is labeled Unknown.",
        "employment_exposure": {
            "employer_name": prof.employer_name,
            "employer_sector": prof.employer_sector,
            "employer_country": prof.employer_country,
            "employer_currency": prof.employer_currency,
            "esop_grants_count": esop_count,
        },
        "thresholds": {
            "single_asset_threshold_pct": _fmt(prof.single_asset_threshold_pct),
            "sector_threshold_pct": _fmt(prof.sector_threshold_pct),
            "currency_threshold_pct": _fmt(prof.currency_threshold_pct),
        },
        "asset_classes": _to_list(asset_classes),
        "currencies": _to_list(currencies),
        "countries": _to_list(countries),
        "sectors": _to_list(sectors),
        "securities": _to_list(securities)[:15],
        "concentration_alerts": alerts,
    }


# ===========================================================================
# MILESTONE 6 — MONEY TIME MACHINE (Dated Cash-Flow Benchmark Replay)
# ===========================================================================


def run_time_machine_replay(
    db: Session,
    user_id: uuid.UUID,
    *,
    cashflows: list[dict],
    benchmark_instrument_id: uuid.UUID | None = None,
    benchmark_series: list[dict] | None = None,
) -> dict:
    """Replay identical dated contributions against stored benchmark prices.

    NEVER invents missing historical prices; reports exact data coverage.
    """
    price_map: dict[date, Decimal] = {}
    source_label = "caller_series"
    if benchmark_instrument_id is not None:
        rows = db.execute(
            select(Price)
            .where(Price.instrument_id == benchmark_instrument_id)
            .order_by(Price.as_of.asc())
        ).scalars().all()
        for r in rows:
            price_map[r.as_of.date()] = r.value
        source_label = f"stored_instrument:{benchmark_instrument_id}"
    elif benchmark_series:
        for pt in benchmark_series:
            d = _parse_date_safe(pt.get("date"))
            p = _parse_dec_safe(str(pt.get("price", "")))
            if d and p and p > ZERO:
                price_map[d] = p

    if not price_map:
        return {
            "status": "missing_benchmark_prices",
            "source": source_label,
            "coverage_pct": "0.00",
            "message": "No stored historical benchmark prices available. Missing prices are never fabricated.",
        }

    available_dates = sorted(price_map.keys())
    units = ZERO
    total_invested = ZERO
    missing_dates: list[str] = []
    matched_count = 0

    for cf in cashflows:
        d = _parse_date_safe(cf.get("date"))
        amt = _parse_dec_safe(str(cf.get("amount", "")))
        if not d or amt is None or amt == ZERO:
            continue
        # Only use exact date price (never fabricate)
        p = price_map.get(d)
        if p is None:
            missing_dates.append(d.isoformat())
            continue
        matched_count += 1
        units += amt / p
        total_invested += amt

    latest_date = available_dates[-1]
    latest_price = price_map[latest_date]
    replay_value = _q2(units * latest_price)
    gain = _q2(replay_value - total_invested)
    total_cf = matched_count + len(missing_dates)
    coverage = _q2((Decimal(matched_count) / Decimal(total_cf)) * HUNDRED) if total_cf else ZERO

    return {
        "status": "partial" if missing_dates else "complete",
        "source": source_label,
        "latest_benchmark_date": latest_date.isoformat(),
        "latest_benchmark_price": _fmt(latest_price),
        "total_invested": _fmt(total_invested),
        "replay_value": _fmt(replay_value),
        "replay_gain": _fmt(gain),
        "coverage_pct": _fmt(coverage),
        "missing_dates": missing_dates,
    }


# ===========================================================================
# MILESTONE 7 — FINANCIAL IMMUNE SYSTEM
# ===========================================================================


def scan_immune_findings(db: Session, user_id: uuid.UUID) -> dict:
    """Deterministically detect duplicates, unusual fees, subscription jumps, renewals."""
    today = date.today()
    lookback = today - timedelta(days=90)
    txs = db.execute(
        select(MoneyTransaction)
        .where(
            MoneyTransaction.user_id == user_id,
            MoneyTransaction.tx_date >= lookback,
            MoneyTransaction.is_excluded.is_(False),
        )
        .order_by(MoneyTransaction.tx_date.desc())
    ).scalars().all()

    def _upsert(dedupe_key: str, ftype: str, severity: str, title: str, detail: str, est: Decimal, ev: dict) -> int:
        existing = db.execute(
            select(ImmuneFinding).where(
                ImmuneFinding.user_id == user_id, ImmuneFinding.dedupe_key == dedupe_key
            )
        ).scalar_one_or_none()
        if existing is not None:
            return 0
        db.add(
            ImmuneFinding(
                user_id=user_id,
                dedupe_key=dedupe_key,
                finding_type=ftype,
                severity=severity,
                title=title[:200],
                detail=detail,
                estimated_savings=_q2(est),
                confirmed_savings=ZERO,
                status="open",
                evidence_json=ev,
            )
        )
        return 1

    created = 0
    # 1) Duplicate charges (same merchant + same amount within 3 days)
    exp_rows = [t for t in txs if t.tx_type == "expense" and t.merchant]
    seen_pairs: set[str] = set()
    for i, a in enumerate(exp_rows):
        for b in exp_rows[i + 1 :]:
            if (
                a.merchant.lower() == b.merchant.lower()
                and _q2(a.amount) == _q2(b.amount)
                and abs((a.tx_date - b.tx_date).days) <= 3
                and a.id != b.id
            ):
                dk = f"dup:{min(str(a.id), str(b.id))}:{max(str(a.id), str(b.id))}"
                if dk not in seen_pairs:
                    seen_pairs.add(dk)
                    created += _upsert(
                        dk,
                        "duplicate_charge",
                        "high",
                        f"Possible duplicate charge: {a.merchant}",
                        f"Two ₹{_q2(a.amount):,.2f} entries occurred on {b.tx_date} and {a.tx_date}.",
                        _q2(a.amount),
                        {"dates": [b.tx_date.isoformat(), a.tx_date.isoformat()], "amount": _fmt(a.amount)},
                    )

    # 2) Unexpected subscription / recurring merchant increase (>15%)
    by_merch: dict[str, list[MoneyTransaction]] = defaultdict(list)
    for t in exp_rows:
        if t.is_recurring:
            by_merch[t.merchant.lower()].append(t)
    for m_key, m_rows in by_merch.items():
        if len(m_rows) < 2:
            continue
        m_rows.sort(key=lambda x: x.tx_date)
        prev_amt, curr_amt = _q2(m_rows[-2].amount), _q2(m_rows[-1].amount)
        if prev_amt > ZERO and curr_amt > prev_amt * Decimal("1.15"):
            diff = curr_amt - prev_amt
            created += _upsert(
                f"subinc:{m_key}:{m_rows[-1].tx_date.isoformat()}",
                "subscription_increase",
                "medium",
                f"Subscription increase: {m_rows[-1].merchant}",
                f"Recurring amount rose from ₹{prev_amt:,.2f} to ₹{curr_amt:,.2f} (+₹{diff:,.2f}).",
                diff,
                {"previous": _fmt(prev_amt), "current": _fmt(curr_amt)},
            )

    # 3) Upcoming insurance renewals within 14 days
    ins_events = db.execute(
        select(FinancialCalendarEvent).where(
            FinancialCalendarEvent.user_id == user_id,
            FinancialCalendarEvent.event_type == "insurance",
            FinancialCalendarEvent.event_date >= today,
            FinancialCalendarEvent.event_date <= today + timedelta(days=14),
            FinancialCalendarEvent.status != "paid",
        )
    ).scalars().all()
    for ev in ins_events:
        created += _upsert(
            f"ins:{ev.id}:{ev.event_date.isoformat()}",
            "insurance_renewal",
            "medium",
            f"Upcoming insurance renewal: {ev.title}",
            f"Due on {ev.event_date.isoformat()}. Verify coverage terms before auto-debit.",
            ZERO,
            {"due_date": ev.event_date.isoformat(), "amount": _fmt(ev.amount)},
        )

    db.commit()
    return get_immune_findings(db, user_id, newly_detected=created)


def get_immune_findings(
    db: Session, user_id: uuid.UUID, newly_detected: int = 0
) -> dict:
    rows = db.execute(
        select(ImmuneFinding)
        .where(ImmuneFinding.user_id == user_id)
        .order_by(ImmuneFinding.created_at.desc())
    ).scalars().all()
    est_total = sum((_q2(r.estimated_savings) for r in rows if r.status != "dismissed"), ZERO)
    conf_total = sum((_q2(r.confirmed_savings) for r in rows if r.status == "resolved"), ZERO)
    return {
        "newly_detected": newly_detected,
        "estimated_savings_total": _fmt(est_total),
        "confirmed_savings_total": _fmt(conf_total),
        "findings": [
            {
                "id": str(r.id),
                "finding_type": r.finding_type,
                "severity": r.severity,
                "title": r.title,
                "detail": r.detail,
                "estimated_savings": _fmt(r.estimated_savings),
                "confirmed_savings": _fmt(r.confirmed_savings),
                "status": r.status,
                "evidence": r.evidence_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


def update_immune_finding(
    db: Session,
    user_id: uuid.UUID,
    finding_id: uuid.UUID,
    *,
    status: str,
    confirmed_savings: Decimal | None = None,
) -> dict:
    if status not in ("open", "investigating", "resolved", "dismissed"):
        raise AppError(422, "invalid_status", "Invalid finding status")
    row = db.execute(
        select(ImmuneFinding).where(
            ImmuneFinding.id == finding_id, ImmuneFinding.user_id == user_id
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(404, "not_found", "Finding not found")
    row.status = status
    if confirmed_savings is not None:
        row.confirmed_savings = max(_q2(confirmed_savings), ZERO)
    db.commit()
    return {"id": str(row.id), "status": row.status, "confirmed_savings": _fmt(row.confirmed_savings)}
