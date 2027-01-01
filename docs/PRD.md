# D-worth — Product Requirements Document (PRD)

| | |
|---|---|
| **Status** | Draft for review — no application code until approved |
| **Version** | 0.1 |
| **Date** | 2026-12-29 |
| **Product** | D-worth — Personal Wealth & Portfolio Tracking Platform |
| **Related documents** | [System Architecture](architecture/SYSTEM_ARCHITECTURE.md) · [Database Design](database/DATABASE_DESIGN.md) · [Implementation Roadmap](architecture/IMPLEMENTATION_ROADMAP.md) · [Technical Decisions](decisions/TECHNICAL_DECISIONS.md) · [Security Requirements](security/SECURITY_REQUIREMENTS.md) |

---

## 1. Product Vision

D-worth gives an individual investor one trustworthy, unified view of their
complete financial portfolio: Indian and US securities, mutual funds, ETFs,
gold, cash and fixed income. It monitors, values and analyses the portfolio
and explains where every number came from.

**D-worth is a tracking and analytics platform, not a trading application.**
It never places, modifies or cancels orders and contains no order-execution
capability.

### Product principles

1. **Correctness before features.** Financial numbers are computed on the
   backend with `Decimal` / `NUMERIC` arithmetic and independently tested.
2. **Provenance is mandatory.** Every price, NAV, FX rate and manual value
   carries its source, timestamp and freshness class.
3. **Never fabricate data.** Missing or unreachable data is shown as missing,
   never filled with invented or silently substituted values.
4. **History is immutable.** Transactions and valuations are never silently
   overwritten; corrections are new, audited records.
5. **Official integrations only.** No scraping, unofficial endpoints or
   reverse-engineered APIs.
6. **Personal first, SaaS-ready.** Built for one local user today, with
   user ownership and authentication from day one so it can grow into a
   multi-user product.

---

## 2. Scope

### In scope (v1)

- Local, single-user deployment (Docker Compose) with authentication and
  per-user data ownership.
- Portfolios and accounts across all v1 asset classes (Section 4).
- Automatic ingestion from official provider APIs where available, through
  provider-independent interfaces; fixture adapters for development and tests.
- Daily EOD prices and mutual fund NAVs (AMFI), a separately sourced
  USD/INR FX dataset, and full price provenance.
- Manual valuation entries for assets without automatic data sources.
- Transaction ledger, holdings, valuation in INR (reporting currency) while
  preserving original transaction currencies.
- Corporate actions and as-of historical portfolio reconstruction.
- Basic dashboard in Phase 1; full tracking in Phase 2; analytics in Phase 3;
  advanced features in Phase 4.

### Out of scope (all phases unless re-approved)

- Order placement, modification, cancellation, or any automated trading.
- Brokerage, execution, settlement or demat-account opening flows.
- Cryptocurrency.
- Tax filing, tax advice or jurisdiction-specific tax calculation (Phase 4
  tax reporting is a separate, explicitly scoped feature).
- Social, sharing, or advice features; investment recommendations.
- Real-time streaming quotes (Phase 4 or later, provider dependent).
- Cloud infrastructure, paid subscriptions, billing (deferred).
- Native mobile applications.

---

## 3. Users and Personas

| Persona | Horizon | Needs |
|---|---|---|
| **The owner–investor (primary)** | v1 (local) | One trusted dashboard for all holdings, accurate INR valuation, clear data provenance, automatic ingestion where possible, manual values for physical assets, performance analytics. |
| **Future SaaS user** | Post-v1 | Signs up, resets password, sees only their own data. No shared or team portfolios in the current design. |

**Access model:** a user owns one or more portfolios; every portfolio, account,
transaction, valuation and audit record is scoped to a single `user_id`.
No admin console, no advisor view, no sharing in v1.

---

## 4. Asset Classes and Ingestion Modes

