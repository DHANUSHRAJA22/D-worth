# D-worth — Security Requirements

| | |
|---|---|
| **Status** | Draft for review |
| **Version** | 0.1 |
| **Date** | 2026-12-29 |
| **Related documents** | [PRD](../PRD.md) · [System Architecture](../architecture/SYSTEM_ARCHITECTURE.md) · [Database Design](../database/DATABASE_DESIGN.md) · [Technical Decisions](../decisions/TECHNICAL_DECISIONS.md) · [Implementation Roadmap](../architecture/IMPLEMENTATION_ROADMAP.md) |

---

## 1. Scope, Assets and Threat Model

D-worth stores an individual's complete financial position: holdings,
transactions, valuations and derived performance. Even in the local-only
initial release, this is among the most sensitive personal data a user has.
The security posture is therefore production-grade from day one, while the
threat model is calibrated to a single-user local deployment that is designed
to become a multi-user SaaS.

### Assets to protect

- User credentials, password hashes and session tokens.
- Portfolio data: accounts, transactions, holdings, valuations, cost basis,
  performance, audit history.
- Provider credentials/tokens (never in the repository or database).
- Integrity of financial data and of its provenance (source, timestamps,
  freshness, `MANUAL` labels).
- Application and dependency supply chain.

### Threat actors and scenarios

| Threat | Scenario | Primary controls |
|---|---|---|
| Credential attackers | Password guessing, credential stuffing against a future hosted instance | Strong hashing, throttling, generic auth errors, secure sessions |
| Cross-user data access (IDOR) | One user reads/mutates another user's portfolio in SaaS mode | Ownership checks on every query, user-scoped repositories, tests |
| Web attacks | XSS, CSRF, clickjacking, injection through inputs or provider payloads | Framework escaping, CSP, CSRF tokens, Pydantic validation, parameterized queries |
| Secret leakage | Token in git, logs, error messages, or committed `.env` | Env-only secrets, `.gitignore`, log redaction, review checklist |
| Provider compromise / malicious payload | Over-sized, malformed or hostile API responses | Treat external data as untrusted input; schema validation; size limits; no code/eval from payloads |
| Data tampering | Silent edits to transactions, manual values or audit trail | Immutable ledger via superseding, append-only audit log, restricted DB privileges, migrations approval |
| Supply chain | Compromised or vulnerable dependency | Justified, pinned, locked dependencies; advisory checks; minimal surface |
| Privacy leakage | Account numbers or holdings appear in logs, error pages, crash dumps or third-party telemetry | No PII/secrets in logs; no third-party analytics; sanitized error envelopes |
| Misleading data integrity | Stale or manual values presented as live market data | Mandatory provenance fields; freshness labels; tests |

### Explicitly out of scope for the initial release

Multi-tenant infrastructure attacks (shared hosting, tenant enumeration at
scale), payment/billing fraud, insider threats and regulatory reporting
obligations are deferred with the SaaS phase and must be re-assessed before
hosting.

---

## 2. Authentication Requirements

1. All application data endpoints require authentication **except** the
   health check and authentication endpoints themselves.
2. Passwords are stored only as a strong, salted, memory-hard hash
   (Argon2id recommended; library/parameters **OPEN** in O-19). Plaintext or
   reversibly encrypted passwords are prohibited.
3. Password verification uses constant-time comparison; failed logins return
   a generic message and are rate-limited.
4. Session handling (exact mechanism **OPEN**, O-19):
   - Session tokens are high-entropy random values; only a hash is stored
     server-side (`user_sessions.token_hash`).
   - Browser sessions use `HttpOnly`, `SameSite=Lax`/`Strict` cookies; `Secure`
     whenever served over HTTPS (future hosted deployments; localhost HTTP is
     the only exception).
   - Sign-in rotates the session identifier; sign-out revokes it;
     expiry is enforced server-side; revocation is checked on every request.
5. If cookie-based authentication is used, all state-changing requests
   require CSRF protection (synchronizer token or equivalent).
6. Local provisioning (**OPEN**, O-12): the initial user is created by an
   explicit seed/CLI step with a user-chosen password; no default or shared
   credentials exist. Open self-registration is disabled in v1 unless
   approved.
7. Authentication events (sign-in success/failure, sign-out, lockout) are
   logged with timestamp and user identifier (no passwords/tokens).

---

## 3. Authorization and Ownership

1. **Every** user-owned entity has a `user_id`. Services derive the acting
   user from the authenticated session — never from request bodies, query
   parameters or headers.
