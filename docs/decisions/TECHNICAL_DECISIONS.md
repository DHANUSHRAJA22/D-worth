# D-worth â€” Technical Decisions Register

| | |
|---|---|
| **Status** | Living document â€” Phase 0 baseline approved (v0.1); Phase 1 decisions O-19, O-12, O-18, O-01, O-09, O-20, O-10 **ACCEPTED** (2026-12-29); Phase 1 implementation plan **APPROVED** (2026-12-29) â€” Phase 1 implementation in progress; Product decisions D-021â€¦D-023 **ACCEPTED** (2026-12-29); D-024 free market-data stack **ACCEPTED** (2026-12-30, corrects the D-023 Indian-coverage claim) |
| **Register version** | 0.6 |
| **Date** | 2026-12-30 |
| **Related documents** | [PRD](../PRD.md) Â· [System Architecture](../architecture/SYSTEM_ARCHITECTURE.md) Â· [Database Design](../database/DATABASE_DESIGN.md) Â· [Implementation Roadmap](../architecture/IMPLEMENTATION_ROADMAP.md) Â· [Phase 1 Implementation Plan](../architecture/PHASE_1_IMPLEMENTATION_PLAN.md) Â· [Security Requirements](../security/SECURITY_REQUIREMENTS.md) |

This register records decisions that shape D-worth's architecture and
financial correctness.

**Status legend**

- **Accepted** â€” approved by the product owner; implementation must follow it.
- **Proposed** â€” a recommended resolution awaiting explicit product-owner
  approval. It is *not* a decision: nothing may be implemented on it yet.
- **Open** â€” unresolved; implementers must not assume any behaviour.

> Changing an accepted decision requires a new entry that supersedes it, with
> the reason recorded. Never silently edit history.

---

## 1. Accepted Decisions

| ID | Decision | Status | Notes |
|---|---|---|---|
| **D-001** | **Product scope:** D-worth is a portfolio tracking and analytics platform, not a trading application. No order placement, modification, execution or automated trading at any phase. | Accepted Â· 2026-12-29 | Provider integrations are read-only for portfolio/market data even where a provider's API also offers order endpoints. |
| **D-002** | **Audience:** personal-first, SaaS-ready. Single local user today; authentication and per-user data ownership from day one. | Accepted Â· 2026-12-29 | No teams, sharing, billing or admin console in v1. |
| **D-003** | **v1 asset classes:** Indian stocks and mutual funds; US stocks and ETFs; gold (gold ETFs, SGBs, physical gold); cash and fixed income (FDs, etc.). Cryptocurrency excluded. | Accepted Â· 2026-12-29 | All four asset-class groups are required in v1 across Phases 1â€“2. |
| **D-004** | **Hybrid ingestion:** Indian/US stocks, ETFs and mutual funds are automatic-ingestion only. Gold ETFs and SGBs use automatic market-data/broker integration wherever supported. Physical gold, cash and FDs use **manual valuation/balance entries**. | Accepted Â· 2026-12-29 | Manual entries must be labelled `MANUAL`, carry valuation date and entry timestamp, have an audit trail, and never be merged with automatic market prices without source identification. Corrections supersede, never overwrite. |
| **D-005** | **Provider independence:** no broker or market-data vendor is committed. Provider-independent interfaces, fixture/mock adapters for development and testing, no real API keys required now; real integrations are a separate gated milestone. Official APIs only â€” no scraping, unofficial endpoints or reverse-engineered APIs. No fabricated market data. | Accepted Â· 2026-12-29 | Candidate providers: Groww, INDmoney, Upstox, Dhan, Zerodha, Angel One, others â€” subject to official API availability and terms. |
| **D-006** | **Preliminary provider findings:** Groww has an official Groww API (portfolio/data/historical endpoints; paid subscription) â€” candidate for read-only use later. INDmoney showed no public official developer API in an initial review â€” requires direct confirmation. No provider is selected. | Accepted Â· 2026-12-29 (findings) Â· Integration status **OPEN** | Sources: `groww.in/trade-api`, initial check of `indmoney.com`. Re-verify before any integration; terms may change. |
| **D-007** | **Market data strategy:** start with daily EOD prices and mutual fund NAVs; Indian and US markets; AMFI NAV integration for mutual funds; USD/INR exchange rates as a separately sourced dataset; store `source`, `as_of`, `fetched_at` and `freshness` on every price; distinguish `live`, `delayed`, `eod`, `manual`; never display stale data as live; no TradingView dependency or scraping. | Accepted Â· 2026-12-29 | Real-time quotes and true "live" data are not part of v1; no fake values when data is missing. |
| **D-008** | **Data integrity architecture:** user ownership and authentication from day one; preserve original transaction currencies; INR as default reporting currency; `Decimal`/`NUMERIC` for all financial values (no floating point); transaction and synchronization audit trails; support corporate actions and historical portfolio reconstruction; no automated trading or order execution. | Accepted Â· 2026-12-29 | Detailed in System Architecture, Database Design and Security Requirements. |
| **D-009** | **Reporting currency:** INR is the default reporting currency; each transaction preserves its original currency. | Accepted Â· 2026-12-29 | Conversions use explicit, stored FX rates with their own provenance. |
| **D-010** | **Deployment:** local development only for the initial release via Docker Compose. No cloud infrastructure, paid API subscriptions or unnecessary dependencies yet. | Accepted Â· 2026-12-29 | SaaS hosting deferred; ownership/auth keep the path open. |
| **D-011** | **Technology stack:** Next.js + TypeScript + Tailwind; Python + FastAPI; PostgreSQL + SQLAlchemy + Alembic; Pytest + Vitest + Playwright; Docker Compose. | Accepted Â· 2026-12-29 | Versions pinned at implementation. |
| **D-012** | **Kickoff governance:** documentation-only engineering kickoff; present the six documents for approval; no application code, no dependency installation and no implementation without approval. | Accepted Â· 2026-12-29 | Phase 0 documents approved as the design baseline on 2026-12-29 (see Â§5). |
| **D-013** | **Tooling integrations:** GitHub integration deferred for now. Context7 MCP is active; Playwright MCP is configured but requires Node.js/npx on the machine; PostgreSQL MCP and others deferred. | Accepted Â· 2026-12-29 | Environment state, not a product architecture decision. |
| **D-014** | **Authentication mechanism (O-19):** server-side, database-backed opaque sessions in an `HttpOnly` cookie; Argon2id password hashing via `argon2-cffi`; hashed session tokens; CSRF protection on state-changing requests; server-side expiry; login throttling; audit of authentication events; no JWTs or browser-stored bearer tokens in v1. | Accepted Â· 2026-12-29 | Detail in Â§2.1. Approved implementation requirements: enforce secure cookie settings in hosted HTTPS environments; document a localhost-only cookie configuration for local HTTP development without weakening hosted security; never expose session tokens, password hashes or credentials in logs. |
| **D-015** | **Signup and provisioning (O-12):** one initial local user provisioned only via operator-run CLI management commands inside the local stack (create + password reset); interactive hidden password input; no self-registration, no unauthenticated setup endpoint, no default/seeded/hardcoded credentials. | Accepted Â· 2026-12-29 | Detail in Â§2.2. Approved implementation requirements: implement operator-only CLI account creation and password-reset commands; passwords never passed as command-line arguments or written to logs; no default credentials or unauthenticated setup endpoint. |
| **D-016** | **Background scheduler (O-18):** APScheduler 3.11.x `AsyncIOScheduler` in the backend FastAPI lifespan, single local backend process, in-memory job store, code/config-declared schedules; jobs call shared ingestion services; single-flight and idempotent; disabled in automated tests. | Accepted Â· 2026-12-29 | Detail in Â§2.3. Approved implementation requirements: enforce the single-backend-process assumption in local deployment documentation and configuration; scheduled and manual sync operations share the same ingestion services and cannot create duplicate concurrent runs; keep scheduling disabled in automated tests. |
| **D-017** | **Storage precision and rounding (O-01):** bounded per-class `NUMERIC` (money 20,4; prices/NAV 20,6; quantities 24,8; FX 24,10; ratios 20,10); Python `Decimal` everywhere in financial paths; `ROUND_HALF_UP` as general application rounding baseline at persistence/display boundaries; no floats, no silent truncation. | Accepted Â· 2026-12-29 | Detail in Â§2.4. Approved implementation requirements: `ROUND_HALF_UP` is not applied blindly to tax calculations or provider-specific financial rules; add boundary, overflow, precision and rounding tests. Cost-basis/FX/return methodology remain governed by O-02/O-05/O-17. |
| **D-018** | **Audit-log protection (O-09):** layered database-enforced append-only guarantees â€” separate schema-owner and runtime DB roles; runtime role has only `SELECT`/`INSERT` on `audit_log`; `BEFORE UPDATE/DELETE` row trigger and `BEFORE TRUNCATE` statement trigger reject mutation; audit records written in the same transaction as the recorded action; no application update/delete paths. | Accepted Â· 2026-12-29 | Detail in Â§2.5. Approved implementation requirements: implement separate owner/runtime roles; runtime cannot update, delete or truncate audit records; database-level append-only triggers and same-transaction audit writes; owner credentials never exposed to application runtime. Hash-chain/external anchoring deferred. |
| **D-019** | **Stale-value policy in totals (O-20, Phase 1):** stale prices/FX are never relabelled as live; each stale position shows its source, freshness and `as_of` with an explicit stale warning; stale values are **included** in the headline INR total with a visible stale warning. Staleness threshold is `stale_after_days` (default 7 calendar days between effective price/FX date and valuation date; configurable via `DWORTH_STALE_AFTER_DAYS`). Unpriced and unconvertible positions stay excluded from totals with warnings (`total_is_partial=true`). | Accepted Â· 2026-12-29 | Detail in Â§2.6. Final Phase 2 methodology for staleness across asset classes / real providers remains revisitable. |
| **D-020** | **Backup, restore and retention (O-10, Phase 1 baseline):** daily local logical backup (`pg_dump`) to a local backup directory with 14-day retention, plus a documented restore procedure and a verified restore drill into a clean database. Scripted local baseline in Phase 1. | Accepted Â· 2026-12-29 | Detail in Â§2.7. Raw provider payload retention remains covered by O-08 (no raw payload archive in Phase 1). |
| **D-021** | **Manual market-security trades (supersedes the D-004 restriction on manual market-security trades):** authenticated users may manually record buy/sell transactions (`symbol`, `quantity`, `unit_price`, `trade_date`, optional `fees`/`taxes`) and dividend entries for Indian/US stocks, ETFs and mutual funds; records are clearly labelled as user-entered cost basis and valued against fetched market prices. | Accepted Â· 2026-12-29 | Detail in Â§7. Corrections supersede rather than overwrite and remain audited; manual asset accounts also include `cash_wallet` (wallet / hard cash). |
| **D-022** | **Cost-basis method (accepts O-02):** FIFO (First-In, First-Out) per `(account_id, instrument_id)` with exact `Decimal` arithmetic and `ROUND_HALF_UP` at the display/persistence boundary. | Accepted Â· 2026-12-29 | Detail in Â§7. Resolves O-02. |
| **D-023** | **Free official market-data providers (O-14/O-15/O-16):** keyless official AMFI daily NAV (`eod`) and Frankfurter/ECB USD/INR FX (`eod`), plus optional env-configured free-tier Finnhub (US stocks/ETFs) and Twelve Data; freshness always labelled honestly (`live`, `delayed`, `eod`, `manual`); no scraping and no fabricated prices. | Accepted Â· 2026-12-29 | Detail in Â§7. **Indian-coverage claim corrected by D-024 (2026-12-30, Â§8):** free Twelve Data covers US/non-Indian symbols only; Indian equities/ETFs use TejHQ EOD. D-023 otherwise remains accepted. |