| Asset class | Examples | Ingestion mode | Data source (status) |
|---|---|---|---|
| Indian equities | NSE/BSE listed stocks | **Automatic only** | Official broker/market-data API — provider **OPEN** |
| Indian mutual funds | Direct/regular plans, SIP holdings | **Automatic only** | Broker/MF API + AMFI daily NAV — provider **OPEN** |
| US stocks & ETFs | US-listed equities and ETFs | **Automatic only** | Official broker/data API — provider **OPEN** |
| ETFs, Gold ETFs, SGBs | NSE/BSE listed ETFs, Sovereign Gold Bonds | **Automatic only** where supported | Same as Indian equities — provider **OPEN** |
| Physical gold | Jewellery, coins, bars | **Manual valuation entries** | User-entered, labelled `MANUAL` |
| Cash & fixed income | Bank balances, FDs, RDs and similar | **Manual balance / valuation entries** | User-entered, labelled `MANUAL` |
| Cryptocurrency | — | Out of scope | — |

### Hybrid manual-entry rules

1. Manual entry is permitted **only** for physical gold, cash and fixed-income
   balances/valuations (and any asset class explicitly approved later). Market
   securities are automatic-ingestion only.
2. Every manual value is stored with `source = MANUAL`, a valuation date, an
   entry timestamp, the entering user, and an audit-log record.
3. Manual values are never mixed with automatically verified market prices
   into a single indistinguishable number. Any total or chart that includes
   both must expose the source and freshness breakdown.
4. Manual values are never overwritten. A correction creates a new entry that
   supersedes the previous one; the full history remains queryable.
5. A manual value is never represented as live, delayed or EOD market data.

---

## 5. Market Data Policy

- **Daily EOD and NAV first.** Phase 2 targets end-of-day prices for Indian
  and US securities and daily AMFI NAVs for mutual funds. Intraday "live"
  quotes are not required for v1.
- **FX is a separate dataset.** USD/INR (and any future pair) is sourced
  independently from security prices, stored with its own source, timestamp and
  freshness. Source selection is **OPEN**.
- **Mandatory provenance fields** on every price, NAV and FX record:
  `source`, `as_of`, `fetched_at`, `freshness`.
- **Freshness taxonomy:** `live`, `delayed`, `eod`, `manual`.
- **Never show stale data as live.** The UI shows the freshness class and
  `as_of` timestamp next to every value, and flags stale data.
- **TradingView is not used as a data source.** No scraping, no unofficial
  endpoints.
- **No provider commitment yet.** Providers are reached through modular
  interfaces and are disabled until explicitly configured. Fixture adapters
  exist only for development and automated tests and are clearly marked as
  non-real data; they are never presented in production views as market data.
- If no price exists for an instrument, the position is shown as **unpriced**
  with a visible warning and is not silently assigned a value.

> **Clarification (2026-12-30, D-024):** the approved free stack sources
> Indian stocks/ETFs/gold ETFs from TejHQ EOD data (never live), Indian MF
> NAVs from official AMFI data (MFapi.in convenience only), USD/INR from
> Frankfurter/ECB, and US quotes/history from Finnhub and Twelve Data (free
> Twelve Data does not cover Indian symbols). US quotes may carry `live` or
> `delayed` freshness per the provider; Indian market data is EOD only.
> Real-time streaming and a live Indian connector (Breeze/Upstox) remain
> deferred. See D-023/D-024 in the decision register.

---

## 6. Functional Requirements

Priority key: **M** = required for the phase; **S** = should; **C** = could.

