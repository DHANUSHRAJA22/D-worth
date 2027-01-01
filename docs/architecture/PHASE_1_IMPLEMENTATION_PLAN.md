# D-worth — Phase 1 Implementation Plan

| | |
|---|---|
| **Status** | **Approved — Phase 1 implementation and closure in progress** |
| **Version** | 0.2 |
| **Date** | 2026-12-29 |
| **Phase** | Phase 1 — Foundation |
| **Related documents** | [PRD](../PRD.md) · [System Architecture](SYSTEM_ARCHITECTURE.md) · [Database Design](../database/DATABASE_DESIGN.md) · [Implementation Roadmap](IMPLEMENTATION_ROADMAP.md) · [Technical Decisions](../decisions/TECHNICAL_DECISIONS.md) (register v0.5) · [Security Requirements](../security/SECURITY_REQUIREMENTS.md) |

---

## 1. Purpose and Approval Gate

This plan turns the approved Phase 1 scope in
[IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) §3 into concrete tasks,
dependencies and acceptance criteria. It incorporates the accepted Phase 1
decisions **D-014…D-020** recorded in the Technical Decisions Register v0.5
(approved 2026-12-29).

The Phase 1 Implementation Plan is **approved**; implementation and closure are
**in progress**. This status is not a representation that any task acceptance
criterion or Phase 1 exit criterion has been completed. A task or exit criterion
may be marked complete only from actual executed-test or recorded-drill evidence.

**Baseline constraints (unchanged):**

- Six approved Phase 0 documents remain the engineering baseline.
- **Fixture adapters only.** No real broker or market-data integrations, real
  AMFI files, real market data, paid subscriptions, cloud services, or real
  API keys in Phase 1.
- **No trading or order execution** anywhere.
- Providers remain disabled by default; fixture data is deterministic and
  clearly non-real, enabled only in development/test configuration.
- No unnecessary infrastructure (no Redis, message broker, reverse proxy,
  external identity provider or hosted services).

---

## 2. Phase 1 Objective, Scope and Exit Criteria

**Goal:** a working local application skeleton where a signed-in user owns
data, can record manual valuations, and can see a provenance-tagged dashboard
populated through the ingestion framework using **fixture adapters only**.

### 2.1 In scope

| Workstream | Deliverables |
|---|---|
| Project scaffold | `backend/` FastAPI layout, `frontend/` Next.js (TypeScript strict) + Tailwind, Docker Compose (frontend, backend, PostgreSQL), `.env.example`, lint/format/typecheck configuration, lockfiles |
| Database | SQLAlchemy models for Phase 1 tables, Alembic baseline migration, upgrade/downgrade tests, O-01 numeric types, O-09 owner/runtime roles, grants, default privileges and append-only triggers |
| Auth & ownership | Operator CLI provisioning and password reset (O-12), sign-in/sign-out, sessions, CSRF, throttling (O-19), current-user dependency, user-scoped repositories, IDOR/cross-user tests |
| Portfolio domain | Portfolios, accounts with `entry_mode` invariant, instrument master, provider reference table, provider account links |
| Ingestion framework | Provider Protocols + capabilities + normalized DTOs + registry + typed errors; fixture adapters for portfolio ledger, position snapshots, EOD prices, NAV and FX; `IngestionService` with sync-run orchestration, idempotency, partial-success handling, audit records, single-flight guard and manual "sync now" |
| Ledger & holdings | Transaction persistence with superseding, snapshot persistence, holdings derivation (ledger or latest snapshot), basic valuation in native currency and INR with provenance breakdown |
| Manual valuations | Create/supersede/list for physical gold, cash and fixed-income accounts; DB- and API-enforced `MANUAL` provenance; audit entries |
| Audit | Append-only audit log, same-transaction writes, read access for the owning user |
| Scheduler | APScheduler 3.11.x in FastAPI lifespan, disabled in automated tests, single-process enforcement, shared ingestion service, graceful shutdown |
| Dashboard | Sign-in page, dashboard shell with total value in INR and per-position list, provenance badges, unpriced/unconvertible warnings, loading/empty/error/success states, manual valuation and fixture-sync UI |
| Quality | Pytest unit/API/DB integration tests, Vitest component tests, Playwright smoke journey, O-01 boundary/precision/rounding tests, security tests and checklist |

