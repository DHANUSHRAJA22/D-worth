# D-worth — System Architecture

| | |
|---|---|
| **Status** | Draft for review |
| **Version** | 0.1 |
| **Date** | 2026-12-29 |
| **Related documents** | [PRD](../PRD.md) · [Database Design](../database/DATABASE_DESIGN.md) · [Implementation Roadmap](IMPLEMENTATION_ROADMAP.md) · [Technical Decisions](../decisions/TECHNICAL_DECISIONS.md) · [Security Requirements](../security/SECURITY_REQUIREMENTS.md) |

---

## 1. Architectural Goals

1. **Financial data integrity first** — immutable ledger, provenance on every
   value, Decimal arithmetic, authoritative backend calculations.
2. **Provider independence** — no broker or vendor is hard-coded; providers are
   adapters behind explicit interfaces and can be added without touching
   domain logic.
3. **Personal-first, SaaS-ready** — one user today, but every user-facing row
   is owned by a `user_id` and every request is authenticated and authorized.
4. **Local-only, simple deployment** — the whole stack runs with Docker
   Compose on a developer machine; no cloud services, queues or paid
   components.
5. **Boring, modular monolith** — clear module boundaries, no premature
   microservices, no speculative abstractions.

---

## 2. System Context

D-worth is a locally hosted, browser-based application. It has no inbound
integration from third parties and calls external providers only outbound,
read-only, on a schedule or on user request.

```mermaid
flowchart LR
    U[Investor<br/>web browser] -->|HTTPS / localhost| FE[Frontend<br/>Next.js · TypeScript · Tailwind]
    FE -->|REST · JSON · /api/v1| BE[Backend<br/>FastAPI · Python]
    BE --> DB[(PostgreSQL)]
    BE --> JOBS[Background jobs<br/>sync + valuation triggers]
    JOBS --> ING[Ingestion module]
    ING --> ADP[Provider adapters<br/>interfaces + registry]
    ADP -. dev/test only .-> FIX[Fixture adapters<br/>non-real data]
    ADP -. future · official APIs · read-only .-> EXT[External providers<br/>brokers · AMFI · EOD · FX]
```

**Hard boundary:** there is no order-placement, execution or trading module
anywhere. Provider interfaces do not expose order methods; even for providers
whose APIs include trading endpoints (e.g. Groww), D-worth will use portfolio
and market-data endpoints only, with read-only scopes where available.

---

## 3. Deployment Topology (Local Development & Local Release)

```mermaid
flowchart TB
    subgraph Docker Compose host
        FE[frontend container<br/>Next.js · port exposed locally]
        BE[backend container<br/>FastAPI · port exposed locally]
        PG[(postgres container<br/>persistent volume)]
        FE --> BE
        BE --> PG
    end
    BE -. outbound HTTPS · optional · disabled by default .-> EXT[Official external APIs]
```

- **Frontend:** Next.js + TypeScript (strict) + Tailwind CSS. Server
  components render data fetched through a typed API client; no financial
  logic is computed in the browser.
- **Backend:** Python + FastAPI. The only process that reads/writes the
  database, runs scheduled ingestion, and computes valuations and analytics.
- **Database:** PostgreSQL, schema managed exclusively by SQLAlchemy models
  and Alembic migrations.
- **Background jobs:** a scheduler running inside the backend process for
  local deployment (triggered on schedule and via an authenticated manual
  "sync now" action). The job runner library/mechanism is **OPEN**; the
  interface is independent of the implementation so it can move to a separate
  worker when hosted.
- **Configuration:** environment variables (`.env` locally, never committed).
  Provider adapters are disabled unless explicitly enabled and configured.
- **No reverse proxy, no cache, no message broker, no cloud services** in
  the initial release.

Production/SaaS hosting topology is explicitly deferred; the ownership and
stateless-API boundaries below keep that path open.

---

## 4. Backend Module Boundaries

The backend is a modular monolith with one-directional dependencies:
`api → services → repositories → models`, with `providers` used only by
ingestion/valuation services.

