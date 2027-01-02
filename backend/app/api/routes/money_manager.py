"""API routes for Personal Money Manager."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_csrf, get_current_user, get_db
from app.core.errors import AppError
from app.models.identity import User
from app.models.money_manager import MoneyTransaction
from app.schemas.money_manager import (
    AllocationPlanOut,
    AllocationPlanSave,
    BudgetListOut,
    BudgetUpsert,
    CategoryCreate,
    CategoryOut,
    ExpenseAnalyticsOut,
    GoalsOverviewOut,
    OpeningBalanceSet,
    OverviewOut,
    PreferenceOut,
    PreferenceUpdate,
    ReportOut,
    SyncResultOut,
    TransactionCreate,
    TransactionOut,
    TransactionUpdate,
)
from app.services import money_manager as mm_service

router = APIRouter(prefix="/money-manager", tags=["money-manager"])

RECEIPT_ROOT = Path(__file__).resolve().parents[3] / "var" / "receipts"
ALLOWED_RECEIPT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
MAX_RECEIPT_BYTES = 5 * 1024 * 1024  # 5 MB


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


@router.get("/categories", response_model=list[CategoryOut])
def get_categories(
    tx_type: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    return mm_service.list_categories(db, user.id, tx_type=tx_type)


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def post_category(
    payload: CategoryCreate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CategoryOut:
    return mm_service.create_category(db, ctx.user.id, payload)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    mm_service.delete_category(db, ctx.user.id, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------


@router.get("/overview", response_model=OverviewOut)
def get_overview(
    period: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OverviewOut:
    return mm_service.get_overview(db, user.id, period_key=period)


@router.get("/expenses/analytics", response_model=ExpenseAnalyticsOut)
def get_expense_analytics(
    period: str | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None),
    merchant: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseAnalyticsOut:
    return mm_service.get_expense_analytics(
        db,
        user.id,
        period_key=period,
        payment_method=payment_method,
        category_id=category_id,
        merchant=merchant,
    )


# ---------------------------------------------------------------------------
# Transactions + receipt upload/download
# ---------------------------------------------------------------------------


@router.get("/transactions", response_model=list[TransactionOut])
def get_transactions(
    period: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    tx_type: str | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    card_id: uuid.UUID | None = Query(default=None),
    merchant: str | None = Query(default=None),
    search: str | None = Query(default=None),
    include_excluded: bool = Query(default=True),
    sort: str = Query(default="date_desc"),
    limit: int = Query(default=200, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TransactionOut]:
    return mm_service.list_transactions(
        db,
        user.id,
        period_key=period,
        start_date=start_date,
        end_date=end_date,
        tx_type=tx_type,
        category_id=category_id,
        payment_method=payment_method,
        card_id=card_id,
        merchant=merchant,
        search=search,
        include_excluded=include_excluded,
        sort=sort,
        limit=limit,
    )


@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def post_transaction(
    payload: TransactionCreate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    return mm_service.create_transaction(db, ctx.user.id, payload)


@router.patch("/transactions/{tx_id}", response_model=TransactionOut)
def patch_transaction(
    tx_id: uuid.UUID,
    payload: TransactionUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    return mm_service.update_transaction(db, ctx.user.id, tx_id, payload)


@router.post("/transactions/{tx_id}/duplicate", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def post_duplicate_transaction(
    tx_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    return mm_service.duplicate_transaction(db, ctx.user.id, tx_id)


@router.delete("/transactions/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    tx_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    mm_service.delete_transaction(db, ctx.user.id, tx_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/transactions/{tx_id}/receipt", response_model=TransactionOut)
async def upload_receipt(
    tx_id: uuid.UUID,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    tx = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.id == tx_id, MoneyTransaction.user_id == ctx.user.id
        )
    ).scalar_one_or_none()
    if tx is None:
        raise AppError(404, "transaction_not_found", "Transaction not found")
    ext = ALLOWED_RECEIPT_TYPES.get(file.content_type or "")
    if ext is None:
        raise AppError(
            422,
            "invalid_receipt_type",
            "Only JPEG, PNG, WebP, or PDF receipts are allowed.",
        )
    content = await file.read(MAX_RECEIPT_BYTES + 1)
    if len(content) > MAX_RECEIPT_BYTES:
        raise AppError(422, "receipt_too_large", "Receipt file must be 5 MB or smaller.")
    user_dir = RECEIPT_ROOT / str(ctx.user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{tx.id}_{uuid.uuid4().hex[:8]}{ext}"
    (user_dir / stored_name).write_bytes(content)
    safe_orig = Path(file.filename or f"receipt{ext}").name[:200]
    tx.receipt_filename = safe_orig
    tx.receipt_stored_name = stored_name
    tx.receipt_content_type = file.content_type
    db.commit()
    db.refresh(tx)
    return mm_service._serialize_tx(
        tx,
        mm_service._category_map(db, ctx.user.id),
        mm_service._card_map(db, ctx.user.id),
    )


@router.get("/transactions/{tx_id}/receipt")
def download_receipt(
    tx_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    tx = db.execute(
        select(MoneyTransaction).where(
            MoneyTransaction.id == tx_id, MoneyTransaction.user_id == user.id
        )
    ).scalar_one_or_none()
    if tx is None or not tx.receipt_stored_name:
        raise AppError(404, "receipt_not_found", "Receipt not found")
    target = (RECEIPT_ROOT / str(user.id) / tx.receipt_stored_name).resolve()
    if not str(target).startswith(str((RECEIPT_ROOT / str(user.id)).resolve())) or not target.is_file():
        raise AppError(404, "receipt_not_found", "Receipt file unavailable")
    return FileResponse(
        target,
        media_type=tx.receipt_content_type or "application/octet-stream",
        filename=tx.receipt_filename or "receipt",
    )


# ---------------------------------------------------------------------------
# Budgets & Allocation Plan & Opening Balance
# ---------------------------------------------------------------------------


@router.get("/budgets", response_model=BudgetListOut)
def get_budgets(
    period: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BudgetListOut:
    return mm_service.get_budgets(db, user.id, period_key=period)


@router.put("/budgets", response_model=BudgetListOut)
def put_budget(
    payload: BudgetUpsert,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> BudgetListOut:
    return mm_service.upsert_budget(db, ctx.user.id, payload)


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    mm_service.delete_budget(db, ctx.user.id, budget_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/allocation-plan", response_model=AllocationPlanOut)
def get_allocation_plan(
    period: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AllocationPlanOut:
    return mm_service.get_allocation_plan(db, user.id, period_key=period)


@router.put("/allocation-plan", response_model=AllocationPlanOut)
def put_allocation_plan(
    payload: AllocationPlanSave,
    period: str | None = Query(default=None),
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> AllocationPlanOut:
    return mm_service.save_allocation_plan(db, ctx.user.id, payload, period_key=period)


@router.put("/opening-balance")
def put_opening_balance(
    payload: OpeningBalanceSet,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return mm_service.set_opening_balance(
        db, ctx.user.id, payload.period_key, payload.amount
    )


# ---------------------------------------------------------------------------
# Preferences, Sync, Goals & Reports
# ---------------------------------------------------------------------------


@router.get("/preferences", response_model=PreferenceOut)
def get_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferenceOut:
    return mm_service.get_preferences_out(db, user.id)


@router.patch("/preferences", response_model=PreferenceOut)
def patch_preferences(
    payload: PreferenceUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> PreferenceOut:
    return mm_service.update_preferences(db, ctx.user.id, payload)


@router.post("/sync", response_model=SyncResultOut)
def post_sync(
    period: str | None = Query(default=None),
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> SyncResultOut:
    return mm_service.sync_from_dworth(db, ctx.user.id, period_key=period)


@router.get("/goals", response_model=GoalsOverviewOut)
def get_goals(
    period: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GoalsOverviewOut:
    return mm_service.get_goals_overview(db, user.id, period_key=period)


@router.get("/reports", response_model=ReportOut)
def get_reports(
    period: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    return mm_service.get_report(db, user.id, period_key=period)