### 2.2 Out of scope for Phase 1

Real provider integrations, real AMFI NAV ingestion, real US/Indian market
data, real USD/INR data, analytics (XIRR/CAGR/P&L/allocation/returns),
corporate-action application, reconciliation, alerts, benchmarking,
watchlists, tax reporting, AI features, cloud hosting, mobile apps,
registration/self-service signup, MFA/passkeys, password reset or change via
the browser UI, API tokens, and any trading capability.

### 2.3 Phase 1 exit criteria

The Phase 1 Definition of Done is met when all of the following are verified
with executed tests and recorded evidence:

1. A local user can sign in, sign out, view an empty dashboard and see proper
   empty states.
2. Running a fixture sync populates accounts/transactions or snapshots and
   produces holdings with visible provenance; re-running creates no
   duplicates; a partial failure preserves earlier valid data and marks the
   run `partial`.
3. Manual valuations can be created and superseded; full history and audit
   log are complete; `MANUAL` label is visible in API and UI; manual entry is
   rejected for market-security accounts.
4. No price or total is ever computed with floats or fabricated when missing;
   unpriced/unconvertible positions are visibly flagged and never shown as
   zero or live.
5. Cross-user access tests pass on every user-scoped endpoint (404, not 403);
   no secrets, tokens, password hashes or credentials appear in code or logs.
6. O-19, O-12, O-18, O-01 and O-09 implementation requirements in §3 are
   verified by dedicated tests.
7. All tests are executed and reported honestly; documentation is updated;
   the security checklist is completed.

---

## 3. Accepted Decision Constraints and Verification

| Decision | Implementation requirements (approved 2026-12-29) | Tasks | Verification |
|---|---|---|---|
| **D-014 (O-19)** | Server-side DB-backed opaque sessions; Argon2id; hashed session tokens; session rotation at sign-in; revocation on sign-out; idle/absolute expiry; CSRF on state-changing requests; login throttling; auth audit events. Secure cookie settings in hosted HTTPS environments. Local HTTP development uses a documented **localhost-only** cookie configuration without weakening hosted security. Never expose session tokens, password hashes or credentials in logs. | T4, T3, T12 | Auth unit/API tests: cookie flags per environment profile, token stored only as hash, revocation/expiry, CSRF rejection, throttle, log-redaction assertions, Argon2id hash verification and rehash-on-login test |
| **D-015 (O-12)** | Operator-only CLI account creation and password-reset commands inside the local stack. Interactive hidden password input; passwords never accepted as command-line arguments, env vars, or written to logs. Duplicate-safe. No default/seeded/hardcoded credentials; no unauthenticated setup endpoint and no self-registration endpoint. | T4, T12 | CLI tests (non-interactive test harness with injected stdin, not argv), duplicate rejection, reset audited, endpoint inventory test asserts no setup/register route exists, secret scan/log assertions |
| **D-016 (O-18)** | APScheduler 3.11.x `AsyncIOScheduler` in FastAPI lifespan; in-memory job store; schedules declared in code/config; single local backend process documented and enforced/validated in configuration; scheduled and manual sync share the same `IngestionService`; cannot create duplicate concurrent runs (single-flight guard, `max_instances=1`, coalescing, idempotency); graceful shutdown; scheduling disabled in automated tests. | T10, T7, T1 | Scheduler-disabled-under-test assertion; config validation test rejecting multi-worker/scheduler combination; concurrent scheduled + manual trigger test produces one active run; job-calls-same-service test; idempotent rerun tests |
| **D-017 (O-01)** | Per-class bounded `NUMERIC`: money `(20,4)`, prices/NAV `(20,6)`, quantities `(24,8)`, FX `(24,10)`, ratios `(20,10)`. `Decimal` everywhere in financial paths; API decimals as strings. `ROUND_HALF_UP` as general application rounding baseline at persistence/display boundaries, **not** applied blindly to tax calculations or provider-specific financial rules. No floating-point arithmetic; no silent truncation. Add boundary, overflow, precision and rounding tests. | T2, T8, T9, T12 | Schema inspection tests for column types; unit tests at each class boundary (max value, over-scale, negative, overflow rejected); half-up tie tests; sum-then-round-once test; JSON string serialization test; static guard scanning financial modules for `float`/`round()` |
| **D-018 (O-09)** | Separate schema-owner and runtime DB roles; backend connects only as runtime role; runtime has `SELECT`/`INSERT` only on `audit_log` (no `UPDATE`/`DELETE`/`TRUNCATE`, no DDL); `BEFORE UPDATE/DELETE` row trigger and `BEFORE TRUNCATE` statement trigger reject mutation; audit records written in the same transaction as the recorded action; no application update/delete paths. Owner credentials are used only by migrations and never exposed to the application runtime. | T2, T3, T6, T12 | DB integration tests: runtime role statements fail with permission denied; triggers reject mutation even when executed as owner; same-transaction commit/rollback tests; runtime role DDL denied; configuration test asserts runtime settings contain no owner credentials |
| **D-019 (O-20)** | Stale prices/FX are never relabelled as live; stale positions retain source, freshness and `as_of` and show a stale warning. Stale values remain included in the headline INR total. Unpriced and unconvertible positions are excluded and set `total_is_partial=true`. Staleness defaults to 7 calendar days via `stale_after_days`, configurable with `DWORTH_STALE_AFTER_DAYS`. | T8, T11, T12 | Valuation/UI tests at the threshold boundary, override configuration, stale inclusion, missing/FX-failure exclusion and partial-total status |
| **D-020 (O-10)** | Daily local logical backup with `pg_dump` custom format to a local directory outside the database volume, 14-day retention with older backups pruned, and a documented restore procedure. Before Phase 1 exit, execute and record a verified restore drill into a clean database. | T2, T12 | Scripted backup verification, 14-day retention test or evidence, clean-database restore drill record, restore integrity check |

