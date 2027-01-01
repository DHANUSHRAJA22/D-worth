# D-worth — Phased Implementation Roadmap

| | |
|---|---|
| **Status** | Draft for review — implementation starts only after approval |
| **Version** | 0.1 |
| **Date** | 2026-12-29 |
| **Related documents** | [PRD](../PRD.md) · [System Architecture](SYSTEM_ARCHITECTURE.md) · [Database Design](../database/DATABASE_DESIGN.md) · [Technical Decisions](../decisions/TECHNICAL_DECISIONS.md) · [Security Requirements](../security/SECURITY_REQUIREMENTS.md) |

---

## 1. Roadmap Principles

- **Documentation before code.** Phase 0 deliverables must be approved before
  any application code is written.
- **Incremental and shippable.** Each phase produces a working, tested local
  application; no phase is a rewrite of the previous one.
- **No speculation.** Real provider integrations are a separate, gated
  milestone; Phase 1 uses fixture adapters only.
- **Definition of Done applies to every increment** (requirements,
  validation/error handling, executed tests, security review, docs, no
  regressions).
- **Financial methodology is decided before it is coded.** Open items in
  [TECHNICAL_DECISIONS.md](../decisions/TECHNICAL_DECISIONS.md) must be
  resolved (or explicitly deferred out of a phase) before the affected feature
  is implemented.
- **No trading capability at any phase.**

```mermaid
flowchart LR
    P0[Phase 0<br/>Docs & decisions<br/>CURRENT] --> P1[Phase 1<br/>Foundation]
    P1 --> P2[Phase 2<br/>Portfolio tracking]
    P2 --> P3[Phase 3<br/>Intelligence]
    P3 --> P4[Phase 4<br/>Advanced features]
    P1 -. gate .-> M1[Real provider<br/>integrations milestone]
    P2 -. depends on .-> M1
```

---

## 2. Phase 0 — Documentation and Decisions (current)

**Goal:** agree on what D-worth is and how it is built before writing code.

**Scope**

- PRD, system architecture, database design, this roadmap, decision
  register, security requirements (these documents).
- Review with the architect, financial-domain-expert and security-reviewer
  perspectives.
- Resolve or explicitly defer the OPEN decisions required for Phase 1 (see
  Section 8).

**Explicitly not in scope:** application code, dependencies, API keys,
provider contracts, Docker images, database creation.

**Exit criteria**

- [ ] All six documents reviewed and approved by the product owner.
- [ ] Phase 1 decisions resolved: auth mechanism/signup flow (O-19, O-12),
      scheduler mechanism (O-18), numeric precision/rounding baseline for
      storage (O-01), manual-valuation rules confirmed (D-004), provider
      interface contracts reviewed.
- [ ] Development environment prerequisites planned (Node.js, Python,
      Docker Desktop) — installation only after approval.

---

## 3. Phase 1 — Foundation

**Goal:** a working local application skeleton where a signed-in user owns
data, can record manual valuations, and can see a provenance-tagged dashboard
populated through the ingestion framework using **fixture adapters only**.

| Workstream | Deliverables |
|---|---|
| Project scaffold | `backend/` (FastAPI app layout per architecture), `frontend/` (Next.js + TypeScript strict + Tailwind), Docker Compose for frontend, backend, PostgreSQL; `.env.example`; lint/format configuration |
| Database | SQLAlchemy models for Phase 1 tables, Alembic baseline migration, upgrade/downgrade tests |
| Auth & ownership | Single local user provisioning (O-12), sign-in/out, session management (O-19), current-user dependency, user-scoped repositories, IDOR/cross-user tests |
| Portfolio domain | Portfolios, accounts (with `entry_mode` invariant), instrument master, provider reference table |
| Ingestion framework | Provider interfaces + capability descriptors + normalized DTOs; fixture adapters for portfolio ledger, position snapshots, EOD prices, NAV and FX; sync-run orchestration with idempotency, partial-success handling, audit records; manual "sync now" trigger |
| Ledger & holdings | Transaction persistence with superseding, snapshot persistence, holdings derivation from ledger or latest snapshot; basic valuation service in native currency and INR with provenance breakdown |
| Manual valuations | Create/supersede/list manual entries for physical gold, cash, FD accounts; `MANUAL` provenance enforced in DB and API; audit log entries |
| Audit | Append-only audit log for manual entries, sync applications, and superseding actions |
| Dashboard | Sign-in page, dashboard shell with total value in INR and per-position list, provenance badges (`source`, `as_of`, freshness, `MANUAL`), unpriced/unconvertible warnings, loading/empty/error/success states |
| Quality | Pytest unit + API + DB integration tests, Vitest component tests, Playwright smoke journey (sign in → view dashboard → add manual valuation → run fixture sync), fixture data clearly non-real |