### 6.1 Phase 1 — Foundation

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | A user can sign in and sign out of a local account; sessions are securely managed. A single local user is supported in v1; signup policy is **OPEN** (seeded account proposed). | M |
| FR-02 | Every portfolio, account, transaction, price and valuation record belongs to an authenticated user; no API returns or mutates another user's data. | M |
| FR-03 | A user can create and manage portfolios (default reporting currency INR, configurable default is **OPEN**) and accounts (Indian broker, US broker, MF folio, physical gold, cash, fixed deposit, other), each marked automatic or manual. | M |
| FR-04 | Provider-independent ingestion interfaces exist for portfolio sources (transactions and/or holdings snapshots), market prices, mutual fund NAVs and FX rates, with fixture adapters for development/tests. | M |
| FR-05 | Each ingestion attempt is recorded as a sync run with provider, scope, status, timestamps, item counts and error summary. Re-running is idempotent and never duplicates or silently deletes data. | M |
| FR-06 | The backend derives holdings from ingested transactions (or from the latest holdings snapshot where a provider supplies only snapshots) and records source and as-of date. | M |
| FR-07 | Prices are stored with source, `as_of`, `fetched_at` and freshness; the API and UI expose these fields. Missing data appears as "unpriced"/"no data". | M |
| FR-08 | A user can record, correct (by superseding) and view manual valuations for physical gold, cash and fixed-income accounts; entries are labelled `MANUAL`, timestamped and audited. | M |
| FR-09 | A dashboard shell displays total portfolio value in INR with a source/freshness breakdown, and handles loading, empty, error and success states. No authoritative value is calculated in the browser. | M |
| FR-10 | An append-only audit log records manual entries, corrections, ingestion applications and configuration changes. | M |

### 6.2 Phase 2 — Portfolio tracking

| ID | Requirement | Priority |
|---|---|---|
| FR-11 | Automatic ingestion of Indian equities, mutual funds, US stocks/ETFs, gold ETFs and SGBs from at least one official provider per market, subject to API availability and terms. | M |
| FR-12 | AMFI NAV integration supplies daily mutual fund NAVs with source and NAV date. | M |
| FR-13 | US EOD prices (provider **OPEN**) and USD/INR FX rates (source **OPEN**) are ingested daily as separately sourced datasets. | M |
| FR-14 | Corporate actions (splits, bonuses, dividends and others as available) are ingested or derived with provenance; holdings can be reconstructed as of any historical date using point-in-time prices and FX. | M |
| FR-15 | Per-asset-class and per-account views show quantities, native-currency values, INR values, and the freshness label of each price. | M |
| FR-16 | Real provider integrations are delivered as a separately gated milestone (see Roadmap); fixture adapters and contract tests exist for every provider before it is enabled. | M |

### 6.3 Phase 3 — Intelligence

| ID | Requirement | Priority |
|---|---|---|
| FR-17 | Portfolio and per-instrument **XIRR** computed from dated cash flows, using a documented convention and independent test examples. | M |
| FR-18 | **CAGR** for point-to-point growth over a documented period; not applied to irregular cash-flow series. | M |
| FR-19 | **Unrealized P&L** (market value minus remaining cost basis) and **realized P&L** (sale proceeds minus cost basis of units sold minus applicable costs) using a documented cost-basis method (**OPEN**). | M |
| FR-20 | **Dividend and income tracking** separated from capital gains, with fees/taxes recorded where the provider reports them. | M |
| FR-21 | **Asset allocation** by asset class, account, currency and instrument, with configurable groupings. | M |
| FR-22 | **Historical analytics**: portfolio value and returns over selectable periods, reconstructed from immutable history and provenance-tagged prices/FX. | S |
| FR-23 | Every Phase 3 formula ships with a methodology note (formula, assumptions, example, edge cases) and independent automated tests. | M |

### 6.4 Phase 4 — Advanced features

| ID | Requirement | Priority |
|---|---|---|
| FR-24 | **Alerts/insights**: stale or missing prices, sync failures, allocation drift, large price moves — rule-based and explainable. | S |
| FR-25 | **Benchmarking** against user-selected indices with documented methodology and data source. | S |
| FR-26 | **Tax reporting** for an explicitly chosen jurisdiction, after a dedicated requirements and methodology review; no tax rules are assumed. | C / **OPEN** |
| FR-27 | **Watchlists and market monitoring** with the same provenance rules as holdings. | C |
| FR-28 | **AI-assisted portfolio explanations** grounded strictly in backend-computed, provenance-tagged data, clearly labelled as non-authoritative, with no investment advice and no order capability. | C / **OPEN** |

---

## 7. Data-Quality and UX Requirements

- Every displayed valuation is accompanied by (or expandable to) its
  inputs: price/NAV source and `as_of`, FX source and `as_of`, and
  `MANUAL` badge for user-entered values.
- The dashboard distinguishes: `live`, `delayed`, `eod`, `manual`, `stale`,
  `missing`.