Additional constraints carried from approved decisions D-004…D-010: `MANUAL`
provenance for manual valuations only, never overwrite in place (supersede
and audit), preserve original currencies, INR reporting currency, every
market value carries `source`, `as_of`, `fetched_at`, `freshness`, official
read-only provider interfaces only, `Decimal`/`NUMERIC` only.

---

## 4. Environment Prerequisites (T0)

The earlier environment check on this Windows machine found `git`, `node`,
`npx`, `docker`, `pip`, `uv` and `py` missing; `python` resolves to a Windows
Store stub; `winget` is available. Playwright MCP requires Node.js/npx.

**Installations required before coding (approval requested; no paid
services):**

| Tool | Purpose | Proposed baseline |
|---|---|---|
| Docker Desktop (with Compose) | Local PostgreSQL + backend/frontend containers | Current stable Docker Desktop |
| Python | Backend development/tooling outside the container (container uses a pinned Python image) | Python 3.12+ (propose 3.12) |
| Node.js LTS (with npm/npx) | Frontend build/tests; Playwright/Vitest; enables Playwright MCP | Current LTS (propose Node 22 LTS) |
| Git | Local version control and commits (GitHub deferred, D-013) | Current stable |
| Python package tooling | Dependency locking/install in backend | `uv` (or pip/venv) — select at implementation |

**Note:** application dependencies (FastAPI, SQLAlchemy, Alembic, Pydantic,
`argon2-cffi`, APScheduler, Next.js, React, Tailwind, Vitest, Playwright,
Pytest) are pinned in lockfiles and container images at implementation; each
addition is justified per D-010/D-011 and the dependency-discipline rules. No
version is committed by this plan.

`T0` acceptance: tools installed and versions recorded; Docker Compose
operational; no application code yet; local git repository prepared (optional
if the product owner prefers no git yet).

---

## 5. Task Breakdown, Dependencies and Acceptance Criteria

### T0 — Environment bootstrap and repository hygiene
- **Depends on:** plan approval.
- **Deliverables:** §4 tools installed; local git repository initialised
  (GitHub remote deferred); repository directory layout agreed
  (`backend/`, `frontend/`, root Compose and docs).