```text
backend/app/
  api/            HTTP routers, request/response schemas binding, auth deps
  services/       business logic (auth, portfolio, ledger, valuation,
                  ingestion, manual valuations, fx, audit)
  providers/      provider interfaces (Protocols), DTOs, registry,
                  fixture adapters, future official adapters
  repositories/   persistence queries scoped by user_id
  models/         SQLAlchemy ORM models
  schemas/        Pydantic request/response/DTO models
  jobs/           scheduled/manual job entry points (sync, freshness checks)
  core/           settings, DB session, security, logging, errors
```

| Module | Responsibility | Must not |
|---|---|---|
| **Auth** | Account lookup, password verification, session issuance/revocation, current-user dependency | Contain portfolio logic |
| **Portfolio** | Portfolios, accounts, instrument registration | Compute valuations |
| **Ledger** | Transactions, corrections/superseding, holdings derivation, corporate action application | Fetch external data |
| **Ingestion** | Sync orchestration, idempotency, normalization, provenance, sync-run audit | Contain instrument-specific business logic |
| **Valuation** | As-of holdings → prices/NAV → FX → INR value with provenance breakdown | Mutate ledger or price records |
| **Manual valuations** | Create/supersede manual entries for physical gold, cash, fixed income | Be used for market securities |
| **Analytics** (Phase 3) | XIRR, CAGR, realized/unrealized P&L, allocation, history | Use non-documented formulas or floats |
| **Audit** | Append-only audit records for sensitive actions | Allow edits or deletes |

Cross-cutting rules: route handlers stay thin (validate → call service → map
response); services own transactions; repositories always filter by
`user_id`; domain services never depend on FastAPI request objects.

---

## 5. Ingestion Subsystem

### 5.1 Provider interfaces

All providers implement one or more narrow Protocols and return normalized
DTOs; raw provider payloads stay inside the adapter.

| Interface | Purpose | Required capabilities |
|---|---|---|
| `PortfolioSourceProvider` | Fetch accounts, transactions and/or holdings snapshots, and corporate actions where available | `capabilities()`, `fetch_accounts()`, `fetch_transactions(cursor)`, `fetch_holdings_snapshot()`, optional `fetch_corporate_actions()` |
| `MarketDataProvider` | EOD prices for listed securities (Indian and US) | `fetch_eod_prices(instrument_refs, date_range)` |
| `NavProvider` | Daily mutual fund NAVs (AMFI in Phase 2) | `fetch_navs(scheme_refs, date_range)` |
| `FxRateProvider` | Daily FX rates, e.g. USD/INR (source **OPEN**) | `fetch_rates(base, quote, date_range)` |

Every adapter declares a **capability descriptor**: which markets, asset
classes, data kinds and history windows it supports, and whether the source is
transaction-level or snapshot-only. Services check capabilities and skip
unsupported work explicitly rather than assuming uniform provider coverage.

Normalized DTOs always include: provider code, external identifiers, currency,
`as_of` (when the fact was true), and `fetched_at` (when we retrieved it).
Provider errors are mapped to a small typed error set (auth/credentials,
rate limit, unavailable, invalid payload, unsupported) and surfaced in the
sync run.

### 5.2 Two ingestion granularities

Providers differ in what they expose; the architecture supports both without
pretending they are equivalent:

1. **Ledger feeds** — transactions/trades, cash movements, corporate actions.
   Derive holdings from the ledger; enables full history and Phase 3
   analytics.
2. **Snapshot feeds** — current holdings/positions with quantity, reported
   cost basis and perhaps market value (many broker "holdings" endpoints are
   snapshot-only). Stored as timestamped `position_snapshots` attributed to
   the provider.

Snapshot-only accounts are explicitly flagged as **limited history**: D-worth
will not invent past cash flows, cost basis or XIRR inputs for them.
Methodology for analytics on snapshot-only sources is **OPEN**.

