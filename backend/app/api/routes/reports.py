"""Phase 5 report API routes.

Every report reuses the backend calculation services (valuation, cost_basis,
analytics, tax). CSV export is always available; Excel/PDF are deferred when
their libraries are not installed.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_app_settings, get_current_user, get_db
from app.core.config import Settings
from app.core.errors import AppError
from app.models.identity import User
from app.schemas.reports import (
    AssetAllocationReportOut,
    BenchmarkReportOut,
    DividendIncomeReportOut,
    ExportOut,
    HoldingsReportOut,
    PnlReportOut,
    ReportFormatRequest,
    ReportRangeRequest,
    TaxReportOut,
    TransactionReportOut,
    XirrTwrReportOut,
)
from app.services.reports import (
    generate_asset_allocation_report,
    generate_benchmark_report,
    generate_dividend_income_report,
    generate_holdings_report,
    generate_portfolio_report,
    generate_realized_pnl_report,
    generate_transaction_report,
    generate_unrealized_pnl_report,
    generate_xirr_twr_report,
    generate_tax_report,
    export_csv,
    export_excel,
    export_pdf,
)

router = APIRouter(
    prefix="/reports", tags=["reports"], dependencies=[Depends(enforce_csrf)]
)


# ---------------------------------------------------------------------------
# Report generation endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/portfolio",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_portfolio(
    payload: ReportRangeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_portfolio_report(
        db,
        settings,
        user,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portfolio_id=payload.portfolio_id,
    )


@router.post(
    "/holdings",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_holdings(
    portfolio_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_holdings_report(db, settings, user, portfolio_id=portfolio_id)


@router.post(
    "/transactions",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_transactions(
    payload: ReportRangeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_transaction_report(
        db,
        user,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portfolio_id=payload.portfolio_id,
    )


@router.post(
    "/realized-pnl",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_realized_pnl(
    payload: ReportRangeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_realized_pnl_report(
        db,
        user,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portfolio_id=payload.portfolio_id,
    )


@router.post(
    "/unrealized-pnl",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_unrealized_pnl(
    portfolio_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_unrealized_pnl_report(db, settings, user, portfolio_id=portfolio_id)


@router.post(
    "/xirr-twr",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_xirr_twr(
    payload: ReportRangeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_xirr_twr_report(
        db,
        settings,
        user,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portfolio_id=payload.portfolio_id,
    )


@router.post(
    "/dividend-income",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_dividend_income(
    payload: ReportRangeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_dividend_income_report(
        db,
        user,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portfolio_id=payload.portfolio_id,
    )


@router.post(
    "/asset-allocation",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_asset_allocation(
    portfolio_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_asset_allocation_report(
        db, settings, user, portfolio_id=portfolio_id
    )


@router.post(
    "/benchmark",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_benchmark(
    payload: ReportRangeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_benchmark_report(
        db,
        settings,
        user,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portfolio_id=payload.portfolio_id,
    )


@router.post(
    "/tax",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
def report_tax(
    financial_year: str = Query(..., description="India financial year, e.g. 2025-26"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return generate_tax_report(db, user, financial_year=financial_year)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


_FORMAT_CONTENT_TYPE = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


@router.post(
    "/export/{report_type}",
    status_code=status.HTTP_200_OK,
)
def export_report(
    report_type: str,
    payload: ReportFormatRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
) -> Response:
    """Generate a report and export it in the requested format.

    CSV is always available. Excel (xlsx) and PDF require ``openpyxl`` /
    ``reportlab`` respectively and return 501 when absent.
    """
    # Generate the underlying report using the default (full-history) scope.
    if report_type == "portfolio":
        report = generate_portfolio_report(db, settings, user)
    elif report_type == "holdings":
        report = generate_holdings_report(db, settings, user)
    elif report_type == "transactions":
        report = generate_transaction_report(db, user)
    elif report_type == "realized-pnl":
        report = generate_realized_pnl_report(db, user)
    elif report_type == "unrealized-pnl":
        report = generate_unrealized_pnl_report(db, settings, user)
    elif report_type == "xirr-twr":
        report = generate_xirr_twr_report(db, settings, user)
    elif report_type == "dividend-income":
        report = generate_dividend_income_report(db, user)
    elif report_type == "asset-allocation":
        report = generate_asset_allocation_report(db, settings, user)
    elif report_type == "benchmark":
        report = generate_benchmark_report(db, settings, user)
    elif report_type == "tax":
        raise AppError(
            422, "validation_error", "Tax report export requires financial_year"
        )
    else:
        raise AppError(404, "not_found", f"Unknown report type: {report_type}")

    fmt = payload.format
    filename = f"{report_type}.{fmt}"
    if fmt == "csv":
        content = export_csv(report, filename=filename)
        return Response(
            content=content,
            media_type=_FORMAT_CONTENT_TYPE["csv"],
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    if fmt == "xlsx":
        content = export_excel(report, filename=filename)
        return Response(
            content=content,
            media_type=_FORMAT_CONTENT_TYPE["xlsx"],
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    if fmt == "pdf":
        content = export_pdf(report, filename=filename)
        return Response(
            content=content,
            media_type=_FORMAT_CONTENT_TYPE["pdf"],
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    raise AppError(422, "validation_error", f"Unsupported export format: {fmt}")


__all__ = ["router"]