- **Acceptance:** tool versions verified; `docker compose version` succeeds;
  no secrets created or committed.

### T1 — Project scaffold and developer tooling
- **Depends on:** T0 (D-020 backup scripts may be bundled when implementation is coordinated).
- **Deliverables:** `backend/` FastAPI skeleton following
  `SYSTEM_ARCHITECTURE.md` §4 directories; `frontend/` Next.js + TypeScript
  strict + Tailwind; Dockerfiles and `docker-compose.yml` with `frontend`,
  `backend`, `postgres` services (PostgreSQL bound to internal network /
  loopback only); `.env.example` with placeholders only; lint/format/typecheck
  config; lockfiles committed; health endpoint checking backend and database
  connectivity.
- **Acceptance:** `docker compose up` builds and starts all services; health
  endpoint responds; frontend renders; lint/format/typecheck pass; no secrets
  in repository; one backend process configuration is documented.

### T2 — Database baseline, precision and audit protection
- **Depends on:** T1.
- **Deliverables:** SQLAlchemy models and Alembic baseline migration for the
  Phase 1 tables from `DATABASE_DESIGN.md` §4: `users`, `user_sessions`,
  `portfolios`, `accounts`, `instruments`, `instrument_provider_refs`,
  `data_providers`, `provider_account_links`, `transactions`,
  `position_snapshots`, `prices`, `fx_rates`, `manual_valuations`,
  `sync_runs`, `ingestion_records`, `audit_log`.
  - O-01 accepted types/scales on all financial columns; enum/check
    constraints, partial unique indexes, ownership FKs and indexes per DB
    design.
  - `accounts` constraint: `entry_mode = 'manual'` only for
    `gold_physical`, `cash`, `fixed_deposit`, `other`.
  - `manual_valuations`: `source_kind = 'MANUAL'` and
    `freshness = 'manual'` check constraints; active/superseded model.
  - O-09: Docker/DB initialisation creates `dworth_owner` and `dworth_app`
    roles from environment-supplied secrets (never committed defaults);
    owner owns schema and runs migrations; runtime gets `SELECT`/`INSERT`
    only on `audit_log`, no DDL, default privileges revoked from `PUBLIC`;
    Alembic migration installs the `BEFORE UPDATE OR DELETE` row trigger and
    `BEFORE TRUNCATE` statement trigger on `audit_log`.
  - Seed reference rows for `data_providers` (e.g. `fixture`; future
    provider codes marked `planned`/`unsupported`).
- **Acceptance:** fresh DB migrates up and down cleanly; schema tests for
  numeric types/constraints/indexes; runtime role cannot DDL or
  update/delete/truncate `audit_log`; triggers raise on mutation; runtime
  configuration contains no owner/superuser credentials.
- **Accepted dependency:** D-020 backup/restore baseline (see §7).

### T3 — Core backend foundation
- **Depends on:** T1, T2.
- **Deliverables:** environment settings module (`APP_ENV`, DB runtime URL,
  cookie profile, scheduler toggle, frontend origin); separate owner
  migration configuration vs runtime DB session; error envelope (`code`,
  `message`, field details) with sanitized errors; request-ID middleware;
  structured logging with redaction filter for tokens/cookies/passwords/
  credentials; CORS restricted to configured frontend origin with
  credentials; security headers; `/api/v1` routing; Decimal-as-string JSON
  serialization; pagination bounds convention.
- **Acceptance:** health check public, all other endpoints require auth;
  error responses leak no internals; log-redaction unit tests pass; CORS
  rejects other origins; runtime cannot read migration/owner credentials.