---

## 2. Phase 1 Decision Records â€” ACCEPTED (2026-12-29)

These resolutions address **O-19, O-12, O-18, O-01 and O-09**. All five were
explicitly approved by the product owner on **2026-12-29** and are recorded as
Accepted decisions **D-014â€¦D-018** in Â§1. The detail below preserves the
options considered, rationale and approved implementation requirements.
Implementation of these decisions begins only after the Phase 1 implementation
plan is approved.

### 2.1 O-19 â€” Authentication Mechanism â€” **ACCEPTED** Â· 2026-12-29

**Decision (accepted 2026-12-29)**

Browser-based password authentication using **server-side, database-backed
opaque sessions** delivered in an `HttpOnly` cookie, with passwords hashed
using **Argon2id** (`argon2-cffi`).

- **Password hashing:** Argon2id through `argon2-cffi` (current release
  25.1.0; its `PasswordHasher` defaults are Argon2id, time cost 3, memory
  65,536 KiB = 64 MiB, parallelism 4, 32-byte hash, 16-byte random salt per
  password â€” the RFC 9106 low-memory profile; verified against library docs
  on 2026-12-29). Rehash on successful login when parameters change.
- **Sessions:** an opaque cryptographically random token (â‰¥ 256 bits) is
  generated at sign-in; only its SHA-256 hash is stored in
  `user_sessions.token_hash`. The raw token exists only in the user's cookie.
- **Cookie:** `HttpOnly`, `SameSite=Lax`, `Path=/`, host-only, and `Secure`
  whenever served over HTTPS. A fresh session token is issued at sign-in
  (session-fixation protection); sign-out revokes the server-side row.
- **Expiry:** server-side idle timeout plus absolute lifetime, both
  configurable (starting values: 12 hours idle, 7 days absolute).
- **CSRF:** all state-changing requests require a CSRF token (double-submit
  or synchronizer-token pattern) in addition to `SameSite=Lax`.
- **Login protection:** throttling/backoff on failed sign-ins, generic error
  messages, constant-time verification behaviour, and audit logging of
  sign-in success/failure/sign-out (no passwords or tokens logged).
- **No bearer tokens in browser storage.** No JWTs in v1.

**Approved implementation requirements (2026-12-29)**

- Keep server-side opaque sessions and Argon2id.
- Enforce secure cookie settings in hosted HTTPS environments.
- For local HTTP development, document the appropriate `localhost`-only cookie
  configuration without weakening hosted security (the hosted profile always
  enforces `Secure`; the local-development profile is restricted to
  `localhost`).
- Never expose session tokens, password hashes or credentials in logs.

**Options considered**

| Option | How it works | Pros | Cons | Verdict |
|---|---|---|---|---|
| **DB-backed opaque sessions + HttpOnly cookie** | Random token in cookie; hash stored in `user_sessions`; lookup per request | Immediate revocation/logout; no token accessible to JavaScript; simple for a browser-only app; works across multiple API instances via shared PostgreSQL; schema already exists | One indexed DB lookup per request (negligible locally); requires CSRF protection | **Recommended** |
| Signed-cookie sessions (stateless) | Session payload signed into the cookie (e.g. framework session middleware) | No server-side storage; simple to start | Revocation and forced logout are unreliable; signing-key rotation; payload visible to client (signed, not encrypted); cookie size limits | Rejected as primary |
| JWT access + refresh tokens | Short-lived signed access token, longer refresh token | Stateless verification; suits mobile or third-party API clients | Revocation is complex (denylists, refresh rotation/reuse detection); browsers must store tokens somewhere accessible to JS (XSS risk) or fall back to cookies + CSRF; key management; unnecessary for one web client | Deferred; possible future addition for machine/API clients |
| OAuth2/OIDC or managed auth service (Auth0, Clerk, Cognito, Keycloak) | External identity provider handles login/MFA | Offloads auth, adds MFA/SSO | Cloud dependency and/or cost, extra operational service, conflicts with local-only / no paid services; overkill for one local user | Deferred (revisit for SaaS) |
| HTTP Basic auth | Credentials sent on every request | Trivial to implement | Password sent repeatedly, no real session/logout/rotation, poor UX and no rate-limit story | Rejected |
| API keys | Static key per client | Simple machine access | Not user authentication; no sessions/rotation UX | Not applicable for the web app |