2. Repositories always filter by `user_id`; lookups for resources that do not
   belong to the current user return **404**, not 403, to avoid confirming
   existence.
3. Service-layer ownership checks are mandatory even when a parent object
   (portfolio/account) was already validated — IDs can be swapped between
   bodies and paths (IDOR).
4. Admin or maintenance operations (if ever added) are separate,
   explicitly authorized and never implied by ownership.
5. **Automated tests** must cover cross-user access attempts for every
   user-scoped endpoint: list, read, update, supersede, delete-like
   operations, and nested resources.
6. Any future background job or provider sync acting on behalf of a user
   carries that user's identity in the sync record and audit log. Global
   datasets (e.g., AMFI NAV) are not user-owned and are read-only to users.
7. Row-Level Security is a possible future defense-in-depth layer and is
   **OPEN** (O-11); it never replaces application-level checks.

---

## 4. API and Input Security

1. Every request body, query parameter and path parameter is validated by
   Pydantic schemas with explicit types, bounds and allowed enums. Unknown or
   extra fields are rejected.
2. Server-managed fields (`user_id`, provenance, IDs, timestamps, `MANUAL`
   flags, statuses) are never accepted from clients.
3. Database access uses SQLAlchemy parameterized queries/ORM; raw SQL, where
   unavoidable (e.g., complex analytics), must use bound parameters only.
4. Response schemas explicitly include fields; password hashes, token hashes,
   internal IDs of other users, raw provider payloads and stack traces are
   never serialized.
5. Errors use a consistent envelope (`code`, `message`, field details) with
   no internal exceptions, SQL, file paths or secrets.
6. CORS allows only the configured frontend origin; credentials are allowed
   only for that origin. No wildcard origins with credentials.
7. Rate limiting is applied to authentication endpoints (and future
   sensitive endpoints). For local-only mode it may be simple in-process
   limiting; it must exist before any hosted deployment.
8. Request size limits and pagination bounds exist for lists; bulk sync
   triggers are authenticated and idempotent.
9. There are no order-placement or execution endpoints, and no provider
   method for orders is ever exposed or invoked.
10. Financial values are serialized as decimal strings with currency, never
    JSON floats.

---

## 5. Secrets and Credential Management

1. Secrets are supplied through environment variables (local `.env`), which
   is gitignored. `.env.example` contains names and placeholder descriptions
   only — never real values.
2. Source code, configuration committed to the repository, test fixtures,
   documentation and logs never contain API keys, tokens, passwords or
   private keys.
3. Provider credentials are **not** stored in the database; they live in the
   environment or an OS secret store. Provider documentation should document
   how to obtain, scope, rotate and revoke them.
4. Credentials must be read-only scopes wherever the provider supports it.
   Read-only is enforced by adapter design: no order/trade methods are
   implemented or called.
5. Secrets are never printed in logs, error messages, API responses or audit
   diffs. Logging filters redact `Authorization`, cookies, tokens and known
   secret keys.
6. Secrets are never pasted into AI chat sessions or issue trackers. If a
   secret is exposed, it is rotated immediately.
7. CI (when introduced) uses repository secrets; no secrets in workflow files.

**Provider integration-specific controls**

- Use official APIs only; scraping, unofficial endpoints and
  reverse-engineered APIs are prohibited.
- Validate and normalize every provider response against DTO schemas, with
  size/time limits and strict type validation; malformed payloads fail the
  sync item/run without corrupting existing data.
- Respect provider rate limits and terms; implement timeouts and bounded
  retries with backoff.
- Log provider errors with sanitized summaries only.

---

## 6. Financial Data Integrity as a Security Requirement

Integrity of financial data is treated as a security property:

1. **Provenance mandatory:** every price, NAV, FX rate and manual value
   carries source, `as_of`, `fetched_at` and freshness. Missing provenance is
   a validation failure.
2. **No silent overwrites:** corrections to transactions, corporate actions
   and manual valuations are superseding records with audit entries.
   Financial records are never hard-deleted.
3. **Append-only audit log:** the application DB role has `INSERT`/`SELECT`
   on `audit_log` only; updates/deletes are impossible at the database level.
   Hash-chaining or equivalent tamper evidence is **OPEN** (O-09).
4. **Manual values cannot masquerade as market data:** the database enforces
   `MANUAL` provenance on manual valuations and the API exposes the source
   explicitly; manual entry is rejected for market-security accounts.
5. **No stale-as-live:** freshness is computed and displayed; the UI and API
   always include `as_of`. Tests assert that stale records are never labelled
   live.
6. **No fabricated values:** missing price, NAV or FX produces an explicit
   unpriced/unconvertible state, never a substituted or invented number.