**Not in scope for Phase 1:** real provider integrations, AMFI files, real
US/Indian market data, analytics (XIRR/CAGR/P&L/allocation), alerts,
benchmarking, watchlists, tax reporting, AI features, cloud deployment.

**Exit criteria**

- [ ] A local user can sign in, view an empty dashboard, and sees proper
      empty states.
- [ ] Running a fixture sync populates accounts/transactions or snapshots and
      produces holdings with visible provenance; re-running creates no
      duplicates.
- [ ] Manual valuations can be created and superseded; history and audit log
      are complete; `MANUAL` label is visible in API and UI.
- [ ] No price or total is ever computed with floats or fabricated when
      missing; unpriced positions are visibly flagged.
- [ ] Cross-user access tests pass; no secrets in code or logs.
- [ ] All tests executed and reported; docs updated; security checklist
      completed.

---

## 4. Phase 2 — Portfolio Tracking

**Goal:** track real portfolios across all v1 asset classes using official
data sources, with full provenance and historical reconstruction.

| Workstream | Deliverables |
|---|---|
| Indian securities | First official Indian provider integration (separate gated milestone below) for holdings/transactions/corporate actions as supported; NSE/BSE instrument mapping |
| Mutual funds | AMFI NAV integration (file ingestion, AMFI scheme code mapping, daily NAV records); scheme mapping rules (O-14) |
| US securities | First official US broker integration where available; US EOD price provider (O-15); ticker/exchange identifier mapping |
| Gold & fixed income | Gold ETFs and SGBs via broker feeds/automatic data; physical gold, cash and FDs remain manual valuations with portfolio-level views |
| FX | USD/INR daily dataset from a separately sourced provider (O-16); explicit FX conversion policy implemented (O-05) |
| Corporate actions | Ingestion/derivation, application to holdings, audit trail, as-of reconstruction rules (O-03, O-04) |
| Views | Per-asset-class, per-account and per-instrument views with native and INR values, source/freshness labels, stale/unpriced warnings |
| Historical reconstruction | As-of holdings, values and INR totals from point-in-time prices and FX; never retroactively overwritten |
| Reconciliation | Snapshot-vs-ledger discrepancy reporting; explicit precedence rules (O-07) |
| Quality | Provider contract tests; independent calculation tests for holdings/corporate actions/FX conversion; E2E journeys for each asset class using fixtures plus opt-in live-sandbox tests where providers allow |

**Exit criteria**

- [ ] All v1 asset classes are viewable with correct provenance labels.
- [ ] AMFI NAV and a US EOD source are ingested daily with idempotent re-runs.
- [ ] USD/INR rates are stored separately with source and rate date; INR
      valuation shows the rate and date used.
- [ ] Historical valuation as of a past date reproduces the value from
      point-in-time inputs; corrections are auditable.
- [ ] Provider outages surface as failed/partial sync runs without corrupting
      stored data.
- [ ] No manual entry path exists for market securities.

---

## 5. Phase 3 — Intelligence

**Goal:** answer "how is my portfolio doing?" with documented, independently
verified calculations.

| Workstream | Deliverables |
|---|---|
| Methodology | Written methodology notes (formula, inputs, assumptions, examples, edge cases) for every calculation; decisions resolved for O-02, O-17, O-04, O-05 |
| Returns | XIRR from dated cash flows (irregular intervals tested); CAGR for point-to-point periods only |
| P&L | Realized and unrealized P&L using the approved cost-basis method; fees/taxes included per documented rules; FX effects treated explicitly |
| Income | Dividend and income tracking separated from capital gains |
| Allocation | Asset allocation by asset class, account, currency and instrument |
| History | Portfolio value and return history over selectable periods, with provenance and missing-data warnings |
| Verification | Independent golden examples per formula (hand/spreadsheet-derived, documented); property/edge-case tests for zero quantities, partial sales, splits/bonuses, missing prices, rounding boundaries, multi-currency |
| UI | Analytics views with period selectors, methodology disclosures and label of data limitations |

**Exit criteria**

- [ ] Every Phase 3 metric matches independently calculated examples in the
      test suite.
- [ ] Methodology notes are in `docs/` and linked from the UI where relevant.
- [ ] Snapshot-only accounts show explicit limits (no invented XIRR/history).
- [ ] Mixed-provenance and stale inputs are clearly flagged in analytics.

---

## 6. Phase 4 — Advanced Features

**Goal:** layer explainability and monitoring on top of trusted data —
without turning D-worth into an advice or trading product.

| Feature | Scope notes | Decision status |
|---|---|---|
| Insights & alerts | Stale/missing prices, sync failures, allocation drift, large moves; explainable rules, in-app only | Proposed |
| Benchmarking | Compare portfolio returns against a user-selected index using documented methodology and a licensed/provenanced data source | **OPEN** |
| Tax reporting | Only after a dedicated jurisdiction-specific requirements review; no tax rules assumed | **OPEN** (O-22) |
| Watchlists & monitoring | Track instruments using the same provenance and freshness rules as holdings | **OPEN** (O-24) |
| AI-assisted explanations | Grounded strictly in backend-computed, provenance-tagged data; non-authoritative; labelled; no advice; no order capability | **OPEN** (O-23) |