**Rationale**

DB-backed opaque sessions give the strongest practical security for a
browser-based local application with the least complexity: the browser never
holds a readable credential, access can be revoked immediately at sign-out or
by an administrator/DBA, and no cryptographic token design has to be invented
or maintained. The existing `user_sessions` table and `users.password_hash`
column were designed for this. JWT/OIDC add moving parts (key management,
revocation, external dependencies) that do not pay for themselves until there
are machine clients or a hosted multi-user service.

**Implications**

- **Security:** memory-hard Argon2id makes offline cracking expensive; hashed
  session tokens mean a database read does not yield usable sessions;
  `HttpOnly` prevents token theft via XSS; CSRF protection plus `SameSite`
  mitigates cross-site request forgery; server-side revocation and login
  throttling limit abuse. A stolen password is still a risk â€” MFA/passkeys are
  the logical future addition.
- **Financial accuracy and audit:** the authenticated user identity is the
  sole source for `user_id` and `audit_log.user_id`/`entered_by`; no financial
  amount is trusted from the client. Session expiry never changes data.
- **Future scalability:** the sessions table is shared state in PostgreSQL, so
  more API instances can use it unchanged. SaaS additions (registration, email
  verification, password reset, MFA/passkeys, optional OIDC/SSO) are additive
  and do not alter the session model. If machine/API clients are needed later,
  issue scoped API tokens separately rather than repurposing session cookies.

**Assumptions and follow-up items**

- The frontend and API are served from the same site (e.g. `localhost` on
  different ports locally, or subdomains when hosted) so `SameSite=Lax` cookies
  are sent on API calls; exact cookie/domain setup for hosted deployment will
  be specified with the hosting decision.
- HTTPS termination exists in any hosted deployment; `Secure` cookies are
  enforced there.
- Session lifetimes: 12 h idle / 7 days absolute are the accepted starting
  values.
- Password policy (starting point: minimum 12 characters, no forced
  composition rules, maximum length limit for DoS protection) and throttling
  thresholds are Phase 1 implementation details to confirm; an offline
  breach-corpus check is out of scope for v1.
- Argon2id parameters should be benchmarked on target hardware before being
  locked; defaults above are the starting point.
- MFA/passkeys, "remember me", password change/reset through the UI, and API
  tokens are out of scope for Phase 1 (operator CLI reset is covered under
  O-12).
- Exact CSRF token mechanics and session-cleanup schedule are implementation
  details to be reviewed in Phase 1.

---

### 2.2 O-12 â€” Signup and Provisioning â€” **ACCEPTED** Â· 2026-12-29

**Decision (accepted 2026-12-29)**

**One initial local user, provisioned only through operator-run CLI management
commands** in the backend (run inside the local stack). No unauthenticated
setup page and no self-registration endpoint in v1.

- The command prompts interactively for email and password with hidden input.
  Passwords are never accepted as command-line arguments or environment
  variables.
- The password is hashed with Argon2id (O-19) before storage; no plaintext or
  reversible password storage at any point.
- The command is idempotent-safe: it refuses to create a duplicate email and
  reports clearly if a user already exists. Creating additional users is
  blocked by default in v1 (the schema supports them; the product surface
  does not expose it yet).
- A companion operator CLI command resets a local user's password (forgotten
  password / recovery), with the same hashing rules and an audit entry.
- Self-registration is **not implemented** in v1; the architecture keeps the
  `users` table, ownership columns and auth service ready for a future
  registration + email-verification flow without schema redesign.
- No default, seeded, shared or hardcoded credentials.

**Approved implementation requirements (2026-12-29)**

- Implement the operator-only CLI account creation and password-reset
  commands.
- Ensure passwords are never passed as command-line arguments or written to
  logs.
- Do not introduce default credentials or an unauthenticated setup endpoint.

**Options considered**

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Operator CLI provisioning (recommended)** | No public/unauth bootstrap surface; race-free; password chosen interactively and never stored in env; works identically locally and later via server shell; simple to test | Requires shell access to the local stack (already true for the owner) | **Recommended** |
| First-run web setup page | Friendlier first experience | Must expose an unauthenticated endpoint until the first user exists; race conditions and misconfiguration risk if ever reachable; extra security review and tests | Rejected for v1 |
| Seed credentials from environment variables | Easy with Docker Compose | Password sits in `.env`/process environment and can leak into backups/logs; encourages weak reused passwords; env drift | Rejected (tests may use fixtures instead) |
| Open self-registration | Standard SaaS flow | Unnecessary complexity now (email verification, abuse controls, rate limits, password reset); larger attack surface | Deferred to SaaS phase |
| Hardcoded/default admin credentials | None | Severely insecure | Prohibited |

**Rationale**

CLI provisioning matches the personal-first, local-only reality: the operator
already controls the machine and Docker Compose. It removes the riskiest part
of a fresh deployment â€” an unauthenticated "create the first admin" path â€” and
keeps secrets out of environment files. Because the data model and auth
service are already multi-user capable, adding web signup later is a feature
addition, not a re-architecture.

**Implications**

- **Security:** no bootstrap window and no default credentials; password entry
  is interactive and not visible in shell history or process listings; the
  reset path is operator-gated and audited. The CLI must be reachable only
  from inside the local backend container/host, not through the public API.
- **Financial accuracy and audit:** the created user ID becomes the owner of
  all subsequently created data; the reset command records an audit event
  without exposing password material.
- **Future scalability:** `users` already supports many rows; future
  registration adds endpoints, verification and password-reset tokens with no
  breaking schema change. Multi-user onboarding policies are deferred (O-25).

**Assumptions and follow-up items**

- The owner can run Docker Compose commands to create/reset the account.
- The operator password-reset CLI command is included in Phase 1 for
  practical local recovery (accepted).
- Exact command names/UX and password policy tuning (O-19) are Phase 1
  implementation details; a browser-based "first-run setup" remains
  deferred and would require a new accepted decision.
- User email verification is not required for an operator-created local
  account.
- Transactional email for password reset is out of scope.

---

### 2.3 O-18 â€” Background Scheduler â€” **ACCEPTED** Â· 2026-12-29

**Decision (accepted 2026-12-29)**

**APScheduler 3.11.x `AsyncIOScheduler` started inside the backend FastAPI
application lifespan**, in the single local backend process, using the
in-memory job store. Schedules are declared in code/configuration (not editable
at runtime).

- **Version:** pin the 3.x stable line (3.11.4 is the current stable release
  on PyPI as checked on 2026-12-29; the 4.x line is still pre-release, so it is
  not used for core infrastructure).
- **Job design:** each scheduled job is a thin wrapper that calls the same
  ingestion service used by the authenticated manual "sync now" action. No
  business logic lives in scheduler callbacks.
- **Configuration:** scheduler enabled by a setting (disabled in automated
  tests); schedules are timezone-aware and declared per dataset (EOD prices,
  AMFI NAV, USD/INR FX, future provider syncs), set after each publisher's
  publication time with a safety buffer. Exact daily timings are confirmed in
  Phase 2 when real sources are enabled.
- **Reliability guards:** single-flight guard per provider/scope so scheduled
  and manual runs cannot process the same scope concurrently; every job is
  idempotent (sync runs + natural-key deduplication); `max_instances=1`,
  coalescing of missed triggers, bounded misfire grace, provider call timeouts
  and error capture in the sync-run record; graceful scheduler shutdown.
- **Missed runs:** because the job store is in memory, a run missed while the
  app was stopped is not replayed from a job store. Ingestion backfills
  missing dates since the last successful sync (on restart or the next
  scheduled/manual trigger); the manual "sync now" action covers user-driven
  catch-up.
- **Observability:** jobs produce ordinary `sync_runs` with `trigger =
  scheduled` or `manual`; the same sync history UI shows their status.

**Approved implementation requirements (2026-12-29)**