### T4 — Authentication, sessions, CSRF and operator provisioning CLI
- **Depends on:** T2, T3. **Implements D-014, D-015.**
- **Deliverables:**
  - Argon2id password hashing wrapper (`argon2-cffi`) with rehash-on-login
    when parameters change; parameters configurable and benchmarked on target
    hardware.
  - `user_sessions`: opaque ≥256-bit token, only SHA-256 hash stored; session
    creation/rotation at sign-in; idle (12 h) and absolute (7 d) expiry;
    sign-out revocation and server-side revocation checks on every request;
    session cleanup.
  - Cookie profiles: hosted/HTTPS profile enforces `Secure`; local HTTP
    development profile restricted to `localhost` and documented; both keep
    `HttpOnly`, `SameSite=Lax`, `Path=/`, host-only. Configuration fails safe
    toward the secure profile outside local development.
  - CSRF token issue/validation for all state-changing requests; login
    throttling/backoff with generic error messages; audit events for sign-in
    success/failure and sign-out (no secrets).
  - Auth endpoints (`/api/v1/auth/login`, `/logout`, session/me, CSRF) and
    current-user dependency; `GET /api/v1/auth/csrf` or equivalent.
  - Operator CLI commands inside the backend (e.g. `create-user`,
    `reset-password`; exact names confirmed at implementation): interactive
    hidden password prompt; password rejected if supplied via argv/env;
    duplicate-safe create; audited reset; refuses default credentials.
  - No self-registration, no first-run setup endpoint, no default user.
- **Acceptance:** auth API tests (login/logout/me/401s/expiry/revocation/
  rotation/CSRF/throttle); CLI tests with fake interactive input; cookie-flag
  tests for local vs hosted profiles; log assertions contain no tokens,
  hashes or passwords; endpoint inventory shows no registration/setup route.

### T5 — Portfolio domain and ownership
- **Depends on:** T2, T3, T4.
- **Deliverables:** user-scoped repositories and services for portfolios
  (create/list/get/update; one default portfolio per user, INR reporting
  currency), accounts (create/list/get/deactivate; account types; currency;
  `entry_mode` invariant; manual only for allowed account types; automatic
  for market-security accounts), instruments (Phase 1 master fields and
  fixture/manual registration consistent with DB design; O-06 provisional
  handling per §7), provider reference data read API and provider account
  links.
- **Acceptance:** CRUD API tests; validation rejects invalid
  `(account_type, entry_mode)` combinations; cross-user access to every
  resource returns 404; ownership enforced in service and repository layers
  (tests call services directly for a second user).

### T6 — Audit service and append-only verification
- **Depends on:** T2, T3.
- **Deliverables:** append-only audit writer used by services (actor, action,
  entity type/id, changed-field diff, timestamp, optional sync run ID; no
  secrets); same-transaction insertion helper; user-scoped read endpoint for
  own audit records (no mutation routes).
- **Acceptance:** audit rows commit/rollback atomically with the recorded
  action; runtime role cannot update/delete/truncate; triggers reject
  mutation; no update/delete API exists; audit diffs contain no secrets;
  cross-user audit reads return 404/empty appropriately.

### T7 — Ingestion framework and fixture adapters
- **Depends on:** T3, T5, T6. **Implements D-016 shared-service and
  idempotency parts.**
- **Deliverables:**
  - Provider Protocols, capability descriptors, normalized DTOs, registry
    and typed errors per `SYSTEM_ARCHITECTURE.md` §5.1.
  - Fixture adapters (development/test only): portfolio ledger, position
    snapshot, EOD prices, NAV, FX — deterministic, clearly non-real
    identifiers/values and `source = fixture`; disabled unless fixture mode
    is explicitly enabled; no real API keys.
  - `IngestionService`: creates/completes `sync_runs` (`manual` trigger from
    API; `scheduled` from scheduler); batch-level partial success; natural-key
    idempotency (`transactions` provider/account/external_id; snapshots;
    prices; FX); no silent deletion or overwrite; `ingestion_records` with
    `raw_hash`; Phase 1 does **not** archive raw payloads (O-08 provisional
    handling in §7); audit records for applied changes; single-flight guard
    per provider/scope shared by all triggers; provider timeouts and
    sanitized error summaries.
  - Authenticated API: list/get `sync_runs` and manual "sync now" endpoint
    returning the sync-run resource (see O-18 follow-up; proposed
    non-blocking response with pollable status).
- **Acceptance:** fixture sync populates data; rerun creates no duplicates;
  conflict/re-run is idempotent; forced partial failure leaves earlier data
  and records `partial`; failed run records `failed`; single-flight prevents
  overlapping same-scope runs; fixture-mode gating tests; provenance fields
  present on prices/FX/manual data; no floats in DTO-to-DB paths.

