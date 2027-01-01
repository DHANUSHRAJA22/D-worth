"""Portfolio import API routes (Zerodha, Groww, INDmoney, Binance, Generic).

Supports both JSON CSV paste (``/preview``, ``/commit``) and multipart file upload
for ``.csv`` and ``.xlsx`` exports (``/preview-file``, ``/commit-file``), including
optional in-memory decryption for password-protected Groww workbooks.
Passwords and raw file bytes are never logged or persisted.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.errors import AppError
from app.models.identity import User
from app.schemas.imports import (
    ImportCommitOut,
    ImportFormat,
    ImportPreviewOut,
    ImportPreviewRequest,
)
from app.services.csv_import import (
    commit_csv_import,
    commit_uploaded_file,
    parse_csv_preview,
    preview_uploaded_file,
)
from app.services.import_readers import MAX_UPLOAD_BYTES

router = APIRouter(
    prefix="/imports", tags=["imports"], dependencies=[Depends(enforce_csrf)]
)

_ALLOWED_FORMATS = {"auto", "generic", "zerodha", "groww", "indmoney", "binance"}


def _validate_format(raw: str) -> ImportFormat:
    val = raw.strip().lower()
    if val not in _ALLOWED_FORMATS:
        raise AppError(422, "validation_error", f"Unsupported import format: {raw!r}")
    return val  # type: ignore[return-value]


async def _read_bounded_upload(upload: UploadFile) -> bytes:
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError(422, "validation_error", "Uploaded file exceeds the 5 MB limit")
    if not data:
        raise AppError(422, "validation_error", "Uploaded file is empty")
    return data


@router.post("/preview", response_model=ImportPreviewOut)
def preview_import(
    payload: ImportPreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportPreviewOut:
    """Parse and validate pasted broker CSV text with zero database writes."""
    return parse_csv_preview(
        db,
        user,
        csv_text=payload.csv_text,
        source_format=payload.source_format,
        default_trade_date=payload.default_trade_date,
    )


@router.post("/commit", response_model=ImportCommitOut)
def commit_import(
    payload: ImportPreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportCommitOut:
    """Idempotently import validated rows from pasted broker CSV text."""
    return commit_csv_import(
        db,
        user,
        csv_text=payload.csv_text,
        source_format=payload.source_format,
        default_trade_date=payload.default_trade_date,
    )


@router.post("/preview-file", response_model=ImportPreviewOut)
async def preview_import_file(
    file: UploadFile = File(...),
    source_format: str = Form(default="auto"),
    password: str | None = Form(default=None),
    default_trade_date: date | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportPreviewOut:
    """Parse and validate an uploaded .csv or .xlsx export with zero DB writes."""
    fmt = _validate_format(source_format)
    data = await _read_bounded_upload(file)
    return preview_uploaded_file(
        db,
        user,
        data=data,
        filename=file.filename,
        source_format=fmt,
        password=password or None,
        default_trade_date=default_trade_date,
    )


@router.post("/commit-file", response_model=ImportCommitOut)
async def commit_import_file(
    file: UploadFile = File(...),
    source_format: str = Form(default="auto"),
    password: str | None = Form(default=None),
    default_trade_date: date | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportCommitOut:
    """Idempotently import validated rows from an uploaded .csv or .xlsx export."""
    fmt = _validate_format(source_format)
    data = await _read_bounded_upload(file)
    return commit_uploaded_file(
        db,
        user,
        data=data,
        filename=file.filename,
        source_format=fmt,
        password=password or None,
        default_trade_date=default_trade_date,
    )
