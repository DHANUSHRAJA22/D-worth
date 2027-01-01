---
name: FastAPI Backend Engineering
description: Implement D-worth Python/FastAPI endpoints, Pydantic contracts, service logic, authentication and provider adapters within approved architecture.
---

# Workflow

1. Read `AGENTS.md`, `docs/architecture/SYSTEM_ARCHITECTURE.md`, the relevant API/service code and accepted decisions.
2. Resolve ambiguous product/security/financial behavior before implementation; use Context7 for version-sensitive FastAPI/Pydantic APIs.
3. Keep routes thin; validate with Pydantic; put business logic in services; use typed errors and consistent response contracts.
4. Enforce owner-scoped authorization and the approved session, CSRF, audit and rate-limit requirements.
5. Use `Decimal` for monetary values and string serialization; keep formula ownership with `financial-engineer` and persistence models/migrations with `database-engineer`.
6. Preserve fixture-only scope unless an approved decision changes it. Validate provider inputs and preserve provenance.
7. Add/run focused Pytest API/service/integration tests in an isolated test database; report exact commands/results.

# D-worth constraints

No database schema/migration edits unless separately assigned to database engineering. No authoritative financial formula changes outside the finance owner. Never log credentials, session tokens or password hashes. Do not add registration, trading or real provider behavior without approval.

# References

- [FastAPI docs](https://fastapi.tiangolo.com/)
- [Pydantic docs](https://docs.pydantic.dev/)
- [D-worth system architecture](../../../docs/architecture/SYSTEM_ARCHITECTURE.md)