### T8 — Ledger, holdings and basic valuation
- **Depends on:** T5, T7 (and §7 handling for the provisional O-05 rule and working assumptions O-07).
- **Deliverables:**
  - Transaction persistence supporting superseding chain (imported fixture
    records only; no manual market-security transaction path in v1);
    position snapshot persistence.
  - Holdings derivation: ledger accounts from posted transactions;
    snapshot-only accounts from latest snapshot per account/instrument;
    Phase 1 fixtures use one feed type per account (mixed-feed precedence is
    O-07, see §7); each holding reports source/as-of.
  - Basic valuation service: native-currency value and INR value per
    position with provenance breakdown (quantity, price/NAV source, `as_of`,
    freshness, manual flag, FX source/rate/`as_of`); unpriced/unconvertible
    explicit states; stale flags without relabelling; total sums
    full-precision values and rounds once at presentation/persistence
    boundary; `Decimal` only.
  - Provisional Phase 1 FX rate selection per §7 (needs confirmation).
- **Acceptance:** independent hand-computed fixture golden examples for
  holdings and valuation (documented in tests); missing price/FX produces
  explicit unpriced/unconvertible, not zero; provenance fields exposed;
  API decimals are strings; no client-side financial computation needed;
  holdings and valuations scoped by user.

### T9 — Manual valuations
- **Depends on:** T4, T5, T6, T8.
- **Deliverables:** create/list/supersede manual valuations for
  `gold_physical`, `cash`, `fixed_deposit` (and `other` if manual) accounts;
  rejection for market-security accounts; server-managed `MANUAL` /`manual`
  provenance; valuation date, amount, currency, optional quantity/unit/note;
  supersede marks previous row `superseded` and inserts new active row in one
  transaction with audit record; full history queryable; no edit/delete in
  place.
- **Acceptance:** API tests for create/list/supersede/history; monetary
  strings serialized as decimals; market-security rejection (validation
  error); cross-user 404; active-uniqueness constraint tested; audit entries
  complete; `MANUAL` label returned by API.

### T10 — Background scheduler
- **Depends on:** T7, T1. **Implements D-016.**
- **Deliverables:** APScheduler 3.11.x `AsyncIOScheduler` started/stopped in
  FastAPI lifespan when `SCHEDULER_ENABLED` is true; job definitions that
  call the same `IngestionService` entry point as manual sync; per-dataset
  timezone-aware schedules declared in code/config (Phase 1 fixture jobs;
  real timings in Phase 2); `max_instances=1`, coalescing, bounded misfire
  grace, graceful shutdown; startup/config validation enforcing the single
  backend process assumption (reject/flag multi-worker or scheduler
  misconfiguration); scheduler always disabled when `APP_ENV=test`;
  documentation of single-process local deployment.
- **Acceptance:** scheduler does not start in test settings (assert tests);
  startup config validation test; scheduled run and manual run share service
  and cannot overlap same scope; graceful shutdown test; sync runs
  distinguish `scheduled` vs `manual`; idempotent reruns.

### T11 — Frontend dashboard and journeys
- **Depends on:** T4, T5, T6, T7, T8, T9 (T10 API status surfaces).
- **Deliverables:** Next.js strict app with sign-in page; authenticated
  dashboard shell showing total value in INR (with the accepted D-019/O-20
  behaviour) and per-position list; shared provenance primitives
  (`FreshnessBadge`, `SourceLabel`, `AsOfTimestamp`, `ManualBadge`,
  `UnpricedWarning`); portfolio/account setup basics needed for the Phase 1
  journey; manual-valuation create/supersede/list UI for manual accounts;
  sync-now control and sync-run status/history; loading/empty/error/success
  states; WCAG 2.1 AA keyboard/semantic/contrast basics; CSP and security
  headers; no tokens in `localStorage`/`sessionStorage`; no authoritative
  financial calculation in browser.