- Use APScheduler as proposed.
- Enforce the single-backend-process assumption in local deployment
  documentation and configuration.
- Ensure scheduled and manual sync operations share the same ingestion
  services and cannot create duplicate concurrent runs.
- Keep scheduling disabled in automated tests.

**Options considered**

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **APScheduler 3.x in-process** | Lightweight, pure Python, cron-style timezone-aware triggers, no extra container or broker; jobs are the same service functions; easy to test | Runs inside one backend process â€” multiple replicas/workers would need a leader/worker arrangement; in-memory job store does not replay missed runs (mitigated by backfill and idempotency) | **Recommended** |
| APScheduler 4.x | Async-native, external data stores/event brokers for multi-node | Still pre-release (4.0.0a6) as of 2026-12-29; API churn risk in core infrastructure | Rejected for now; revisit when stable |
| Celery + Redis/RabbitMQ + beat | Mature distributed task queue, retries, scheduling | Adds broker, worker and beat processes and significant operational complexity for daily EOD syncs of a personal portfolio | Overkill / rejected |
| Separate scheduler container or cron sidecar calling the backend | Clear process separation; language-neutral cron | Extra container/sidecar and internal auth or job HTTP surface; duplicate configuration; more local moving parts | Not needed for v1 |
| Host OS scheduler (Task Scheduler / cron) invoking a CLI | No new library | OS-specific setup, depends on the host and container running, hard to reproduce across machines | Rejected as primary |
| FastAPI `BackgroundTasks` or raw asyncio loop | Already available | No scheduling semantics, misfire or concurrency handling; fragile | Rejected |
| Huey / arq / Dramatiq | Lighter task queues with retries | Still an extra dependency/broker for little benefit over APScheduler here | Not now |

**Rationale**

Daily EOD/NAV ingestion is a small number of low-frequency, idempotent jobs.
APScheduler in-process gives cron semantics with zero new infrastructure and
keeps job code in the normal service layer. The single-process caveat is
acceptable for local Docker Compose and is explicitly documented; moving to a
dedicated worker or advisory-lock leadership later is a deployment change, not
a rewrite, because job bodies are plain service functions.

**Implications**

- **Security:** no new network service or internal unauthenticated trigger
  endpoint; jobs run with the backend's privileges and read-only provider
  access; sync runs record the trigger and are audited. Scheduler settings are
  validated at startup.
- **Financial accuracy:** timezone-aware schedules run after data publication;
  single-flight and idempotency prevent duplicate transactions/prices even if
  a run is triggered twice; missed days are recovered by dated backfill, so
  freshness (not completeness of some external queue) is the only issue.
- **Future scalability:** in-process scheduling assumes one backend
  process/replica in local mode. For hosted/multi-instance deployment, the
  same job functions move to one dedicated worker container, or scheduling is
  guarded by a PostgreSQL advisory lock. Durable job stores/queues can be
  adopted then without changing job logic.

**Assumptions and follow-up items**

- Local release runs the backend as a single process (one Uvicorn worker);
  running multiple workers would start multiple schedulers. This assumption
  must be enforced/validated in configuration and documented in local
  deployment documentation; the single-flight guard is a second line of
  defense.
- The machine may be off at scheduled times; backfill + manual trigger is the
  accepted recovery path. The exact catch-up behaviour (automatic on start
  vs. on next run) is to be confirmed.
- Exact daily schedule times per dataset (IST/ET publication timing) are
  confirmed in Phase 2.
- Retry/backoff policy and provider timeout values are implementation details
  for Phase 2.
- Whether the manual "sync now" should await completion or return the
  sync-run resource is an API design detail (proposed: return the run
  resource and show status).

---

### 2.4 O-01 â€” Storage Precision and Scale â€” **ACCEPTED** Â· 2026-12-29

**Decision (accepted 2026-12-29)**

All financial values are stored as PostgreSQL `NUMERIC` (exact decimal) with
**explicit, per-semantic-class precision and scale**; never `float`/`double
precision`, never unconstrained numeric columns.

| Value class | PostgreSQL type | Approximate capacity | Rationale |
|---|---|---|---|
| **Monetary amounts** (gross/net amounts, fees, taxes, cost basis, dividends, manual valuations) | `NUMERIC(20, 4)` | Â±9,999,999,999,999,999.9999 (â‰ˆ 10^16, 4 dp) | Covers INR/USD settlement (2 dp) plus 2 extra decimal places for source-reported sub-paisa values and cost allocations; 16 integer digits is far beyond any personal or small-institution portfolio. |
| **Unit prices and NAVs** (EOD close, NAV, last) | `NUMERIC(20, 6)` | Â±99,999,999,999,999.999999 (â‰ˆ 10^14, 6 dp) | AMFI NAVs carry up to 4 dp; Indian prices 2 dp; US prices 2â€“4 dp; 6 dp preserves source precision and avoids rounding genuine quote precision. Derived per-unit values are computed in working precision, not stored as quotes. |
| **Quantities / units** (shares, MF units, grams) | `NUMERIC(24, 8)` | Â±99,999,999,999,999,999.99999999 (â‰ˆ 10^16, 8 dp) | Mutual fund units use 3â€“4 dp; fractional US shares commonly use up to 6 dp; 8 dp is future-proof without losing exactness for whole-unit holdings. |
| **FX rates** (1 base = rate Ã— quote) | `NUMERIC(24, 10)` | Â±99,999,999,999,999.9999999999 (â‰ˆ 10^14, 10 dp) | Conversion multiplies large amounts by the rate; 10 dp avoids introducing conversion error from quote rounding and supports inverse/cross rates. |
| **Ratios, rates, percentages, return factors** (split/bonus ratios, yields, weights, returns) | `NUMERIC(20, 10)` | Â±9,999,999,999.9999999999 (â‰ˆ 10^10, 10 dp) | Stored as decimal fractions (0.05 = 5%, 1.085 = growth factor) unless a column is explicitly documented otherwise; 10 dp gives ample precision for allocation weights and return factors. Percentages are converted only at the display boundary. |

**Computation and rounding rules (accepted)**

1. **Decimal only:** Python `Decimal` everywhere in financial paths;
   `float` is prohibited and should be guarded by a static check/test.
   SQLAlchemy models use `Numeric(..., asdecimal=True)`; API responses
   serialize decimal values as strings, never JSON floats.
2. **Working precision:** calculations run in a Decimal context with at least
   28 significant digits (Python default); analytics may raise it locally.
   No intermediate rounding except where a documented formula requires a
   rounding step.
