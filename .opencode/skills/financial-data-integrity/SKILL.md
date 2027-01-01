---
name: Financial Data Integrity
description: Preserve D-worth decimal precision, transaction history, multi-currency provenance, stale/partial valuation semantics and independently verifiable financial data.
---

# Workflow

1. Read `AGENTS.md`, relevant product/database/decision docs and the owning service/schema/tests.
2. Route financial formula semantics and valuation implementation to `financial-engineer`; route schema to `database-engineer`; request separate QA verification.
3. Trace each amount from input/provider/manual entry through persistence, API serialization and UI display. Record units, currency, source, timestamp/as-of and freshness.
4. Use `Decimal` only for authoritative arithmetic, the D-017 scales and accepted rounding boundaries. Never use float or silently truncate.
5. Preserve immutable correction/supersession/history and audit behavior; do not overwrite historical transactions or valuations silently.
6. Apply D-019 exactly: stale values are flagged and included; unpriced/unconvertible positions are excluded with warnings and partial-total status.
7. Construct independent test vectors with hand-derived expected values; cover rounding, boundaries, missing/stale values, currencies and invalid inputs as relevant.
8. Confirm frontend only formats server results and never computes authoritative portfolio totals.

# Stop conditions

Ask the user when policy, tax treatment, provider rules, FX carry-forward, corporate action, asset classification or return methodology is unresolved. Do not infer it from code alone.

# References

- [D-worth technical decisions](../../../docs/decisions/TECHNICAL_DECISIONS.md)
- [D-worth database design](../../../docs/database/DATABASE_DESIGN.md)
- [Python Decimal](https://docs.python.org/3/library/decimal.html)