Each Phase 4 feature requires its own short plan, security review and
decision entries before implementation.

---

## 7. Gated Milestone — Real Provider Integrations

Real providers are delivered one at a time, outside the fixed phase sequence,
when the owner approves a specific provider.

**Per-provider gate checklist**

1. **Official availability verified** — documented public API and terms;
   no scraping, unofficial endpoints or reverse-engineered APIs.
2. **Terms and cost reviewed** — read-only data use, rate limits, licensing,
   subscription cost (requires explicit approval for any paid plan).
3. **Credential model agreed** — env-only storage, least-privilege/read-only
   scopes, rotation/revocation, never stored in DB.
4. **Capability descriptor written** — markets, asset classes, data kinds,
   ledger vs snapshot granularity, history window.
5. **Adapter implemented behind the existing interface** — no domain logic
   changes; provider-specific code isolated.
6. **Contract + fixture tests** — recorded/synthetic payload fixtures cover
   success, empty, partial, malformed, rate-limited and error responses;
   opt-in sandbox tests only where available.
7. **Security review completed** — credential handling, payload validation,
   logging hygiene, read-only enforcement (no order endpoints called).
8. **Operational behaviour documented** — schedule, backoff, reconciliation,
   known data limitations.

**Initial candidate notes (not commitments):**

- **Groww** — an official Groww API exists (portfolio, data, historical
  endpoints; paid subscription). Candidate for read-only holdings/data use;
  requires approval of subscription cost and terms before any integration.
- **INDmoney** — no public official developer API found during initial
  review. **OPEN** until confirmed directly with INDmoney.
- **Upstox, Dhan, Zerodha Kite Connect, Angel One** — not yet evaluated;
  each subject to the same gate.
- **AMFI NAV** — official daily NAV data; targeted for Phase 2 NAV ingestion;
  parsing/mapping works with fixtures before the real file is enabled.
- **US EOD provider and USD/INR source** — **OPEN**, evaluated under the same
  gate.

---

## 8. Decisions Required Before Each Phase

| Before | Must be decided |
|---|---|
| Phase 1 | Auth mechanism and signup/provisioning (O-19, O-12); session vs token; scheduler mechanism (O-18); storage precision baseline (O-01); audit-log protection approach (O-09); fixture data set and test strategy |
| Phase 2 | US EOD provider (O-15); USD/INR source (O-16); first Indian provider and terms (O-13); AMFI scheme mapping rules (O-14); identifier policy (O-06); snapshot precedence/reconciliation (O-07); FX date policy (O-05); corporate-action handling (O-03, O-04) |
| Phase 3 | Cost-basis method (O-02); rounding policy (O-01); XIRR/CAGR/return conventions (O-17); FX gain treatment (O-05); analytics for snapshot-only accounts (O-26); stale-value inclusion in totals (O-20) |
| Phase 4 | Benchmark data source and methodology; tax jurisdiction (O-22); watchlist scope (O-24); AI guardrails (O-23); alert delivery channel |

---

## 9. Cross-Cutting Tracks (Every Phase)

- **Security:** review per feature; security checklist part of Definition of
  Done; provider scopes read-only; no secrets in repo/logs.
- **Testing:** independent financial calculation tests; provider contract
  tests; cross-user isolation tests; E2E critical journeys; never report
  unexecuted tests as passed.
- **Documentation:** update PRD/architecture/database/decisions when behavior
  or design changes; methodology notes for every formula.
- **Dependency governance:** every dependency justified and locked; no paid
  subscriptions or cloud services without approval.
- **Data quality:** sync health visible; provenance mandatory; stale/unpriced
  states tested end to end.

---

## 10. Risks and Sequencing Notes

- **Provider availability is the largest schedule risk.** Phase 2's real
  broker ingestion depends on external API policy (Groww paid, INDmoney no
  public API found). Phase 1 deliberately removes that dependency so the
  domain, ledger, provenance and UI can be built and thoroughly tested with
  fixtures first.
- **Analytics need ledger-quality data.** Snapshot-only providers limit XIRR,
  realized P&L and historical returns; this limitation must be visible rather
  than hidden in calculations.
- **Methodology decisions gate Phase 3.** Cost basis, rounding and FX policy
  are decided before analytics code, not discovered during it.
- **Scope creep toward trading or advice must be actively rejected.** No
  order interfaces, no recommendations; AI features are explanatory only.
- **Local-first shortcuts must not leak into domain logic** so the eventual
  SaaS path remains open (ownership, auth, stateless API).
