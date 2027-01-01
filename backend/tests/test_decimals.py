from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.core.decimals import (
    PrecisionError,
    ensure_decimal,
    fits_numeric,
    quantize_for_storage,
    quantize_half_up,
    validate_numeric,
)
from app.schemas.valuation import ValuationOut


def test_ensure_decimal_rejects_float_and_non_finite():
    with pytest.raises(TypeError):
        ensure_decimal(1.5)  # type: ignore[arg-type]
    with pytest.raises(PrecisionError):
        ensure_decimal("NaN")
    with pytest.raises(PrecisionError):
        ensure_decimal("Infinity")


def test_scale_limits_per_class():
    # money (20,4): 16 integer digits, 4 decimals
    assert fits_numeric(Decimal("9999999999999999.9999"), "money")
    assert not fits_numeric(Decimal("10000000000000000"), "money")  # overflow
    assert not fits_numeric(Decimal("1.12345"), "money")  # over-scale
    # prices (20,6)
    assert fits_numeric(Decimal("99999999999999.999999"), "price")
    assert not fits_numeric(Decimal("1.1234567"), "price")
    # quantities (24,8)
    assert fits_numeric(Decimal("9999999999999999.99999999"), "quantity")
    assert not fits_numeric(Decimal("1.123456789"), "quantity")
    # fx (24,10)
    assert fits_numeric(Decimal("99999999999999.9999999999"), "fx")
    assert not fits_numeric(Decimal("1.12345678901"), "fx")
    # ratios (20,10)
    assert fits_numeric(Decimal("9999999999.9999999999"), "ratio")


def test_validate_numeric_never_truncates_or_rounds():
    with pytest.raises(PrecisionError):
        validate_numeric("10.12345", "money")
    with pytest.raises(PrecisionError):
        validate_numeric("10000000000000000", "money")
    with pytest.raises(PrecisionError):
        validate_numeric("-", "money")
    # exact values are accepted unchanged
    assert validate_numeric("10.1234", "money") == Decimal("10.1234")


def test_quantize_half_up_ties():
    from app.core.decimals import format_decimal

    assert format_decimal("2.505", 2) == "2.51"
    assert format_decimal("2.515", 2) == "2.52"
    assert format_decimal("-1.005", 2) == "-1.01"
    assert quantize_half_up("1.23445", "money") == Decimal("1.2345")
    assert quantize_half_up("1.23444", "money") == Decimal("1.2344")
    assert quantize_half_up("-1.23445", "money") == Decimal("-1.2345")
    # display-level halving of exact ties
    assert quantize_half_up("0.005", "money") == Decimal("0.0050")


def test_quantize_for_storage_detects_overflow():
    with pytest.raises(PrecisionError):
        quantize_for_storage("99999999999999999.9999", "money")
    ok = quantize_for_storage("1.00005", "money")
    assert ok == Decimal("1.0001")


def test_sum_then_round_once_differs_from_per_item_rounding():
    # Three equal values each with a half-cent at the 4th decimal place.
    values = [Decimal("0.00005")] * 3
    rounded_each = sum(quantize_half_up(v, "money") for v in values)
    rounded_once = quantize_for_storage(sum(values), "money")
    assert rounded_each == Decimal("0.0003")  # 3 x 0.0001
    assert rounded_once == Decimal("0.0002")  # 0.00015 -> half-up 0.0002


def test_decimal_serialized_as_string_in_api_model():
    model = ValuationOut(
        generated_at="2026-12-29T00:00:00Z",  # type: ignore[arg-type]
        valuation_date="2026-12-29",  # type: ignore[arg-type]
        total_inr=Decimal("1234.5000"),
        total_is_partial=False,
        unpriced_count=0,
        unconvertible_count=0,
        warnings=[],
        positions=[],
    )
    payload = model.model_dump(mode="json")
    assert payload["total_inr"] == "1234.5000"
    assert isinstance(payload["total_inr"], str)


def test_financial_modules_have_no_float_arithmetic_or_round_calls():
    """Static guard: financial paths never call float(...) or round(...)."""
    import ast

    backend = Path(__file__).resolve().parents[1] / "app"
    guarded = [
        backend / "core" / "decimals.py",
        backend / "services" / "analytics" / "xirr.py",
        backend / "services" / "valuation.py",
        backend / "services" / "ingestion.py",
        backend / "services" / "manual_valuation.py",
        backend / "schemas" / "common.py",
        backend / "schemas" / "manual.py",
        backend / "schemas" / "valuation.py",
    ]
    offenders: list[str] = []
    for path in guarded:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in ("float", "round"):
                    offenders.append(
                        f"{path.name}: {node.func.id}() at line {node.lineno}"
                    )
    assert offenders == [], (
        f"Floating-point operations found in financial modules: {offenders}"
    )