### 5.3 Sync flow

```mermaid
sequenceDiagram
    participant T as Trigger (scheduler / user)
    participant S as IngestionService
    participant R as SyncRunRepository
    participant P as Provider adapter
    participant D as PostgreSQL
    participant A as Audit

    T->>S: run(provider, account, scope)
    S->>R: create SyncRun(status=running)
    S->>P: fetch batch (respecting rate limits)
    P-->>S: normalized DTOs + raw reference
    S->>S: validate (Pydantic DTO validation)
    S->>D: idempotent upsert inside DB transaction
    S->>A: record applied changes
    S->>R: finish (succeeded / partial / failed, counts, errors)
    S-->>T: SyncResult
```

Rules:

- **Idempotency** — natural keys prevent duplicates: provider + account +
  `external_id` for imported transactions/snapshots; instrument + kind +
  source + `as_of` for prices and NAVs; currency pair + source + date for FX.
- **Partial success** — each batch commits independently; a later batch failing
  marks the run `partial` and never rolls back earlier valid data.
- **No silent deletion** — missing records in a later sync do not delete
  stored history; reconciliation and corrections are explicit, audited
  operations. Reconciliation policy is **OPEN**.
- **No silent overwrite** — corrections to a transaction create a superseding
  record; previous versions remain retrievable.
- **Snapshots are facts** — each snapshot keeps its `as_of`; the latest
  snapshot per account/instrument is used for current holdings unless a ledger
  feed is the authoritative source for that account (source precedence is
  explicit per account and **OPEN** for accounts with both feed types).
- **Scheduling** — provider polling frequency respects provider rate limits
  and terms; daily EOD/NAV sync runs after market/NAV publication times.
- **Compliance** — only official APIs, with documented terms; no scraping, no
  unofficial endpoints.

### 5.4 Provider candidates (not committed)

| Candidate | Initial finding | Decision status |
|---|---|---|
| Groww | Official Groww API exists (portfolio, data, historical endpoints; paid subscription) | **OPEN** — read-only holdings/data use only if adopted |
| INDmoney | No public official developer API found in initial review | **OPEN** — requires direct confirmation from INDmoney |
| Upstox, Dhan, Zerodha Kite Connect, Angel One | Not yet evaluated | **OPEN** |
| AMFI NAV | Daily mutual fund NAV publication (free, official) | Selected for Phase 2 NAV ingestion; file format/scheme mapping **OPEN** |
| US EOD data vendor | Not yet chosen | **OPEN** |
| USD/INR FX source | Not yet chosen (RBI/FBIL reference rate proposed) | **OPEN** |

Fixture adapters implement the same interfaces with deterministic, clearly
non-real test data and are enabled only in development/test configuration.
No real API keys are required to build or test Phase 1.

> **Clarification (2026-12-30, D-023/D-024):** the candidate table above is
> preserved as the historical record. The accepted free market-data stack
> (see D-024 in the decision register) selects: **TejHQ** EOD for Indian
> stocks/ETFs/gold ETFs (raw unadjusted EOD close; personal single-owner use
> per provider terms; EOD only, never live), **AMFI** NAV for Indian mutual
> funds (MFapi.in convenience only), **Frankfurter/ECB** for USD/INR, and
> **Finnhub + Twelve Data** for US symbols — Twelve Data's free plan does not
> cover NSE/BSE. The `live` freshness class (§6.1) applies to US quotes per
> provider; Indian market data remains `eod`. A live Indian connector
> (Breeze/Upstox) is deferred.

---

## 6. Data Flow and Provenance

### 6.1 Value taxonomy

Every market-derived value carries a freshness class:

| Freshness | Meaning |
|---|---|
| `live` | Streaming or very recent quote (post-v1, provider dependent) |
| `delayed` | Vendor-delayed quote with a known delay |
| `eod` | End-of-day close or daily NAV |
| `manual` | User-entered valuation (`source = MANUAL`) — never merged silently |