3. **Rounding at boundaries only:** values are quantized to the target
   column/display scale with **`ROUND_HALF_UP`** (ties away from zero) at the
   persistence boundary and at display; never use Python's built-in `round()`
   for money (banker's rounding). Totals sum full-precision values and round
   once at the end, never the sum of already-rounded components.
   `ROUND_HALF_UP` is the **general application rounding baseline**; it is not
   applied blindly to tax calculations or provider-specific financial rules,
   which must follow their own documented rules (governed by O-02, O-17 and
   O-22).
4. **Display:** INR/USD monetary values to 2 decimal places; quantities and
   prices per their source precision (trailing zeros trimmed) with full value
   available on inspection; percentages to 2 decimal places.
5. **Overflow / over-precision:** ingestion validates range and scale of
   provider values. A value exceeding the declared scale is a validation
   error to be surfaced (and resolved by revisiting this decision), not
   silently truncated or rounded.
6. **Derived values** (e.g., average cost, allocation weights, returns) keep
   full working precision in computation; anything persisted uses the column
   scales above. Cost-basis allocation residuals and tax rounding are governed
   by O-02 / O-17 and jurisdictional rules â€” not by this decision.

**Approved implementation requirements (2026-12-29)**

- Adopt the proposed `NUMERIC` precision and `Decimal`-based calculations.
- Keep `ROUND_HALF_UP` as the general application rounding baseline, but do
  not apply it blindly to tax calculations or provider-specific financial
  rules.
- Add boundary, overflow, precision and rounding tests.
- Do not silently truncate values or introduce floating-point arithmetic into
  financial calculations.

**Options considered**

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Per-class bounded `NUMERIC(p, s)` (recommended)** | Exact decimal; semantic clarity; consistent scale per field; uniform rounding and validation; bounds catch bugs | Requires discipline mapping each column to a class; scale must be revisited if a real source needs more | **Recommended** |
| One uniform high-scale `NUMERIC` for everything (e.g. `NUMERIC(30, 12)`) | Simplest rule; no recalculation when needs change | False precision and blurry semantics; money, units and rates can be confused; larger indexes/values on average; doesn't eliminate the need for semantic care | Rejected |
| Unconstrained `NUMERIC` | Preserves any input scale | Inconsistent scales break comparisons/idempotency; no range guard; more storage; harder to reason about rounding | Rejected |
| Integer minor units (`BIGINT` paise/cents) | Fast, exact for 2-dp currencies | Cannot naturally hold sub-minor-unit source values, fractional units, NAV/Ratio/FX precision without secondary scaling conventions; multi-currency minor units vary; error-prone across asset classes | Rejected |
| `REAL` / `DOUBLE PRECISION` (binary floating point) | Fast, small | Cannot represent decimal fractions exactly; accumulation/rounding errors; violates D-008 | Prohibited |

**Rationale**

Per-class `NUMERIC` is the sweet spot: exact decimal storage, consistent
scale per semantic type, and digits chosen to hold every value a real source
or derived calculation is expected to produce without pushing rounding into
the data. Scales are deliberately wider than the common presentation
precision (2 dp for money, 2 dp for INR stock prices, 4 dp for NAV/units) so
that source precision is not lost and currency conversion/analytics have
headroom. Bounded types keep the schema honest about what each column means.
The cost â€” a few bytes per value â€” is negligible for a personal portfolio
database.

**Implications**

- **Financial accuracy:** exact decimal arithmetic eliminates binary float
  drift; storage scales accommodate real source precision; a single declared
  rounding mode and boundary discipline make results reproducible and
  testable (rounding edge cases become explicit tests).
- **Security / integrity:** bounded columns plus range checks reject corrupt
  or malicious extreme values early; deterministic decimal handling prevents
  subtle display/aggregation inconsistencies; provenance fields remain
  unchanged.
- **Future scalability:** these scales cover personal through small
  multi-user SaaS volumes without migration. If a future asset class (e.g.
  bonds, fractional units) needs more scale, that is a targeted Alembic
  migration and a superseding decision, not a redesign. JSON/API decimal
  strings remain stable across services.

**Assumptions and follow-up items**

- Provider data (AMFI NAV file, chosen US EOD source, broker feeds) fits
  within these scales â€” to be verified in Phase 2 before enabling each
  provider; values outside are flagged per rule 5.
- `ROUND_HALF_UP` is the accepted general application baseline. The
  residual-allocation method for proportional allocations (lots, fees, taxes)
  and tax/provider-specific rounding rules remain to be confirmed under
  O-02/O-17/O-22.
- Tax-specific rounding rules by jurisdiction are not assumed here.
- Exact decimals for returns/percentages stored in analytics outputs may need
  more than 10 dp in Phase 3; not a Phase 1 concern.
- The storage scales complement, but do not settle, cost-basis method (O-02)
  and return methodology (O-17).

---

### 2.5 O-09 â€” Audit-Log Protection â€” **ACCEPTED** Â· 2026-12-29

**Decision (accepted 2026-12-29)**

Protect the audit log with **layered database-enforced append-only
guarantees**, plus application discipline:

1. **Separate database roles.**
   - `dworth_owner` (schema owner): owns tables and runs Alembic migrations;
     its credentials are used only by the migration process, never by the
     running backend.
   - `dworth_app` (runtime role): used by the FastAPI backend. It receives
     DML privileges on business tables as needed, but on `audit_log` it
     receives **`SELECT` and `INSERT` only**. `UPDATE`, `DELETE` and
     `TRUNCATE` are explicitly revoked, as are default privileges for
     `PUBLIC`.
   - The runtime role cannot run DDL, drop or alter tables.
2. **Database triggers on `audit_log`.** A `BEFORE UPDATE OR DELETE` row
   trigger and a `BEFORE TRUNCATE` statement trigger raise an exception, so
   the log rejects mutation even if a grant is later misconfigured. (A
   `DELETE` trigger does not fire for `TRUNCATE`, hence the separate
   statement trigger.)
3. **Same-transaction writes.** The Audit service inserts the audit record in
   the same database transaction as the action it records. A committed
   financial change always has its audit record; a failed transaction leaves
   neither. The application exposes no update/delete operations on the audit
   log.
4. **Deferred hardening (not in Phase 1 baseline):** a hash chain
   (`prev_hash` / `entry_hash`) with a verification command, external
   anchoring of chain heads, and `pgaudit`-style database audit logging.
   These add tamper *evidence* beyond the local threat model and are revisited
   with hosted/SaaS deployment.

**Approved implementation requirements (2026-12-29)**

- Implement separate database owner and runtime roles.
- Ensure the runtime role cannot update, delete or truncate audit records.
- Apply database-level append-only triggers and same-transaction audit writes.
- Never expose database owner credentials to the application runtime.

**Options considered**

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Application-level append-only only (no update/delete code paths) | Zero infrastructure | An SQL bug, compromised app process or malicious internal call using the app DB connection can still modify/delete rows | Insufficient alone |
| **Least-privilege DB roles (runtime vs owner) + revoking UPDATE/DELETE/TRUNCATE on `audit_log` (recommended core)** | Enforced by PostgreSQL for normal application operations; standard feature; protects against app bugs and compromised app credentials; works locally and hosted | Requires role/privilege setup in Docker init and two connection configurations (runtime vs migrations); owner/superuser can still alter the table if those credentials are compromised | **Recommended core** |
| **Triggers that reject UPDATE/DELETE/TRUNCATE (recommended complement)** | Defense-in-depth at row/statement level even with wrong grants; trivial overhead | Can be dropped/disabled by the table owner deliberately; error path must be tested | **Recommended complement** |
| Hash chain / tamper-evident log | Makes undetected tampering (even by the owner) difficult; useful audit evidence | Adds serialization/locking on inserts, verification tooling, genesis/anchor management; deleting the whole chain is still possible unless anchored externally | Deferred (optional Phase 2+) |
| `pgaudit` / PostgreSQL statement logging | DBA/compliance visibility of all statements | Operational/log-volume overhead; not tamper-proof against someone with host access; not needed for local single-user | Deferred |
| Separate audit database / WORM storage / external SIEM | Strongest isolation | Infrastructure and complexity far beyond a local Docker Compose release | Rejected for now |

**Rationale**

The concrete requirement is that financial and ingestion audit records
*cannot be silently modified or deleted through normal application
operations*. Running the backend as a least-privilege role that lacks
`UPDATE`, `DELETE` and `TRUNCATE` on `audit_log` meets that requirement at
the database level, not merely by convention. Triggers add a second barrier
in case a privilege is misgranted in a future migration. Keeping the owner
role exclusively for migrations means the application never holds credentials
that could disable these protections. Hash chains and external anchoring are
valuable for a hosted multi-user service with compliance needs but are
disproportionate complexity for a local single-user release.

**Implications**

- **Security:** normal operations â€” including a buggy endpoint, an injection
  that executes DML as the app, or a stolen runtime DB credential â€” cannot
  alter or delete audit rows. Audit records contain actor, action, entity,
  changed-field diffs and timestamps, never secrets. The table owner/host
  superuser remains a trusted role; protection against a deliberate DBA/host
  compromise is explicitly out of scope (addressed partly by future hash
  chaining and backups).
- **Financial accuracy and traceability:** manual valuations, superseding
  corrections, ingestion applications and configuration changes remain
  reconstructable. Same-transaction writes prevent "action without audit" or
  "audit without action" states.
- **Future scalability:** the role/privilege and trigger pattern scales
  unchanged to a hosted PostgreSQL instance. Restricting `audit_log` also
  keeps future read-only reporting roles simple. Hash-chain columns, if
  later added, are additive migrations and do not disrupt existing rows if
  designed with a configurable genesis.

**Assumptions and follow-up items**

- Local Docker Compose initialization creates the roles, grants and default
  privileges before the backend starts; migrations run as the owner. The
  backend runtime environment never receives owner/superuser credentials.
- The threat model excludes OS/host compromise and deliberate action by the
  database owner/superuser (documented in Security Requirements Â§1).
- Whether to also add column-level immutability triggers on financial tables
  (e.g., blocking in-place amount edits on `manual_valuations` and
  `transactions` financial fields while permitting the `status` â†’ superseded
  transition) is proposed for review in Phase 2; Phase 1 relies on service
  rules plus audit logging for those tables.
- Whether a hash chain is wanted before any hosted/SaaS release (deferred).
- Backups are governed by D-020 (Â§2.7); audit retention is a separate open item.

---

### 2.6 O-20 â€” Stale-Value Policy in Totals (Phase 1) â€” **ACCEPTED** Â· 2026-12-29

**Decision (D-019).** Stale prices/FX are never relabelled as live. Every
position retains `price.source`, `price.freshness`, `price.as_of`,
`fx.source`, `fx.freshness`, `fx.as_of` and `holding_source`; a position is
marked `is_stale` and carries a warning when an effective price/FX date is more
than `stale_after_days` (default 7) calendar days before the valuation date.
Stale values remain **included** in the headline INR total and the dashboard
shows a clear stale-value warning alongside the total. Unpriced and
unconvertible positions remain excluded from totals with warnings and set
`total_is_partial=true`. Mixed-feed accounts remain excluded and flagged
(O-07 working assumption).

**Rationale.** For a personal tracker, dropping an otherwise valid last-known
EOD value would understate the portfolio more severely than showing it with an
unmistakable stale label. Keeping provenance and warnings explicit satisfies
the "never display stale data as live" rule (D-007).

**Implications.** `stale_count`, `is_stale` and warning text are part of the
valuation contract and the dashboard UI. Tests cover the threshold boundary,
configuration override and non-relabelling. The threshold definition may be
refined for real providers in Phase 2.

---

### 2.7 O-10 â€” Backup, Restore and Retention (Phase 1 Baseline) â€” **ACCEPTED** Â· 2026-12-29

**Decision (D-020).** Phase 1 uses a local, scripted daily logical backup
(`pg_dump`, custom format) written to a local backup directory outside the
database volume, keeping 14 daily backups (older backups pruned). The runbook
documents a restore into a clean database and a verified restore drill; the
drill result is recorded before Phase 1 exit. Raw provider payload retention is
governed by O-08 (no raw payload archive in Phase 1).

**Rationale.** Daily logical dumps with two-week retention are proportionate to
a local single-user release, recover from accidental data loss or a bad
migration, and can later be scheduled by the host OS. Custom-format dumps allow
selective restore and integrity checks with `pg_restore`.

**Implications.** `infrastructure/backup/` provides the backup/restore scripts
and runbook; a restore drill into a clean database is executed and logged
before Phase 1 exit. Off-host encryption, PITR and hosted backups remain out of
scope for Phase 1.

---

## 3. Open Decisions

The Phase 1 items O-01, O-09, O-12, O-18, O-19 (D-014â€¦D-018 in Â§1; detail in
Â§2) and O-20 / O-10 (D-019, D-020 in Â§1; detail in Â§Â§2.6â€“2.7) are **ACCEPTED**
(2026-12-29) and are no longer open. All items below remain **OPEN**.
Implementing an OPEN item's behaviour without an accepted decision is a defect.
The [Phase 1 Implementation Plan](../architecture/PHASE_1_IMPLEMENTATION_PLAN.md)
identifies which of these items affect Phase 1 and proposes how they are
handled pending resolution.

### Data Precision and Financial Methodology

| ID | Open decision | Context / proposal | Needed before |
|---|---|---|---|
| **O-03** | **Corporate-action handling** â€” sourcing (provider vs derived), which action types, when applied, how bonus/split ratios are verified, how historical charts are adjusted, correction of erroneous actions. | Must be auditable and prevent retroactive silent changes. | Phase 2 |
| **O-04** | **Dividend and income treatment** â€” represented as corporate action vs transaction (or both), withholding tax, reinvestment, interest/accrual for fixed income, separation from capital gains. | Must keep income distinct from capital gains. | Phase 2 (data capture); Phase 3 (analytics) |
| **O-05** | **FX conversion policy** â€” USD/INR source; which date's rate is used (trade date, valuation date, payment date); weekend/holiday carry-forward; treatment of realised vs unrealised FX gains in P&L. | Rates remain a separately sourced dataset (D-007). Recommended source: RBI/FBIL reference rate (needs confirmation). **Phase 1 provisional rule approved 2026-12-29** (plan Â§7): latest stored FX rate with rate date `â‰¤` valuation date, with rate/source/date exposed; no carry-forward or FX gain logic in Phase 1. Final policy remains OPEN before Phase 2. | Phase 2 |
| **O-17** | **Return methodology conventions** â€” XIRR day-count and solver tolerances, CAGR applicability (point-to-point only), TWR if/when offered, annualisation for periods under a year, treatment of fees and taxes, definition boundaries of realised/unrealised P&L. | Each formula requires a methodology note and independent tests. | Phase 3 |
| **O-26** | **Analytics for snapshot-only accounts** â€” which metrics (e.g. XIRR, realised P&L, historical returns) are available when a provider supplies only position snapshots and possibly reported cost basis. | Must show limitations explicitly; never invent past cash flows. | Phase 3 |

> **O-02** was resolved on 2026-12-29 by **D-022** (Â§7) â€” FIFO cost-basis per
> `(account_id, instrument_id)` with exact `Decimal` arithmetic and
> `ROUND_HALF_UP` at the display/persistence boundary. It is no longer open.

> **O-20** was resolved on 2026-12-29 by **D-019** (Â§2.6) â€” stale values are
> included in the headline total, clearly flagged, and never relabelled as
> live. It is no longer open.

### Providers and Market Data Sources

| ID | Open decision | Context / proposal | Needed before |
|---|---|---|---|
| **O-13** | **Real provider selection and terms** â€” first Indian broker/portfolio provider; US broker/portfolio provider; approval of any paid plan. | Groww official API exists (paid) â€” candidate; INDmoney â€” no public API found; Upstox/Dhan/Zerodha Kite Connect/Angel One unevaluated. Use official APIs only. | Real-provider milestone / Phase 2 |
| **O-14** | **AMFI NAV ingestion specifics** â€” file source/format, scheme-code mapping, scheme name changes, direct vs regular plans, closed-ended schemes, publication schedule and handling of missing/stale NAV days. | Official AMFI data selected; mapping rules need design. | Phase 2 |
| **O-15** | **US EOD price provider** â€” vendor selection, cost, licensing, coverage of US ETFs, handling splits/dividends. | Candidate list not evaluated; no subscription without approval. | Phase 2 |
| **O-06** | **Instrument identifier strategy** â€” ISIN-first for Indian securities, ticker+exchange conventions for US securities, mapping to provider symbols, scheme codes; how generic/manual assets (physical gold, cash, FD) are modelled. | Proposed in Database Design Â§4.3. **Phase 1 working assumption approved 2026-12-29** (plan Â§7): implement Â§4.3 fields/constraints with fixture-only identifiers; generic manual assets consistent with DB design. Final decision before Phase 2. | Phase 2 |
| **O-07** | **Snapshot vs ledger precedence and reconciliation** â€” what happens when a provider returns holdings snapshots vs transactions; how snapshot deltas that look like trades are treated; how discrepancies are surfaced; whether records missing from a later sync are ever removed. | No silent deletion or overwrite. **Phase 1 working assumption approved 2026-12-29** (plan Â§7): one feed type per account in fixtures; mixed-feed accounts rejected/flagged; reconciliation deferred. Final decision before Phase 2. | Phase 2 |

> **O-16** was resolved on 2026-12-29 by **D-023** (Â§7) and reconfirmed by
> **D-024** (Â§8, 2026-12-30) â€” USD/INR FX uses the official **Frankfurter /
> ECB** reference rates: keyless, EOD, historical; it remains a separately
> sourced dataset from security prices (D-007/D-009). Publication-timing and
> holiday handling for conversion dates stay under **O-05** (still open;
> D-024 preserves the provisional valuation-date FX rule). It is no longer
> open.

### Platform, Security and Operations

| ID | Open decision | Context / proposal | Needed before |
|---|---|---|---|
| **O-08** | **Valuation snapshots and raw payload archiving** â€” compute valuations on read vs materialize daily snapshots; whether raw provider payloads are stored (privacy/storage trade-off). | **Phase 1 working assumption approved 2026-12-29** (plan Â§7): compute valuations on read; store `raw_hash` only, no raw payload archive; finalize before first real provider. | Phase 2 / real-provider milestone |
| **O-11** | **Row-Level Security (RLS)** â€” adopt PostgreSQL RLS as defense-in-depth for ownership in addition to application scoping. | Optional future hardening, more relevant for SaaS. | Post-v1 |
| **O-21** | **Transaction correction/reconciliation policy** â€” how provider corrections and user-initiated disputes are recorded; how corporate action adjustments are displayed. | Corrections are audited superseding records; no manual transaction editing in v1. | Phase 2 |
| **O-25** | **SaaS migration decisions** â€” hosting topology, billing, registration/verification, tenant limits. | Explicitly deferred (D-010). | Post-v1 |

> **O-10** was resolved on 2026-12-29 by **D-020** (Â§2.7) â€” daily local
> `pg_dump` with 14-day retention, documented restore runbook and verified
> restore drill. Raw provider payload retention remains covered by O-08. It is
> no longer open.

### Phase 4 Features

| ID | Open decision | Context | Needed before |
|---|---|---|---|
| **O-22** | **Tax reporting jurisdiction and rules** â€” which country's tax rules, assessment years, reporting formats. | No tax treatment may be assumed. | Phase 4 |
| **O-23** | **AI-assisted explanation guardrails** â€” model/provider, data grounding, disclaimers, audit of explanations, prohibition on advice and recommendations. | Explanations only; must use backend-computed data. | Phase 4 |
| **O-24** | **Watchlists and monitoring scope** â€” instrument coverage, alert channels, data freshness handling. | Same provenance rules as holdings. | Phase 4 |
| **O-27** | **Benchmarking data source and methodology** â€” index data licensing, total-return vs price-return, rebalancing and comparison conventions. | Data licensing constraints apply. | Phase 4 |

---

## 4. Decision Process

1. Any significant technical or product choice is recorded here with an ID,
   status, date and rationale.
2. Status flow: `Open` â†’ `Proposed` â†’ `Accepted` (approved by product owner)
   or `Rejected`. Accepted decisions are superseded, never edited in place.
3. Implementing an OPEN or PROPOSED item's behaviour without an accepted
   decision is a defect.
4. Architecture-relevant rationale (alternatives considered, trade-offs) may
   also be expanded into a standalone ADR under `docs/decisions/` if a decision
   needs more than a register entry.
5. Financial methodology decisions must include formula, assumptions, worked
   example, edge cases and the planned automated tests before acceptance.

---

## 5. Approval Record

| Item | Version | Status | Approved by | Date |
|---|---|---|---|---|
| PRD, System Architecture, Database Design, Implementation Roadmap, Technical Decisions Register, Security Requirements | 0.1 | **Approved baseline** (subject to Phase 1 decision review) | Product owner | 2026-12-29 |
| Proposed resolutions: O-19 authentication, O-12 provisioning, O-18 scheduler, O-01 storage precision, O-09 audit-log protection | Register 0.2 / proposals | PROPOSED â€” pending approval (historical; superseded by the acceptance below) | â€” | â€” |
| O-19 authentication, O-12 provisioning, O-18 scheduler, O-01 storage precision, O-09 audit-log protection (D-014â€¦D-018) | Register 0.3 / Â§Â§2.1â€“2.5 | **Accepted**, with approved implementation requirements | Product owner | 2026-12-29 |
| Phase 1 Implementation Plan (`docs/architecture/PHASE_1_IMPLEMENTATION_PLAN.md`) | 0.1 | **Approved** â€” Phase 1 implementation authorized; scope, T0â€“T12 and environment prerequisites approved | Product owner | 2026-12-29 |
| O-20 stale-value policy (D-019) | Register 0.5 / Â§2.6 | **Accepted** â€” include stale values in the headline total with visible stale warnings, never relabel as live, default 7-day threshold configurable | Product owner | 2026-12-29 |
| O-10 backup/restore baseline (D-020) | Register 0.5 / Â§2.7 | **Accepted** â€” daily local `pg_dump`, 14-day retention, documented restore runbook and verified restore drill | Product owner | 2026-12-29 |
| D-021 manual market-security trades, D-022 FIFO cost-basis (accepts O-02), D-023 free official market-data providers | Product decisions / Â§7 | **Accepted** | Product owner | 2026-12-29 |
| D-024 free market-data stack (corrects the D-023 Indian-coverage claim) | Register 0.6 / Â§8 | **Accepted** â€” TejHQ EOD for Indian stocks/ETFs/gold ETFs (personal single-owner use per TejHQ terms; EOD only, never live), AMFI NAV for Indian mutual funds, Frankfurter/ECB USD/INR, Finnhub + Twelve Data for US symbols only; no paid services or scraping | Product owner | 2026-12-30 |

> **Phase 1 resolutions D-014â€¦D-020 are accepted. Phase 1 is authorized by the
> approved Phase 1 Implementation Plan; remaining OPEN decisions affecting
> Phase 1 are limited to confirming the Phase 1 working assumptions and links
> recorded in plan Â§7.**

---

## 6. Decision History

| Date | Register version | Change | Reference |
|---|---|---|---|
| 2026-12-29 | 0.1 | Engineering kickoff; six Phase 0 documents approved as the design baseline; D-001â€¦D-013 accepted | Â§1, Â§5 |
| 2026-12-29 | 0.2 | O-19, O-12, O-18, O-01 and O-09 published as **PROPOSED** for product-owner decision review | Â§2 |
| 2026-12-29 | 0.3 | O-19, O-12, O-18, O-01 and O-09 **ACCEPTED** with implementation requirements and recorded as D-014â€¦D-018; Phase 1 implementation plan submitted for approval | Â§1, Â§2, Â§5 |
| 2026-12-29 | 0.4 | Phase 1 Implementation Plan v0.1 **APPROVED** (tasks T0â€“T12, environment prerequisites, Phase 1 working assumptions for O-06/O-07/O-08 and provisional FX rule for O-05); Phase 1 implementation begins. O-10 and O-20 remain OPEN gates as documented in the plan Â§7 | Â§3, Â§5 |
| 2026-12-29 | 0.5 | O-20 stale-value policy **ACCEPTED** (D-019, Â§2.6): include stale values in totals with visible stale warnings, never relabel as live, default 7-day threshold. O-10 backup/restore baseline **ACCEPTED** (D-020, Â§2.7): daily local `pg_dump`, 14-day retention, runbook + verified restore drill | Â§1, Â§2.6, Â§2.7, Â§3, Â§5 |
| 2026-12-30 | 0.6 | D-023 corrected: Twelve Data free Basic plan does **not** provide NSE/BSE quotes (live API test returned HTTP 404; Indian symbols require the paid Grow/Venture plans) â€” free Twelve Data covers US/non-Indian symbols only. Free market-data stack **ACCEPTED** (D-024, Â§8): TejHQ EOD for Indian stocks/ETFs/gold ETFs (raw unadjusted EOD close; personal single-owner use per TejHQ terms; keyed 1,000 calls/day & 300/min; keyless fallback 500/day & 5/10 s with caching; EOD only, never live), AMFI official NAV for Indian MF (keyless; MFapi.in convenience only), Frankfurter/ECB USD/INR (keyless EOD historical), existing Finnhub (US quotes) + Twelve Data (US history/search/fallback); last-available-EOD-on/before fallback with disclosed price date and no fabricated prices; P&L display split (net worth vs investment P&L; `total_return_inr` absolute INR while O-17 open); provisional valuation-date FX rule preserved; live Indian connector (Breeze/Upstox) deferred | Â§5, Â§6, Â§8 |


---

## 7. Product Decisions Approved 2026-12-29 (Net Worth Dashboard)

- **D-021 (supersedes D-004 restriction on market-security manual trades):**
  Authenticated users may manually record buy/sell transactions (`symbol`,
  `quantity`, `unit_price`, `trade_date`, optional `fees`/`taxes`) and dividend
  entries for Indian/US stocks, ETFs and mutual funds. These records are
  clearly labelled as user-entered cost basis and valued against fetched market
  prices. Corrections supersede rather than overwrite and remain audited.
  Manual asset accounts also include `cash_wallet` (wallet / hard cash).
- **D-022 (accepts O-02 â€” Cost-basis method):** Use **FIFO** (First-In,
  First-Out) per `(account_id, instrument_id)` with exact `Decimal` arithmetic
  and `ROUND_HALF_UP` at the display/persistence boundary.
- **D-023 (free official market-data providers for O-14/O-15/O-16):**
  Use keyless official **AMFI daily NAV** (`eod`) and **Frankfurter / ECB**
  USD/INR FX (`eod`), plus optional env-configured free-tier **Finnhub** (US
  stocks/ETFs) and **Twelve Data** (NSE/BSE & US EOD/delayed). Freshness is
  always labelled honestly (`live`, `delayed`, `eod`, `manual`); no scraping
  and no fabricated prices.
  > **Correction (2026-12-30, recorded by D-024 in Â§8):** the Twelve Data
  > free Basic plan does **not** provide NSE/BSE quotes â€” a live API test on
  > 2026-12-29 returned HTTP 404 for Indian symbols, and NSE/BSE coverage
  > requires the paid Grow/Venture plans. Free Twelve Data covers US/non-
  > Indian symbols only. The "Twelve Data (NSE/BSE & US EOD/delayed)" scope
  > above is corrected accordingly: Twelve Data is used for US
  > history/search/fallback only and is never queried for Indian symbols.
  > Indian equities/ETFs use TejHQ EOD data per D-024. D-023 otherwise
  > remains accepted.

---

## 8. Product Decision Approved 2026-12-30 â€” Free Market-Data Stack (D-024)

- **D-024 (free market-data stack for personal single-owner D-worth; corrects
  the D-023 Indian-coverage claim):**

  **Correction to D-023 (Â§7).** The Twelve Data free Basic plan does **not**
  provide NSE/BSE quotes: a live API test on 2026-12-29 returned HTTP 404 for
  Indian symbols, and NSE/BSE coverage requires the paid Grow/Venture plans.
  Free Twelve Data covers US/non-Indian symbols only. D-023's "Twelve Data
  (NSE/BSE & US EOD/delayed)" is corrected: Twelve Data serves US
  history/search/fallback only and is never queried for Indian symbols.

  **Approved stack (personal single-owner D-worth):**

  - **Indian stocks, ETFs and gold ETFs (NSE/BSE):** **TejHQ** end-of-day
    data using the **raw unadjusted EOD close** (the adjusted endpoint is not
    used for valuation). Free API key: **1,000 calls/day, 300 calls/minute**.
    Keyless public fallback (OHLCV/snapshot/status): **500 calls/day,
    5 requests/10 s**, with caching. **EOD only â€” never live.** Per TejHQ
    data terms, use is limited to **personal single-owner use**: the data may
    not be shown to other users or in a public/SaaS product.
  - **Indian mutual funds:** official **AMFI** NAV (latest + historical,
    keyless) is the source of truth. **MFapi.in** is optional convenience
    only and is never a source of truth.
  - **USD/INR FX:** **Frankfurter / ECB** reference rates â€” keyless, EOD,
    historical.
  - **US stocks/ETFs:** existing **Finnhub** (US quotes) plus **Twelve Data**
    (US history/search/fallback); free Twelve Data does not cover Indian
    symbols.
  - **Missing-session fallback:** a purchase date with no session uses the
    last available EOD close/NAV **on or before** that date, with the actual
    price date disclosed. Prices are never fabricated.
  - **P&L display:** Total net worth is shown separately from Investment P&L
    (unrealized FIFO-priced market holdings); realized P&L and dividends are
    separate. `total_return_inr` = unrealized + realized + dividends, as an
    absolute INR amount â€” no total-return percentage is shown while **O-17**
    is open. The existing provisional valuation-date FX rule (O-05, plan Â§7)
    is preserved and includes currency movement; foreign P&L is labelled
    accordingly.
  - **Freshness labels:** Indian stocks/ETFs `eod`; Indian MF `eod` (daily
    NAV); FX `eod`; US `live`/`delayed`/`eod` per provider. Stale data is
    never shown as live.
  - **Deferred:** an optional future live Indian connector (Breeze/Upstox) is
    deferred. No paid services and no scraping.

  **Implementation status (recorded 2026-12-30):** design/config/limits above
  are accepted. Provider adapters for AMFI, Frankfurter/ECB, Finnhub and
  Twelve Data exist in `backend/app/providers/` with parse/gating tests in
  `backend/tests/test_providers_free.py`; the TejHQ adapter is being
  implemented against this decision. Test results and real-data verification
  are recorded separately and are not claimed by this register entry.

---

## 9. Product Decision Approved 2026-12-30 — Cryptocurrency Support (D-025)

- **D-025 (cryptocurrency asset class and CoinGecko Demo market data):**
  - Add **`cryptocurrency`** to the accepted asset classes (`indian_equity`, `indian_mutual_fund`, `us_equity`, `etf`, `gold_etf`, `sgb`, `physical_gold`, `cash`, `fixed_deposit`, `other` -> 11 classes).
  - Market data source: **CoinGecko Demo API** (`https://api.coingecko.com/api/v3`), header `x-cg-demo-api-key` with `DWORTH_COINGECKO_API_KEY` in `backend/.env` (never in frontend, logs or commits).
  - Endpoints used:
    - `GET /simple/price` -- batch current prices for held coins (vs INR/USD); freshness `live`/`delayed` per plan.
    - `GET /coins/markets` -- search/discover by name/symbol, return id, name, symbol, logo, market cap; used for Add Investment wizard.
    - `GET /coins/{id}/history` -- price on a specific date (buy date) for P&L; freshness `eod` (historical snapshot).
    - `GET /coins/{id}/market_chart` -- price history for charts (optional, on-demand).
  - Rate limits: CoinGecko Demo = **10-30 calls/minute** (varies by endpoint). Implementation must cache, batch where possible (`/simple/price` accepts multiple ids), and back off on 429.
  - Freshness labels: crypto prices shown as `live`/`delayed`/`eod` honestly; never relabel delayed as live.
  - P&L: buy-date price from `/coins/{id}/history` (date = purchase date or last available on/before); `unit_price_source = provider_quote` (current) or `provider_eod` (historical); `unit_price_as_of` = price date.
  - FX: crypto quoted in INR via `/simple/price?vs_currencies=inr`; USD/INR FX still from Frankfurter for cross-asset totals.
  - No paid CoinGecko plan, no scraping, no fabricated prices.
  - Private single-owner dashboard only; CoinGecko terms allow personal use.
  - **Deferred:** on-chain balance sync, DeFi positions, NFTs, staking yields -- out of scope for D-025.

  **Implementation status (recorded 2026-12-30):** design accepted. Migration, provider adapter, market routes, and frontend wizard integration to be implemented via standard specialist workflow.
