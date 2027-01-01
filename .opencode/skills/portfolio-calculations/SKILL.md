---
name: Portfolio Calculations
description: Define and independently verify D-worth portfolio valuation, average cost, realized/unrealized P&L, returns, FX, dividends and allocation formulas.
---

# Portfolio calculation standards

Invoke for any formula, valuation, return, P&L, allocation, FX, dividend, transaction-cost or rounding behavior. Pair implementation with the `financial-engineer`; ask before interpreting unresolved decisions.

## Workflow

1. Read `AGENTS.md`, `docs/PRD.md`, `docs/database/DATABASE_DESIGN.md`, and `docs/decisions/TECHNICAL_DECISIONS.md`; identify the accepted decision governing the calculation.
2. Define the financial quantity, population, dates, currency, inputs/units, exclusions and sign conventions. Do not select a tax or return methodology without approval.
3. Write the formula and a hand-worked independent example before implementation. Distinguish market value from cost basis and realized from unrealized results.
4. Identify precision and rounding boundaries using D-017; compute with `Decimal`, avoid floats, and sum before rounding once where the accepted policy requires it.
5. Define missing, stale, partial, negative/zero, multi-currency and corporate-action behavior from approved decisions; raise unresolved rules instead of guessing.
6. Add tests whose expected values come from an independent derivation/oracle, not from production code. Include edge cases and reproducible test vectors.
7. Report formula, assumptions, examples, files, tests actually run and open decisions.

## D-worth constraints

- D-017 establishes per-class `NUMERIC` scales and `Decimal` arithmetic; do not silently truncate or round at arbitrary intermediate steps.
- D-019 keeps stale values included with warnings; unpriced/unconvertible positions are excluded and make the total partial. Preserve source, freshness and as-of.
- A single implementation is not its own verification. Keep independent golden vectors and explain their derivation.
- Do not implement trading or order execution.

## References

- [D-worth technical decisions](../../../docs/decisions/TECHNICAL_DECISIONS.md)
- [D-worth database design](../../../docs/database/DATABASE_DESIGN.md)
- [Python Decimal](https://docs.python.org/3/library/decimal.html)
