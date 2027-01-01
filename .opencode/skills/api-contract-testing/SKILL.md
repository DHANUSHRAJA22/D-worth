---
name: API Contract Testing
description: Verify D-worth FastAPI/Pydantic request-response contracts, error envelopes, authorization and typed frontend client compatibility.
---

# Workflow

1. Read `AGENTS.md`, route/schema code, OpenAPI/API docs, typed frontend API client and existing contract tests.
2. Assign implementation to backend/frontend owners; QA owns independent contract tests. Keep each shared schema/contract file under a single editor.
3. Derive tests from the documented API contract and OpenAPI output, not merely from current implementation behavior.
4. Cover valid requests, required/optional/null fields, string decimal serialization, date/time and enum formats, validation errors, consistent error envelopes, pagination/filtering where relevant, and status codes.
5. Verify authentication, per-user ownership, CSRF on mutations, unauthorized/cross-user behavior and sanitized error details where applicable.
6. Ensure frontend types/client calls agree with server behavior without browser-side financial computations or credential storage.
7. Run isolated API tests and relevant frontend tests; report exact commands/results, contract differences and open questions.

# D-worth requirements

Use Pydantic request/response validation and typed interfaces. Monetary API values are decimal strings per D-017. Preserve provenance/source/freshness/as-of fields and do not claim delayed or fixture values are live.

# References

- [FastAPI OpenAPI docs](https://fastapi.tiangolo.com/tutorial/metadata/)
- [Pydantic validation docs](https://docs.pydantic.dev/latest/concepts/validators/)
- [OpenAPI Specification](https://spec.openapis.org/oas/latest.html)