Internal price records store: `instrument_id`, `price_kind`
(`eod_close`, `nav`, `last`), `value`, `currency`, `source`, `as_of`
(point in time the price applies to), `fetched_at` (when retrieved),
`freshness`. FX rates store the same provenance fields. Manual valuations are
a distinct entity carrying fixed `MANUAL` provenance, valuation date,
entering user and audit history.

### 6.2 Valuation flow (current and as-of)

```mermaid
flowchart LR
    TX[Ledger transactions<br/>+ corporate actions] --> H[Holdings as of date<br/>or latest snapshot]
    H --> P[Price / NAV as of ≤ date]
    M[Manual valuations<br/>physical gold · cash · FD] --> V
    P --> V[Native-currency value<br/>per position + provenance]
    FX[FX rate as of ≤ date<br/>separate dataset] --> C[Convert to INR]
    V --> C
    C --> T[Portfolio total + source/freshness breakdown]
```

Calculations happen exclusively in the Valuation/Analytics services using
`Decimal`. A valuation result carries, per position: quantity, native
currency value, price/NAV source and `as_of`, freshness, manual flag, FX
source/rate/`as_of`, and INR value. Missing price or FX yields an explicit
**unpriced / unconvertible** state with a warning — never a fabricated value.
Stale inputs keep their real `as_of` and are flagged; they are never relabelled
as live. This is an as-of computation over immutable records; materialized
snapshots are optional (**OPEN**).

### 6.3 Money and currency rules

- Monetary amounts are stored as `NUMERIC` with ISO-4217 currency codes;
  original transaction currencies are always preserved.
- Reporting currency defaults to **INR**; conversion to INR uses an explicit,
  stored FX rate with its own source and date. Rate-selection policy (e.g.
  trade date vs valuation date, weekend/holiday carry) is **OPEN**.
- Python `float` is forbidden for money, quantities, prices and rates; a CI
  lint/test guard should enforce this (Phase 1).
- Rounding scale and mode are applied only at defined boundaries and are
  **OPEN** pending the financial methodology review.

---

## 7. Authentication, Ownership and Tenancy

- Every user-owned table has `user_id`; repositories and services always
  scope queries by the authenticated user. Cross-user access is tested.
- Authentication is required from day one even though v1 serves one local
  user. Exact mechanism is **OPEN** (proposed: password + Argon2id hash,
  server-side session with HttpOnly/SameSite cookie; CSRF protection for
  cookie-based mutations) — see Security Requirements.
- The single local user is provisioned via a CLI seed or initial setup flow;
  open self-registration is disabled by default in v1 (**OPEN**).
- SaaS-readiness means: no global/singleton user state, no assumption that
  the database has exactly one user, ownership enforced in the data access
  layer. Row-Level Security is a possible future defense-in-depth (**OPEN**).

---

## 8. Frontend Architecture

- Next.js + TypeScript (strict) + Tailwind CSS; reusable component library
  with consistent design tokens.
- Typed API client generated from/hand-mirrored against the backend contract;
  all financial values arrive pre-computed from the backend.
- Server components fetch data where appropriate; interactive market-data
  views are client components; loading, empty, error and success states are
  mandatory for every data view.
- Shared UI primitives for **provenance** (`FreshnessBadge`, `SourceLabel`,
  `AsOfTimestamp`, `ManualBadge`, `UnpricedWarning`) so provenance is never
  optional decoration.
- No client-side portfolio calculations beyond presentation formatting
  (number/date formatting, not derived financial values).
- Accessibility: semantic HTML, keyboard navigation, focus states, contrast
  checks, labelled controls.

---

## 9. API Design Conventions

- REST, JSON, versioned base path `/api/v1`.
- Resources: `/auth/*`, `/portfolios`, `/portfolios/{id}/accounts`,
  `/accounts/{id}`, `/instruments`, `/holdings`, `/valuations`,
  `/manual-valuations`, `/sync-runs`, `/providers`, `/audit-log` (names are
  indicative; contract finalized per feature before implementation).