- **Acceptance:** Vitest component tests for badges, warnings and states;
  Playwright smoke journey: sign in → view empty dashboard → create
  portfolio/account as needed → add manual valuation → run fixture sync →
  see provenance and total; keyboard navigation check; API client sends
  cookies and CSRF token correctly.

### T12 — Quality, security review and documentation
- **Depends on:** all tasks; continuous from T1. **Verifies D-014…D-018.**
- **Deliverables:**
  - Pytest unit/API/DB integration suites covering O-01 boundary/precision/
    rounding, O-09 DB enforcement, O-19 authentication/sessions, O-12 CLI
    provisioning, O-18 scheduler behaviour, IDOR for every user-scoped
    endpoint, input validation, sync idempotency/partial failure, migration
    upgrade/downgrade, audit atomicity.
  - Static guard/test that financial modules contain no `float`/built-in
    `round()` misuse; decimal-as-string serialization checks.
  - Vitest component tests; Playwright smoke journey executed.
  - Log-hygiene tests/scan: no session tokens, password hashes, passwords or
    secrets in logs; repository secret scan; dependency lockfiles.
  - Security review against `SECURITY_REQUIREMENTS.md` §11 checklist.
  - Documentation: README run instructions, local deployment doc (single
    backend process assumption; localhost-only cookie config; fixture-mode
    warnings), `.env.example` placeholders, backup/restore runbook per §7
    D-020 outcome.
- **Acceptance:** every test executed and reported with real results; all
  Phase 1 exit criteria in §2.3 and decision checks in §3 pass; no open
  critical/high security findings; docs updated.

---

## 6. Sequencing, Milestones and Dependency Graph

```mermaid
flowchart LR
    T0[T0 Environment] --> T1[T1 Scaffold]
    T1 --> T2[T2 DB + O-01 + O-09]
    T2 --> T3[T3 Core backend]
    T2 --> T6[T6 Audit service]
    T3 --> T4[T4 Auth + O-19 + O-12 CLI]
    T4 --> T5[T5 Portfolio domain]
    T5 --> T7[T7 Ingestion + fixtures]
    T3 --> T7
    T6 --> T7
    T7 --> T8[T8 Ledger + valuation]
    T8 --> T9[T9 Manual valuations]
    T7 --> T10[T10 Scheduler O-18]
    T4 --> T11[T11 Frontend]
    T5 --> T11
    T8 --> T11
    T9 --> T11
    T10 --> T11
    T11 --> T12[T12 Quality + security + docs]
    T1 --> T12
    T2 --> T12
    T4 --> T12
    T7 --> T12
    T9 --> T12
```

**Milestones:**

| Milestone | Tasks | Demonstrates |
|---|---|---|
| **M0 — Toolchain ready** | T0, T1 | Local stack builds and starts; health check passes |
| **M1 — Data foundation** | T2, T3, T6 | Migrations, numeric baseline, DB-enforced audit protection |
| **M2 — Identity** | T4, T5 | Provisioned user can sign in; ownership and IDOR protection work |
| **M3 — Provenance pipeline** | T7, T8, T9, T10 | Fixture sync → holdings → valuation → manual valuations + audit; scheduler shares ingestion service |
| **M4 — Usable Phase 1** | T11, T12 | Dashboard journey, provenance badges, full test suites, security review, updated docs |

**Sequencing rules:** tasks may overlap only where dependencies allow; tests
for a workstream are part of its Definition of Done (no deferring tests to the
end); security review occurs per feature before merge as required by
`SECURITY_REQUIREMENTS.md` §10.

---

## 7. Accepted and OPEN Decisions Affecting Phase 1

The following entries distinguish accepted resolutions from items that remain
**OPEN** or provisional. Accepted decisions may be implemented; open or
provisional items must not be expanded beyond their recorded Phase 1 handling.

