"""Decimal precision and rounding helpers (D-017 / O-01).

All financial paths use Python ``Decimal`` with bounded, per-semantic-class
precision. Floats are rejected. ``ROUND_HALF_UP`` is the general application
rounding baseline applied at persistence/display boundaries; tax and
provider-specific rules are governed by their own documented decisions.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

# Per-semantic-class (precision, scale) per accepted decision D-017.
MONEY_PRECISION, MONEY_SCALE = 20, 4
PRICE_PRECISION, PRICE_SCALE = 20, 6
QUANTITY_PRECISION, QUANTITY_SCALE = 24, 8
FX_PRECISION, FX_SCALE = 24, 10
RATIO_PRECISION, RATIO_SCALE = 20, 10

_QUANT = {
    "money": Decimal("0.0001"),
    "price": Decimal("0.000001"),
    "quantity": Decimal("0.00000001"),
    "fx": Decimal("0.0000000001"),
    "ratio": Decimal("0.0000000001"),
}

_BOUNDS = {
    "money": (MONEY_PRECISION, MONEY_SCALE),
    "price": (PRICE_PRECISION, PRICE_SCALE),
    "quantity": (QUANTITY_PRECISION, QUANTITY_SCALE),
    "fx": (FX_PRECISION, FX_SCALE),
    "ratio": (RATIO_PRECISION, RATIO_SCALE),
}


class PrecisionError(ValueError):
    """Raised when a value cannot be stored without truncation or overflow."""


def ensure_decimal(value: Decimal | int | str) -> Decimal:
    """Convert an exact numeric input to Decimal; floats are forbidden."""
    if isinstance(value, float):
        raise TypeError("Floating-point values are not permitted in financial paths")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, (int, str)):
        try:
            result = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise PrecisionError(f"Invalid decimal value: {value!r}") from exc
    else:
        raise TypeError(f"Unsupported numeric type: {type(value).__name__}")
    if not result.is_finite():
        raise PrecisionError("Non-finite decimal values are not permitted")
    return result


def quantize_half_up(value: Decimal | int | str, kind: str) -> Decimal:
    """Quantize to a semantic class scale using ROUND_HALF_UP."""
    dec = ensure_decimal(value)
    if kind not in _QUANT:
        raise ValueError(f"Unknown numeric class: {kind}")
    quantized = dec.quantize(_QUANT[kind], rounding=ROUND_HALF_UP)
    return quantized


def fits_numeric(value: Decimal | int | str, kind: str) -> bool:
    """Return True if value fits the declared NUMERIC(precision, scale) without
    rounding or truncation."""
    dec = ensure_decimal(value)
    precision, scale = _BOUNDS[kind]
    normalized = dec.normalize() if dec != 0 else Decimal(0)
    exponent = normalized.as_tuple().exponent
    if not isinstance(exponent, int):
        return False
    if exponent < -scale:
        return False
    integer_digits = max(len(normalized.as_tuple().digits) - max(scale, -exponent), 0)
    # Number of digits left of the decimal point in the unscaled form.
    if normalized != 0:
        digits = normalized.as_tuple().digits
        point_position = len(digits) + exponent
        integer_digits = max(point_position, 0)
    else:
        integer_digits = 0
    return integer_digits <= (precision - scale)


def validate_numeric(value: Decimal | int | str, kind: str, *, field: str = "value") -> Decimal:
    """Validate that a provider/user value fits without truncation; raise
    PrecisionError otherwise. Never silently truncates."""
    dec = ensure_decimal(value)
    if not fits_numeric(dec, kind):
        precision, scale = _BOUNDS[kind]
        raise PrecisionError(
            f"{field} does not fit NUMERIC({precision},{scale}); refusing to truncate or round"
        )
    return dec


def quantize_for_storage(value: Decimal | int | str, kind: str, *, field: str = "value") -> Decimal:
    """Quantize a derived value at the persistence boundary using ROUND_HALF_UP
    and ensure the result fits the declared storage type."""
    quantized = quantize_half_up(value, kind)
    if not fits_numeric(quantized, kind):
        precision, scale = _BOUNDS[kind]
        raise PrecisionError(
            f"{field} overflows NUMERIC({precision},{scale}) after rounding"
        )
    return quantized


def format_decimal(value: Decimal, places: int = 2) -> str:
    """Display formatting (half-up) for monetary output; returns a string."""
    quant = Decimal(1).scaleb(-places)
    return format(ensure_decimal(value).quantize(quant, rounding=ROUND_HALF_UP), "f")
