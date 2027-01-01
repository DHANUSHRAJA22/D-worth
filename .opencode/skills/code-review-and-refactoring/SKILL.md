---
name: Code Review and Refactoring
description: Review D-worth changes for correctness, regressions, maintainability and safe scope-preserving refactoring with explicit file ownership.
---

# Workflow

1. Read `AGENTS.md`, task acceptance criteria, relevant decisions and the actual diff/current files.
2. Review changed behavior in context, not only changed lines. Check contracts, auth/data ownership, history, provenance, failure states and test coverage.
3. Prioritize findings by severity and cite exact file/line evidence. Separate defects from style suggestions and unresolved product decisions.
4. Check for scope creep, unnecessary dependencies/abstractions, duplicated logic, unsafe migrations, logging of sensitive data, float-based money, stale-value mislabeling and regressions.
5. For refactors, preserve externally visible behavior and write/execute characterization/regression tests before or alongside changes.
6. Respect specialist ownership: review findings are recommendations; the assigned owner makes edits. Never have reviewers and owners modify the same files concurrently.
7. Report tested versus untested behavior and exact executed commands; do not claim a clean review without examining the diff.

# D-worth priority order

Financial correctness and history integrity; security/data isolation; API/data compatibility; user experience/accessibility; maintainability/performance; style.

# References

- [D-worth definition of done](../../../AGENTS.md)
- [OWASP Code Review Guide](https://owasp.org/www-community/controls/Code_Review)