| ID | Register status | Phase 1 impact and accepted detail |
|---|---|---|
| **D-019 / O-20** | **Accepted · 2026-12-29** | Stale prices/FX are never relabelled as live. Stale positions include source, freshness and `as_of` and an explicit stale warning; stale values remain included in the headline INR total. Unpriced and unconvertible positions are excluded and set `total_is_partial=true`. Default staleness threshold: 7 calendar days, configurable with `DWORTH_STALE_AFTER_DAYS`. |
| **D-020 / O-10** | **Accepted · 2026-12-29** | A scripted daily local `pg_dump` custom-format backup to a directory outside the database volume, 14-day retention, a documented restore procedure and a clean-database restore drill recorded before Phase 1 exit. D-020 does not change the O-08 raw-payload rule. |
| **O-05** | **OPEN · Phase 1 provisional rule approved 2026-12-29** | Use the latest stored FX rate with rate date `<=` the valuation date and expose rate, source and date; no weekend/holiday carry-forward or realised/unrealised FX gain logic in Phase 1. Final FX policy remains due before Phase 2. |
| **O-06** | **OPEN · Phase 1 working assumption approved 2026-12-29** | Implement Database Design §4.3 fields/constraints with fixture-only identifiers and model generic manual assets consistently; finalise the identifier strategy before Phase 2. |
| **O-07** | **OPEN · Phase 1 working assumption approved 2026-12-29** | Phase 1 fixtures use one feed type per account (ledger or snapshot); mixed-feed accounts are rejected or flagged and reconciliation is deferred until a later phase. |
| **O-08** | **OPEN · Phase 1 working assumption approved 2026-12-29** | Compute valuations on read, materialise no valuation snapshot table and store only `ingestion_records.raw_hash`; archive no raw provider payload in Phase 1. Finalise before the first real provider. |

**Not needed for Phase 1 (left OPEN; Phase 1 implements none of this
behaviour):** O-02 (cost basis), O-03 (corporate actions), O-04 (dividends/
income), O-11 (RLS, post-v1), O-13/O-14/O-15/O-16 (real providers and real
data sources), O-17 (return methodology), O-21 (provider correction/
reconciliation), O-22/O-23/O-24/O-27 (Phase 4 features), O-25 (SaaS), O-26
(analytics for snapshot-only accounts — snapshot accounts carry a
limited-history flag only).

---

## 8. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Missing local tools (Docker Desktop, Python, Node.js, git) delay kickoff | Schedule | T0 explicit; installations approved with this plan; no code depends on tools not yet installed |
| Windows/Docker Desktop performance or volume permission issues | Developer friction | Pin container images, use named volumes, document setup; fall back to containerised test runs |
| Auth implementation flaws (CSRF, cookie flags, session fixation, token leakage) | Security | Dedicated T4 tests, log-redaction assertions, security review before merge, hosted profile fail-safe defaults |
| Audit protection misconfigured in DB init/migrations | Integrity | Dedicated O-09 DB integration tests in T2/T6/T12; runtime vs owner roles verified; triggers tested even as owner |
| Float or rounding leakage into financial paths | Financial accuracy | Static guard, decimal-as-string API tests, boundary/overflow/rounding test suite, code review checklist |
| Schema change needs (e.g. missing column) discovered late | Rework | Models derived from approved Database Design; Alembic upgrade/downgrade tests from first migration |
| Fixture data mistaken for real market data | Misleading output | `source = fixture`, clearly non-real names/values, fixture mode disabled outside dev/test, UI fixture warning, tests asserting source labels |
| Scope creep (real providers, analytics, extra infra) | Delay / governance breach | Explicit out-of-scope list; gated provider milestone; plan approval required for scope changes |
| OPEN or provisional decisions (O-05/O-06/O-07/O-08) expanded beyond the approved Phase 1 handling | Blocked task or defect | §7 records the approved provisional or working-assumption boundary; no broader implementation without a new accepted decision |

---

## 9. Approval and Closure Status

This plan is **approved** and authorizes the Phase 1 scope, tasks T0–T12,
environment prerequisites and accepted D-014…D-020 implementation constraints.
O-05, O-06, O-07 and O-08 remain OPEN outside the limited Phase 1 provisional or
working-assumption boundaries recorded in §7.

**Phase 1 implementation and closure are in progress.** No task in §5 or exit
criterion in §2.3 is marked complete by this status. Completion requires actual
executed-test or recorded-drill evidence, which must be reported honestly; this
plan does not convert repository implementation presence or planning work into
verified closure.