- Sync runs are visible: last successful sync per provider/account, last
  error, items imported.
- Amounts display with currency and
  `INR` totals show the conversion rate and date used.
- Unpriced positions and stale inputs are visibly flagged; whether stale
  values are included in headline totals is an **OPEN** product decision
  (proposed: included only when labelled, with a warning).
- Partial sync failures never roll back previously valid data and are
  reported as partial rather than success.

---

## 8. Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-01 | **Accuracy** — `Decimal`/`NUMERIC` for all money, quantities, prices and FX; no binary floating point in financial calculations; backend is authoritative; rounding policy **OPEN**. |
| NFR-02 | **Provenance** — mandatory source, `as_of`, `fetched_at`, freshness on every market/FX value; `MANUAL` provenance on every manual value. |
| NFR-03 | **Security** — see [SECURITY_REQUIREMENTS.md](security/SECURITY_REQUIREMENTS.md); authentication and per-user authorization on every protected resource. |
| NFR-04 | **Auditability** — transactions, manual entries and syncs are traceable; history is never silently overwritten. |
| NFR-05 | **Maintainability** — modular architecture, explicit layer boundaries, strict typing, small testable functions, documented decisions. |
| NFR-06 | **Portability** — local Docker Compose stack; SaaS-ready ownership model; no local-only shortcuts that block multi-user hosting. |
| NFR-07 | **Performance** — interactive dashboard response for a typical personal portfolio on local hardware; target values to be set with benchmarks in Phase 1. |
| NFR-08 | **Accessibility** — critical journeys meet WCAG 2.1 AA: keyboard navigation, semantic markup, sufficient contrast, labelled controls. |
| NFR-09 | **Testability** — independent tests for financial calculations, provider contract tests for adapters, API and DB integration tests, component and E2E tests for critical journeys. |
| NFR-10 | **Privacy** — no third-party analytics or telemetry by default; no secrets, tokens or account identifiers in logs. |
| NFR-11 | **Dependency discipline** — every new dependency justified; lockfiles committed; no paid subscriptions or cloud services in this phase. |

---

## 9. Release Phases (Summary)

| Phase | Theme | Outcome |
|---|---|---|
| 0 | Documentation & decisions (current) | Approved PRD, architecture, database design, roadmap, decision register, security requirements |
| 1 | Foundation | Auth, ownership, DB baseline, ingestion framework + fixture adapters, manual valuations, audit trail, dashboard shell |
| 2 | Portfolio tracking | Real data sources: Indian/US securities, AMFI NAV, US EOD, USD/INR, corporate actions, historical reconstruction |
| 3 | Intelligence | XIRR, CAGR, realized/unrealized P&L, dividends/income, allocation, historical analytics |
| 4 | Advanced | Insights/alerts, benchmarking, tax reporting, watchlists, AI-assisted explanations |

Details and exit criteria are in [IMPLEMENTATION_ROADMAP.md](architecture/IMPLEMENTATION_ROADMAP.md).

---

## 10. Assumptions and Constraints

- Single developer + AI engineering team; local development on Windows with
  Docker Compose; no cloud deployment in the initial release.
- Provider APIs may be paid, restricted, or unavailable; Groww has an official
  paid API and INDmoney had no public developer API at initial review (see
  decision register). No provider is committed.
- AMFI publishes mutual fund NAVs daily; stock prices are EOD, not real-time.
- Tax treatment, cost-basis method and rounding rules vary by jurisdiction
  and must be explicitly chosen before Phase 3 calculations are implemented.
- Corporate action data quality depends on providers; derived actions must be
  documented and audited.

---

## 11. Open Product Questions

Tracked in [TECHNICAL_DECISIONS.md](decisions/TECHNICAL_DECISIONS.md), notably:
cost-basis method, rounding policy, corporate-action handling, dividend
treatment, XIRR/CAGR conventions, FX conversion date policy, stale-value
inclusion in totals, signup/auth policy, USD/INR source, US price source, and
all real provider selections.

---

## 12. Approval

This document is a **Draft for review**. Application implementation must not
begin until the PRD and companion documents are approved.
