---
name: PostgreSQL SQLAlchemy
description: Design and review D-worth PostgreSQL schema, SQLAlchemy persistence, Alembic migrations, constraints, indexes, grants and data integrity.
---

# Workflow

1. Read `AGENTS.md`, `docs/database/DATABASE_DESIGN.md`, `docs/decisions/TECHNICAL_DECISIONS.md`, current models and migration history.
2. Assign model/migration edits only to `database-engineer`; service/API contract work has separate owners.
3. Define ownership, nullability, uniqueness, FK, check constraints, indexes and deletion/update semantics before changing schema.
4. Preserve monetary classes/scales in D-017 and use SQLAlchemy `Numeric`/Python `Decimal`; never silently coerce or truncate.
5. Maintain append-only audit controls and split migration-owner/runtime roles. Never place owner credentials in runtime config.
6. Assess lock duration, backfill, migration ordering, downgrade safety, data loss and application compatibility. Ask before destructive or irreversible behavior.
7. Test upgrade and safe downgrade/recovery against a disposable database; inspect grants and constraints; report exact commands/results.

# D-worth constraints

Never run reset/drop or destructive SQL against a user/non-test database. No PostgreSQL MCP server or DB-owner credentials for agents. Preserve transaction history and user isolation.

# References

- [PostgreSQL docs](https://www.postgresql.org/docs/)
- [SQLAlchemy docs](https://docs.sqlalchemy.org/)
- [Alembic docs](https://alembic.sqlalchemy.org/)
- [D-worth database design](../../../docs/database/DATABASE_DESIGN.md)