7. **Decimal only:** no floating-point arithmetic in financial paths; a
   static check/test guards against accidental float usage (Phase 1).
8. **Migrations:** schema changes only via reviewed Alembic migrations;
   destructive migrations require explicit owner approval and a backup.
9. **Idempotency:** re-running syncs cannot duplicate or silently drop
   financial records.

---

## 7. Logging, Privacy and Data Protection

1. Application logs include timestamps, request IDs, route, status and
   sanitized error codes — never passwords, tokens, cookies, full provider
   payloads, account numbers, holdings or valuation amounts by default.
2. Audit log stores actor, entity, action and changed-field diffs — no
   secrets or credentials.
3. No third-party analytics, tag managers, crash reporters or telemetry are
   included by default.
4. Only the minimum personal data is collected: user email/password hash,
   settings, and financial data needed for tracking.
5. Data at rest: relies on the local machine/disk and volume protection in
   the local release; encrypted backups and disk encryption guidance are
   **OPEN** (O-10). Hosted deployments require transport encryption (TLS)
   and encrypted storage, to be specified with the hosting decision.
6. PostgreSQL must bind to loopback / the internal Docker network only and
   never be published on a public interface.
7. Fixture/test data must never contain real portfolio data or real personal
   identifiers.

---

## 8. Frontend Security

1. React escaping is the default; `dangerouslySetInnerHTML` is prohibited
   unless explicitly reviewed and sanitized.
2. Content-Security-Policy, `X-Content-Type-Options: nosniff`, frame-ancestors
   and Referrer-Policy headers are configured in Next.js (implementation
   detail approved in Phase 1).
3. Tokens are never stored in `localStorage`/`sessionStorage`; session
   cookies are `HttpOnly`.
4. No authoritative financial calculation occurs client-side; the browser
   only formats backend-computed values.
5. Provenance badges (`MANUAL`, freshness, `as_of`, stale/unpriced warnings)
   are rendered from server data, not inferred on the client.
6. External links use safe rel attributes; no untrusted HTML or scripts are
   embedded. Third-party chart embeds, if ever considered, require review for
   data leakage and terms of use.

---

## 9. Dependency and Supply-Chain Security

1. Every dependency is justified in the change/PR description; no
   unnecessary packages.
2. Lockfiles are committed for Python and JavaScript; versions are pinned.
3. New dependencies are checked for known vulnerabilities and maintenance
   status before adoption; automated advisory scanning is added when CI is
   introduced.
4. No telemetry-enabled or paid services without approval; no cloud services
   in the local release.
5. Build and runtime use least-privilege containers where practical
   (non-root application processes, pinned base images) — exact configuration
   in Phase 1.

---

## 10. Secure Development Lifecycle

- **Per-feature security review** on authentication, authorization,
  ingestion, manual valuation, audit and any endpoint accepting external
  input; completed before merge.
- **Security checklist** is part of the Definition of Done (AGENTS.md §12).
- **Threat-model updates** whenever a new provider, external integration,
  file upload/import, or hosted deployment is introduced.
- **Security tests** in CI/local test runs: cross-user access (IDOR), auth
  required on all protected endpoints, input validation, secret scanning in
  the repository, stale/manual provenance assertions.
- **No real secrets in tests**; provider integration tests use fixtures or
  explicit opt-in sandbox credentials from the environment.
- **Incident handling (local):** if credentials or data are exposed, revoke
  provider tokens, rotate local secrets, review audit/logs and document the
  incident.

---

## 11. Security Review Checklist (for each feature)

- [ ] Authentication required on every new endpoint (unless explicitly public).
- [ ] Ownership enforced in service and repository layers; cross-user tests added.
- [ ] Inputs validated; server-managed fields not client-writable.
- [ ] No secrets or PII in code, logs, errors or tests.
- [ ] Provider data validated as untrusted; no order endpoints called.
- [ ] Provenance fields present and surfaced; no stale-as-live or fabricated values.
- [ ] Corrections audited; no silent overwrite or hard delete.
- [ ] Dependencies justified and locked.
- [ ] Relevant tests executed and reported honestly.

---

## 12. Open Security Decisions

Tracked in [TECHNICAL_DECISIONS.md](../decisions/TECHNICAL_DECISIONS.md):
auth mechanism/hashing parameters and signup flow (O-19, O-12),
audit-log tamper evidence (O-09), backup/encryption and retention (O-10,
O-08), Row-Level Security (O-11), rate-limit implementation for local mode,
security headers configuration, and SaaS hosting security requirements
(O-25).
