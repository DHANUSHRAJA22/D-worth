"""Benchmark comparison engine (Phase 3).

Compares portfolio returns against user-selected benchmark indices using
documented methodology. Benchmark data is sourced from free, official
providers where available; indices without a verified free source are
marked unsupported rather than fabricating data.

Supported benchmarks (free tier, pending O-17/O-05 decisions):
- S&P 500 (^GSPC) — via Finnhub/Twelve Data US market data
- Gold (XAU) — via GoldAPI free tier or Twelve Data commodities
- NIFTY 50 (^NSEI) — Open decision; no verified free source yet

All benchmark prices carry source/as_of/freshness provenance.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Sequence

from app.core.errors import AppError
from app.core.decimals import Decimal as _Decimal
from app.services.analytics import twr


ZERO = _Decimal("0")
ONE = _Decimal("1")
HUNDRED = _Decimal("100")


class BenchmarkError(AppError):
    """Raised when benchmark data is unavailable or unsupported."""


class BenchmarkUnsupported(BenchmarkError):
    """Raised when a benchmark has no verified free data source."""


# Benchmark registry: code -> (name, source, is_supported, description)
BENCHMARK_REGISTRY: dict[str, dict] = {
    "SP500": {
        "name": "S&P 500",
        "source": "Finnhub/Twelve Data (US market data)",
        "supported": True,
        "description": "US large-cap equity index (Finnhub/Twelve Data free tier)",
    },
    "GOLD": {
        "name": "Gold (XAUUSD)",
        "source": "Twelve Data commodities / GoldAPI (free tier)",
        "supported": True,
        "description": "Gold spot price in USD per troy ounce",
    },
    "NIFTY50": {
        "name": "NIFTY 50",
        "source": "None verified (NSE India official API pending review)",
        "supported": False,
        "description": "Indian large-cap equity index — no verified free source yet",
    },
}


def get_benchmark_registry() -> dict[str, dict]:
    """Return the benchmark registry with support status."""
    return dict(BENCHMARK_REGISTRY)


def is_benchmark_supported(code: str) -> bool:
    """Check whether a benchmark code has a verified free data source."""
    return BENCHMARK_REGISTRY.get(code, {}).get("supported", False)


def validate_benchmark_code(code: str) -> None:
    """Validate that a benchmark code exists and is supported."""
    if code not in BENCHMARK_REGISTRY:
        raise BenchmarkError(422, "unsupported_benchmark", f"Unknown benchmark: {code}")
    if not BENCHMARK_REGISTRY[code]["supported"]:
        raise BenchmarkUnsupported(
            422,
            "benchmark_unsupported",
            f"Benchmark {code} has no verified free data source. "
            f"Source claim: {BENCHMARK_REGISTRY[code]['source']}",
        )


# ---------------------------------------------------------------------------
# Growth of ₹10,000 comparison
# ---------------------------------------------------------------------------


def growth_comparison(
    portfolio_values: Sequence[Decimal],
    benchmark_values: Sequence[Decimal],
    base_amount: Decimal = Decimal("10000"),
) -> list[tuple[Decimal, Decimal]]:
    """Compare portfolio vs benchmark growth of a base amount.

    Both series must cover the same dates in the same order. Each value is
    scaled so that the first value equals ``base_amount``.

    Returns list of (portfolio_growth, benchmark_growth) pairs.
    """
    if len(portfolio_values) != len(benchmark_values):
        raise AppError(
            422,
            "validation_error",
            "Portfolio and benchmark series must have equal length",
        )
    if len(portfolio_values) < 2:
        raise AppError(
            422,
            "validation_error",
            "At least two points required for comparison",
        )

    p0 = portfolio_values[0]
    b0 = benchmark_values[0]
    if p0 <= ZERO or b0 <= ZERO:
        raise AppError(
            422,
            "validation_error",
            "Initial values must be positive",
        )

    results: list[tuple[Decimal, Decimal]] = []
    for pv, bv in zip(portfolio_values, benchmark_values):
        portfolio_growth = base_amount * pv / p0
        benchmark_growth = base_amount * bv / b0
        results.append((portfolio_growth, benchmark_growth))

    return results


# ---------------------------------------------------------------------------
# Relative performance
# ---------------------------------------------------------------------------


def relative_performance(
    portfolio_return: Decimal,
    benchmark_return: Decimal,
) -> Decimal:
    """Compute portfolio outperformance/underperformance vs benchmark.

    Returns portfolio_return - benchmark_return (positive = outperformance).
    """
    return portfolio_return - benchmark_return


# ---------------------------------------------------------------------------
# TWR-based benchmark comparison
# ---------------------------------------------------------------------------


def compare_twr(
    portfolio_sub_returns: Sequence[Decimal],
    benchmark_sub_returns: Sequence[Decimal],
) -> dict[str, Decimal]:
    """Compare portfolio TWR vs benchmark TWR over aligned sub-periods.

    Both sequences must have equal length (same sub-period boundaries).
    """
    if len(portfolio_sub_returns) != len(benchmark_sub_returns):
        raise AppError(
            422,
            "validation_error",
            "Portfolio and benchmark sub-period series must align",
        )

    portfolio_twr = twr.compute_twr(portfolio_sub_returns)
    benchmark_twr = twr.compute_twr(benchmark_sub_returns)

    return {
        "portfolio_twr": portfolio_twr,
        "benchmark_twr": benchmark_twr,
        "relative_performance": relative_performance(portfolio_twr, benchmark_twr),
    }