- Pydantic schemas validate every request and response; server-managed fields
  (`user_id`, provenance, timestamps) are never accepted from the client.
- Errors use a consistent envelope (`code`, `message`, optional field details)
  and never leak internal exceptions or other users' existence.
- Monetary values are serialized as decimal strings (with currency), never
  JSON floats.
- There are no endpoints for orders, trades or executions.
- Long-running actions (sync) return a sync-run resource; the UI polls or
  refreshes. Streaming/WebSockets are not used in v1.

---

## 10. Testing Architecture

| Layer | Tooling | Focus |
|---|---|---|
| Domain & calculation units | Pytest | Ledger/holdings derivation, valuation, FX conversion, manual superseding; golden examples verified independently of the implementation |
| Provider contract tests | Pytest | Every adapter (fixture and real) proves it satisfies the shared interface with fixture payloads; real adapters add opt-in integration tests only for providers that offer sandbox/credentials |
| Persistence integration | Pytest + real PostgreSQL in Docker | Constraints, migrations (upgrade/downgrade), repository ownership scoping |
| API tests | Pytest + FastAPI test client | Status codes, validation errors, auth, IDOR (cross-user 404), response schemas |
| Frontend components | Vitest | Component rendering, states, provenance badges, no financial logic in UI |
| End-to-end | Playwright | Critical journeys: sign in, view dashboard, record manual valuation, trigger fixture sync, inspect provenance |
| Security | Review checklist + targeted tests | Auth/session, ownership, XSS/CSRF, secret handling |

Fixture data is deterministic and clearly non-real (e.g. invented instruments
and prices with `source = fixture`); it must never be enabled in a production
configuration. Calculation tests must be independently derived (hand-computed
or spreadsheet-verified examples documented alongside the formula), not
snapshots of the implementation's own output.

---

## 11. Observability and Operations (Local)

- Structured application logs with request IDs; no tokens, passwords, account
  numbers or full provider payloads in logs.
- Sync run history is the operational dashboard for ingestion health.
- Health endpoint for the backend and database connectivity.
- Backups, raw-payload archiving and data retention are **OPEN** for the
  local-release phase (PostgreSQL volume backup is the minimum expectation).

---

## 12. Key Architectural Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Chosen brokers expose no usable official API (e.g. INDmoney) or charge for it (Groww) | Automatic ingestion delayed for some assets | Provider interfaces + fixtures; decision gated on verified availability/terms |
| Snapshot-only provider feeds lack transaction history | XIRR/realized P&L/historical value unavailable for those accounts | Explicitly model snapshot feeds; show limited-history warnings; never synthesize cash flows |
| Corporate action data incomplete | Wrong holdings history | Provenance, audit, independently tested derivations; exposure flagged in UI |
| Mixed provenance misleads users | False confidence in totals | Mandatory provenance fields, badges, freshness rules, stale-value policy tested |
| FX source or rate-date ambiguity | Incorrect INR totals | Separate FX dataset with its own provenance; explicit documented conversion policy |
| Scope drift toward trading | Violates product scope | No order interfaces or endpoints; provider capabilities restricted to read-only data |
| Overengineering early | Slow delivery | Modular monolith, minimal dependencies, phase gates |
| Provider credentials leak | Financial data exposure | Env-only secrets, read-only scopes, no logging, review checklist |
| Local-only assumptions leak into design | Blocks future SaaS | `user_id` ownership and auth from day one; stateless API boundaries |

---

## 13. Open Architecture Decisions

All unresolved items are tracked in
[TECHNICAL_DECISIONS.md](../decisions/TECHNICAL_DECISIONS.md). The most
architecture-relevant are: provider selection and credentials, US EOD provider,
USD/INR source, transaction-vs-snapshot precedence, reconciliation policy,
scheduler mechanism, session/auth mechanism, cost-basis and rounding methods,
corporate action handling, stale-value inclusion in totals, and optional
valuation snapshot materialization.
