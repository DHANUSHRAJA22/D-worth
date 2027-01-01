"""Helpers for invoking concurrently-owned financial service interfaces.

The financial calculation modules (ESOP valuation, amortization, net worth and
portfolio metrics) are owned by the financial engineer. The API layer must call
those exact services rather than reimplementing their formulas, but their
modules may not be importable in every deployment/test subset. These helpers
keep the boundary explicit:

* ``import_service_symbol`` lazily imports a service symbol and reports absence
  as ``None`` (callers surface an explicit dependency warning/error rather than
  fabricating a result).
* ``invoke_by_signature`` binds available values to a service function's
  actual parameter names (supporting the documented alias names) so small
  signature naming differences do not break the integration. It never guesses
  values for unknown required parameters; it raises ``TypeError`` instead.
"""

from __future__ import annotations

import importlib
import inspect
from typing import Any, Callable

_MISSING = object()


def import_service_symbol(module_path: str, symbol: str) -> Any | None:
    """Return ``getattr(module, symbol)`` or ``None`` when unavailable."""
    try:
        module = importlib.import_module(module_path)
    except ImportError:
        return None
    return getattr(module, symbol, None)


def invoke_by_signature(
    func: Callable[..., Any],
    candidates: dict[str, Any],
) -> Any:
    """Call ``func`` by matching its parameters against ``candidates``.

    ``candidates`` maps every accepted alias parameter name to a value. For
    example ``{"db": db, "session": db, "settings": settings, "config": settings}``.
    Parameters that have defaults and are absent from ``candidates`` are left
    to their defaults. A required parameter with no candidate raises
    ``TypeError`` so integration gaps are visible instead of silently guessed.
    """
    sig = inspect.signature(func)
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    for param in sig.parameters.values():
        if param.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            continue
        value = candidates.get(param.name, _MISSING)
        if value is _MISSING:
            if param.default is not inspect.Parameter.empty:
                continue
            raise TypeError(
                f"Cannot bind required parameter '{param.name}' of "
                f"{getattr(func, '__name__', func)!r}"
            )
        if param.kind == inspect.Parameter.POSITIONAL_ONLY:
            args.append(value)
        else:
            kwargs[param.name] = value
    return func(*args, **kwargs)


def result_value(result: Any, *names: str, default: Any = None) -> Any:
    """Read a field from a dataclass/model/mapping result by any candidate name."""
    for name in names:
        if isinstance(result, dict) and name in result:
            return result[name]
        if hasattr(result, name):
            return getattr(result, name)
    return default
