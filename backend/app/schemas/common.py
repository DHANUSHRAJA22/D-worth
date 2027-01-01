from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BeforeValidator, PlainSerializer

from app.core.decimals import ensure_decimal


def _reject_float(value: Any) -> Any:
    if isinstance(value, float):
        raise ValueError("Floating-point numbers are not accepted; send a decimal string")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite decimal is not allowed")
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        try:
            dec = Decimal(value.strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Invalid decimal value") from exc
        if not dec.is_finite():
            raise ValueError("Non-finite decimal is not allowed")
        return dec
    raise ValueError("A decimal string is required")


DecimalInput = Annotated[Decimal, BeforeValidator(_reject_float)]


def _decimal_to_str(value: Decimal) -> str:
    return format(ensure_decimal(value), "f")


DecimalStr = Annotated[Decimal, PlainSerializer(_decimal_to_str, return_type=str, when_used="json")]
OptionalDecimalStr = Annotated[
    Decimal | None, PlainSerializer(lambda v: None if v is None else _decimal_to_str(v), return_type=str | None, when_used="json")
]
