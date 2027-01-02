"""API routes for D-worth Decision Platform (Milestones 1–12)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.services import decision_core as dc
from app.services import intelligence_platform as ip

router = APIRouter(prefix="/decisions", tags=["decision-platform"])


# ---------------------------------------------------------------------------
# M1 — Financial Truth Engine (Reconciliation)
# ---------------------------------------------------------------------------


@router.get("/reconciliation")
def get_reconciliation(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return dc.list_reconciliation(db, user.id)


@router.post("/reconciliation/upload", status_code=status.HTTP_201_CREATED)
async def upload_reconciliation_statement(
    source_kind: str = Form("broker_csv"),
    statement_as_of: date | None = Form(None),
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    raw = await file.read(5 * 1024 * 1024 + 1)
    return dc.ingest_reconciliation_csv(
        db,
        ctx.user.id,
        source_kind=source_kind,
        source_name=file.filename or "statement.csv",
        raw_bytes=raw,
        statement_as_of=statement_as_of,
    )


class ResolutionIn(BaseModel):
    resolution: str


@router.patch("/reconciliation/items/{item_id}")
def patch_reconciliation_item(
    item_id: uuid.UUID,
    payload: ResolutionIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.resolve_reconciliation_item(db, ctx.user.id, item_id, payload.resolution)


# ---------------------------------------------------------------------------
# M2 — Liquidity Survival Map & Safe-to-Spend
# ---------------------------------------------------------------------------


@router.get("/liquidity")
def get_liquidity(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return dc.compute_liquidity_survival(db, user.id)


@router.put("/liquidity/assumptions")
def put_liquidity_assumptions(
    payload: dict[str, Any],
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    dc.update_liquidity_profile(db, ctx.user.id, payload)
    return dc.compute_liquidity_survival(db, ctx.user.id)


# ---------------------------------------------------------------------------
# M3 — Financial Digital Twin
# ---------------------------------------------------------------------------


class ScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    horizon_months: int = Field(default=24, ge=3, le=120)
    assumptions: dict[str, Any]
    events: list[dict[str, Any]] = Field(default_factory=list)


@router.get("/scenarios")
def get_scenarios(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return dc.list_scenarios(db, user.id)


@router.post("/scenarios", status_code=status.HTTP_201_CREATED)
def post_scenario(
    payload: ScenarioIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    ip.record_feature_usage(db, ctx.user.id, "digital_twin_scenario")
    return dc.create_and_run_scenario(
        db,
        ctx.user.id,
        name=payload.name,
        description=payload.description,
        horizon_months=payload.horizon_months,
        assumptions=payload.assumptions,
        events=payload.events,
    )


@router.delete("/scenarios/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def del_scenario(
    scenario_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    dc.delete_scenario(db, ctx.user.id, scenario_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# M4 — Decision Journal & Rehearsal
# ---------------------------------------------------------------------------


@router.get("/journal")
def get_journal(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return dc.list_decisions(db, user.id)


@router.post("/journal", status_code=status.HTTP_201_CREATED)
def post_journal(
    payload: dict[str, Any],
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.create_decision(db, ctx.user.id, payload)


@router.patch("/journal/{decision_id}")
def patch_journal(
    decision_id: uuid.UUID,
    payload: dict[str, Any],
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.update_decision(db, ctx.user.id, decision_id, payload)


class RehearsalIn(BaseModel):
    proposed_monthly_cost: Decimal = Field(gt=0)


@router.post("/rehearsal")
def post_rehearsal(
    payload: RehearsalIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.rehearse_recurring_cost(db, ctx.user.id, payload.proposed_monthly_cost)


# ---------------------------------------------------------------------------
# M5 — Wealth Exposure Graph
# ---------------------------------------------------------------------------


@router.get("/exposure")
def get_exposure(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return dc.compute_exposure_graph(db, user.id)


@router.put("/exposure/profile")
def put_exposure_profile(
    payload: dict[str, Any],
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    dc.update_exposure_profile(db, ctx.user.id, payload)
    return dc.compute_exposure_graph(db, ctx.user.id)


# ---------------------------------------------------------------------------
# M6 — Money Time Machine
# ---------------------------------------------------------------------------


class TimeMachineIn(BaseModel):
    cashflows: list[dict[str, Any]]
    benchmark_instrument_id: uuid.UUID | None = None
    benchmark_series: list[dict[str, Any]] | None = None


@router.post("/time-machine")
def post_time_machine(
    payload: TimeMachineIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.run_time_machine_replay(
        db,
        ctx.user.id,
        cashflows=payload.cashflows,
        benchmark_instrument_id=payload.benchmark_instrument_id,
        benchmark_series=payload.benchmark_series,
    )


# ---------------------------------------------------------------------------
# M7 — Financial Immune System
# ---------------------------------------------------------------------------


@router.get("/immune")
def get_immune(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return dc.get_immune_findings(db, user.id)


@router.post("/immune/scan")
def post_immune_scan(
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.scan_immune_findings(db, ctx.user.id)


class FindingUpdateIn(BaseModel):
    status: str
    confirmed_savings: Decimal | None = None


@router.patch("/immune/{finding_id}")
def patch_immune(
    finding_id: uuid.UUID,
    payload: FindingUpdateIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return dc.update_immune_finding(
        db,
        ctx.user.id,
        finding_id,
        status=payload.status,
        confirmed_savings=payload.confirmed_savings,
    )


# ---------------------------------------------------------------------------
# M8 — Private Document Offer Analysis
# ---------------------------------------------------------------------------


@router.get("/documents")
def get_documents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return ip.list_documents(db, user.id)


@router.post("/documents/analyze", status_code=status.HTTP_201_CREATED)
async def post_analyze_document(
    doc_type: str = Form("loan_offer"),
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    raw = await file.read(5 * 1024 * 1024 + 1)
    return ip.analyze_document(
        db,
        ctx.user.id,
        doc_type=doc_type,
        filename=file.filename or "document.txt",
        content_type=file.content_type or "text/plain",
        raw_bytes=raw,
    )


class ClaimStatusIn(BaseModel):
    confirmation_status: str


@router.patch("/documents/claims/{claim_id}")
def patch_document_claim(
    claim_id: uuid.UUID,
    payload: ClaimStatusIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return ip.update_claim_status(db, ctx.user.id, claim_id, payload.confirmation_status)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def del_document(
    doc_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    ip.delete_document(db, ctx.user.id, doc_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# M9 & M10 — Read-Only AI Assistant & Provider Config
# ---------------------------------------------------------------------------


@router.get("/assistant/config")
def get_ai_config(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    cfg = ip.get_or_create_ai_config(db, user.id)
    return {
        "provider": cfg.provider,
        "model_name": cfg.model_name,
        "ollama_endpoint": cfg.ollama_endpoint,
        "external_data_consent": cfg.external_data_consent,
        "key_storage_policy": "session_only_never_stored",
    }


@router.put("/assistant/config")
def put_ai_config(
    payload: dict[str, Any],
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return ip.update_ai_config(db, ctx.user.id, payload)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


@router.post("/assistant/ask")
def post_assistant_ask(
    payload: AskIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    ip.record_feature_usage(db, ctx.user.id, "assistant_query")
    return ip.ask_read_only_assistant(db, ctx.user.id, question=payload.question)


# ---------------------------------------------------------------------------
# M11 — Financial Passport
# ---------------------------------------------------------------------------


@router.get("/passport/export")
def get_passport_export(
    format: str = Query(default="json", pattern="^(json|csv)$"),
    redact: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return ip.export_financial_passport(db, user.id, fmt=format, redact=redact)


class PassportVerifyIn(BaseModel):
    bundle: dict[str, Any]
    expected_sha256: str | None = None


@router.post("/passport/verify")
def post_passport_verify(
    payload: PassportVerifyIn,
    ctx: AuthContext = Depends(enforce_csrf),
) -> dict:
    return ip.verify_passport_bundle(payload.bundle, payload.expected_sha256)


# ---------------------------------------------------------------------------
# M12 — Entitlements & Usage
# ---------------------------------------------------------------------------


@router.get("/entitlements")
def get_entitlements(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return ip.get_entitlement_summary(db, user.id)


class TierIn(BaseModel):
    tier: str


@router.put("/entitlements/test-tier")
def put_test_tier(
    payload: TierIn,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return ip.set_test_entitlement_tier(db, ctx.user.id, payload.tier)
