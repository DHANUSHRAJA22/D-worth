"""In-memory CSV and XLSX readers for broker portfolio exports.

Security & hygiene invariants:
- Zero temporary files written to disk; all decoding and decryption happen in ``BytesIO``.
- Strict 5 MB upload limit and magic-byte verification (rejects disguised binaries).
- Passwords for encrypted Groww/broker ``.xlsx`` workbooks are NEVER logged, stored,
  or echoed in error messages.
- Preamble scanner locates the real header row within the first 30 rows so broker
  title/client-ID metadata rows above the table are skipped cleanly.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import msoffcrypto
import openpyxl

from app.core.errors import AppError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PREAMBLE_SCAN_ROWS = 30
MAX_READ_ROWS = 1000  # hard cap before broker parser applies its 500-row commit cap

_ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06")
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# Normalized header tokens that strongly indicate a real broker table header row.
_KNOWN_HEADER_TOKENS = frozenset(
    {
        "symbol",
        "tradingsymbol",
        "stock_name",
        "scheme_name",
        "ticker",
        "us_stock",
        "pair",
        "isin",
        "quantity",
        "qty",
        "units",
        "shares",
        "quantity_available",
        "executed",
        "price",
        "average_price",
        "avg_price",
        "average_buy_price",
        "avg_cost",
        "avg_cost_usd",
        "unit_price",
        "nav",
        "average_nav",
        "trade_date",
        "execution_date",
        "execution_date_and_time",
        "order_execution_time",
        "date_utc",
        "transaction_date",
        "date",
        "side",
        "trade_type",
        "type",
        "action",
        "order_status",
        "exchange",
    }
)


@dataclass(frozen=True)
class TabularDataset:
    headers: list[str]  # normalized header names
    rows: list[tuple[int, dict[str, str]]]  # (1-indexed original row number, normalized row dict)
    file_kind: str  # "csv" | "xlsx"
    sheet_name: str | None = None


def norm_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _cell_to_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        # openpyxl yields Python floats for numeric cells; format without scientific notation
        # and let the downstream Decimal parser handle exactness.
        return f"{value:.10f}".rstrip("0").rstrip(".") or "0"
    return str(value).strip()


def _header_score(cells: list[str]) -> int:
    non_empty = [c for c in cells if c.strip()]
    if len(non_empty) < 2:
        return 0
    normed = {norm_header(c) for c in non_empty if c.strip()}
    return len(normed & _KNOWN_HEADER_TOKENS)


def _extract_table(raw_rows: list[list[str]], *, file_kind: str, sheet_name: str | None = None) -> TabularDataset:
    if not raw_rows:
        raise AppError(422, "validation_error", "Uploaded file has no rows")

    scan_limit = min(len(raw_rows), MAX_PREAMBLE_SCAN_ROWS)
    best_idx = -1
    best_score = 0
    for idx in range(scan_limit):
        score = _header_score(raw_rows[idx])
        if score > best_score:
            best_score = score
            best_idx = idx

    # Require at least 2 recognized column headers when matching broker tables;
    # otherwise fall back to the first row with >= 2 non-empty cells (generic CSV).
    if best_idx < 0 or best_score < 2:
        for idx in range(scan_limit):
            if sum(1 for c in raw_rows[idx] if c.strip()) >= 2:
                best_idx = idx
                break
    if best_idx < 0:
        raise AppError(422, "validation_error", "Could not locate a valid header row in the uploaded file")

    raw_headers = raw_rows[best_idx]
    headers: list[str] = [norm_header(h) for h in raw_headers]
    if not any(headers):
        raise AppError(422, "validation_error", "Header row is empty")

    data_rows: list[tuple[int, dict[str, str]]] = []
    for offset, row_vals in enumerate(raw_rows[best_idx + 1 :], start=best_idx + 2):
        if len(data_rows) >= MAX_READ_ROWS:
            break
        row_dict: dict[str, str] = {}
        for col_idx, key in enumerate(headers):
            if not key:
                continue
            val = row_vals[col_idx].strip() if col_idx < len(row_vals) else ""
            # Keep the first non-empty value if a file contains duplicate column names.
            if key not in row_dict or (not row_dict[key] and val):
                row_dict[key] = val
        if any(row_dict.values()):
            data_rows.append((offset, row_dict))

    return TabularDataset(
        headers=[h for h in headers if h],
        rows=data_rows,
        file_kind=file_kind,
        sheet_name=sheet_name,
    )


def read_csv_bytes(data: bytes) -> TabularDataset:
    if not data:
        raise AppError(422, "validation_error", "CSV file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError(422, "validation_error", "Uploaded file exceeds the 5 MB limit")
    # Reject disguised binary files containing null bytes.
    if b"\x00" in data[:4096]:
        raise AppError(422, "validation_error", "File does not appear to be valid CSV text")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1", errors="replace")
    return read_csv_text(text)


def read_csv_text(csv_text: str) -> TabularDataset:
    cleaned = csv_text.lstrip("\ufeff")
    if not cleaned.strip():
        raise AppError(422, "validation_error", "CSV content is empty")
    reader = csv.reader(io.StringIO(cleaned))
    raw_rows: list[list[str]] = []
    for row in reader:
        if len(raw_rows) >= MAX_READ_ROWS + MAX_PREAMBLE_SCAN_ROWS:
            break
        raw_rows.append([cell.strip() for cell in row])
    return _extract_table(raw_rows, file_kind="csv")


def _decrypt_xlsx_if_needed(data: bytes, password: str | None) -> io.BytesIO:
    buf = io.BytesIO(data)
    if data.startswith(_OLE2_MAGIC):
        if not password:
            raise AppError(
                422,
                "password_required",
                "This Excel file is password-protected (Groww exports typically use your uppercase PAN).",
            )
        decrypted = io.BytesIO()
        try:
            office_file = msoffcrypto.OfficeFile(buf)
            if not office_file.is_encrypted():
                raise AppError(
                    422,
                    "validation_error",
                    "Unsupported legacy .xls binary format; export as .xlsx or .csv",
                )
            office_file.load_key(password=password)
            office_file.decrypt(decrypted)
        except AppError:
            raise
        except Exception as exc:  # noqa: BLE001 - never echo password or crypto internals
            raise AppError(
                422,
                "invalid_password",
                "Unable to decrypt the Excel workbook with the provided password.",
            ) from exc
        decrypted.seek(0)
        return decrypted

    if not data.startswith(_ZIP_MAGICS):
        raise AppError(
            422,
            "validation_error",
            "File is not a valid .xlsx workbook.",
        )
    buf.seek(0)
    return buf


def read_xlsx_bytes(data: bytes, *, password: str | None = None) -> TabularDataset:
    if not data:
        raise AppError(422, "validation_error", "Excel file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError(422, "validation_error", "Uploaded file exceeds the 5 MB limit")

    stream = _decrypt_xlsx_if_needed(data, password)
    try:
        wb = openpyxl.load_workbook(stream, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - never leak internal parser tracebacks
        raise AppError(
            422,
            "validation_error",
            "Unable to read Excel workbook. Ensure it is a valid .xlsx file.",
        ) from exc

    best_dataset: TabularDataset | None = None
    best_score = -1
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            raw_rows: list[list[str]] = []
            for row in ws.iter_rows(values_only=True):
                if len(raw_rows) >= MAX_READ_ROWS + MAX_PREAMBLE_SCAN_ROWS:
                    break
                raw_rows.append([_cell_to_str(cell) for cell in row])
            if not any(any(cell for cell in r) for r in raw_rows):
                continue
            try:
                ds = _extract_table(raw_rows, file_kind="xlsx", sheet_name=sheet_name)
            except AppError:
                continue
            score = _header_score(ds.headers)
            if score > best_score or (score == best_score and best_dataset is None):
                best_score = score
                best_dataset = ds
    finally:
        wb.close()

    if best_dataset is None:
        raise AppError(422, "validation_error", "Excel workbook does not contain a readable holdings or trade table")
    return best_dataset


def read_import_file(data: bytes, *, filename: str | None, password: str | None = None) -> TabularDataset:
    """Dispatch to CSV or XLSX reader using file extension and magic bytes."""
    ext = ""
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[-1].strip().lower()

    if ext == "xlsx" or data.startswith(_ZIP_MAGICS) or data.startswith(_OLE2_MAGIC):
        return read_xlsx_bytes(data, password=password)
    if ext == "pdf":
        raise AppError(
            422,
            "validation_error",
            "PDF statements (such as CAS PDFs) are not supported yet. Please export as .xlsx or .csv.",
        )
    if ext in ("csv", "txt", ""):
        return read_csv_bytes(data)
    raise AppError(
        422,
        "validation_error",
        f"Unsupported file type '.{ext}'. Please upload a .csv or .xlsx file.",
    )
