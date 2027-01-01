# D-worth — Phased Implementation Roadmap (Phase 0 Assessment & Plan)

| | |
|---|---|
| **Status** | **Phases 1–5 implemented** (240/240 backend Pytest passing; Docker build & D-020 `pg_dump` restore drill pending host tools) |
| **Version** | 1.0 |
| **Date** | 2026-12-30 |
| **Related documents** | [PRD](../PRD.md) · [System Architecture](architecture/SYSTEM_ARCHITECTURE.md) · [Database Design](database/DATABASE_DESIGN.md) · [Technical Decisions](decisions/TECHNICAL_DECISIONS.md) · [Security Requirements](security/SECURITY_REQUIREMENTS.md) · [FEATURE_MATRIX](./FEATURE_MATRIX.md) |

---

## 0. Phase 0 Assessment Findings (completed)

### 0.1 Repository state

The codebase implements **Phase 1 Foundation** per the approved Phase 1 Implementation Plan (`docs/architecture/PHASE_1_IMPLEMENTATION_PLAN.md`). All Phase 1 tasks T0–T12 are substantially complete:

| Workstream | Status | Evidence |
|---|---|---|
| Project scaffold | ✅ Complete | FastAPI + Next.js + Tailwind, Docker not yet containerised, `.env.example`, lockfiles |
| Database baseline | ✅ Complete | Alembic migrations 0001–0004, upgrade/downgrade tests pass |
| Auth & ownership | ✅ Complete | Argon2id, opaque sessions, CSRF, throttling, operator CLI |
| Portfolio domain | ✅ Complete | Portfolios, accounts, instruments, provider refs, links |
| Ingestion framework | ✅ Complete | Provider protocols, fixture adapters, sync-run orchestration |
| Ledger & holdings | ✅ Complete | Manual transactions with superseding, snapshot persistence |
| Manual valuations | ✅ Complete | Create/supersede, MANUAL provenance |
| Audit | ✅ Complete | Append-only audit log, DB-enforced privileges/triggers |
| Scheduler | ✅ Complete | APScheduler in FastAPI lifespan, disabled in tests |
| Dashboard | ✅ Complete | Overview, Holdings, Activity, Connections views |
| Quality | ✅ Complete | 150+ backend, 30+ frontend, Playwright E2E |

### 0.2 Security findings from D-025 crypto review (must be resolved before depending on crypto further)

| ID | Severity | Finding | Required action |
|---|---|---|---|
| M1 | Medium | `coin_id` interpolated into URL paths without strict validation (`coingecko.py:184,217`) | Validate against `^[a-z0-9-]+$` before URL interpolation |
| M2 | Medium | No `Retry-After` propagation from 429 responses | Parse and propagate via `AppError.headers` |
| L1 | Low | `search_coins` fetches 200 coins per search regardless of `limit` | Optimise page/per_page usage |
| L2 | Low | `provider_id` accepted from client without server-side verification | Validate against cached `/coins/list` |
| L3 | Low | Unbounded in-memory cache | Add LRU/TTL bound |

### 0.3 Foundation work remaining from Phase 1

| Item | Status | Required action |
|---|---|---|
| Docker Compose | ❌ Not set up | `docker-compose.yml`, Dockerfiles, containerised PostgreSQL |
| Backup/restore drill | ❌ Blocked | `pg_dump.exe`/`pg_restore.exe`/`psql.exe` missing on host; install full PostgreSQL 17 client tools then run restore drill |
| D-020 backup script | ⚠️ Script exists | `infrastructure/backup/Backup-Dworth.ps1` written but untested |

### 0.4 Open decisions (from TECHNICAL_DECISIONS.md §3)

| ID | Decision | Needed before |
|---|---|---|
| O-03 | Corporate-action handling | Phase 3 |
| O-04 | Dividend/income representation | Phase 3 |
| O-05 | FX conversion policy | Phase 2 |
| O-06 | Identifier strategy | Phase 2 |
| O-07 | Snapshot-vs-ledger precedence | Phase 2 |
| O-08 | Valuation snapshot materialisation | Phase 3 |
| O-11 | Row-Level Security | Post-v1 (SaaS) |
| O-13 | Real provider selection | Phase 2 (gated milestone) |
| O-14/O-15/O-16 | Real provider sources | Phase 2 |
| O-17 | Return methodology conventions | Phase 3 |
| O-21 | Provider correction/reconciliation | Phase 2 |
| O-25/O-26 | SaaS / snapshot analytics | Post-v1 |

---

## 1. Implementation Phases

### Phase 1 — Foundation (IN PROGRESS — completing remaining items)

| Item | Description | Owner | Dependencies |
|---|---|---|---|
| T13 | Docker Compose + Dockerfiles | devops-engineer | Docker Desktop, Python, Node.js |
| T14 | Backup/restore drill | devops-engineer | pg_dump/pg_restore/psql installed |
| T15 | Resolve CoinGecko security findings M1/M2/L1-L3 | backend-engineer | `backend/app/providers/coingecko.py`, `base.py` |
| T16 | Regression test sweep after all fixes | qa-engineer | All test suites |

**Phase 1 exit criteria:**
- Docker Compose builds and starts all services
- Restore drill executed into clean database; result documented
- All 3 CoinGecko Medium/Low findings resolved or formally documented
- Full test suite passes (no new failures beyond pre-existing env failures)

---

### Phase 2 — Financial Analytics Engine (current target)

**Goal:** Implement XIRR, TWR, cash-flow analysis, and historical portfolio valuation with independently verified test vectors.

| Feature | Backend | Database | Provider | Frontend | Tests |
|---|---|---|---|---|---|
| **XIRR calculation** | `backend/app/services/analytics/xirr.py` — Newton-Raphson solver, exact Decimal, annualisation | No schema change (on-read derivation) | None | `src/components/analytics/XirrView.tsx` | Unit tests with irregular cash flows, partial withdrawals, dividends, missing valuations |
| **TWR calculation** | `backend/app/services/analytics/twr.py` — sub-period linking, external cash flow separation | No schema change | None | `src/components/analytics/TwrView.tsx` | Unit tests with known hand-computed values |
| **Historical valuation snapshots** | `backend/app/services/valuation.py` extended — `compute_valuation_history` already exists; add snapshot materialisation table | Migration: `portfolio_valuation_snapshots` table | None | `src/components/analytics/HistoryChart.tsx` | Unit tests for point-in-time reconstruction |
| **Cash-flow statement** | `backend/app/services/analytics/cashflow.py` — dated cash flow series from transactions | No schema change | None | `src/components/analytics/CashFlowView.tsx` | Unit tests for buy/sell/dividend/transfer series |
| **Realised vs unrealised P&L attribution** | Extend `compute_valuation` — per-asset attribution already partially present | No schema change | None | `src/components/analytics/PnLAttribution.tsx` | Unit tests for FIFO lot attribution |

**Phase 2 exit criteria:**
- XIRR matches independently verified hand-computed examples (irregular intervals, partial sales, dividend reinvestment)
- TWR matches independently verified examples
- Historical valuation reproduces point-in-time values from immutable inputs
- All new tests pass; no regressions in existing 150+ backend tests

---

### Phase 3 — Benchmarks & Risk Analytics

**Goal:** Compare portfolio against benchmarks; compute risk metrics only when sufficient valid historical data exists.

| Feature | Backend | Database | Provider | Frontend | Tests |
|---|---|---|---|---|---|
| **Benchmark data providers** | `backend/app/providers/benchmark.py` — free sources research required | Migration: `benchmark_series` table | Research free sources (NIFTY 50, S&P 500, Gold) | None | Contract tests with mocked payloads |
| **Benchmark comparison** | `backend/app/services/analytics/benchmark.py` — growth of ₹10,000, relative out/under-performance | No schema change | Benchmark price history | `src/components/analytics/BenchmarkComparison.tsx` | Unit tests with known index data |
| **Portfolio volatility** | `backend/app/services/analytics/risk.py` — std dev of returns | No schema change | Historical price series | `src/components/analytics/RiskView.tsx` | Unit tests with known return series |
| **Maximum drawdown** | `backend/app/services/analytics/risk.py` — peak-to-trough | No schema change | Historical valuation series | `src/components/analytics/RiskView.tsx` | Unit tests |
| **Sharpe ratio** | `backend/app/services/analytics/risk.py` — requires risk-free rate assumption | No schema change | None | `src/components/analytics/RiskView.tsx` | Unit tests with documented assumption |
| **Concentration risk** | Extend valuation — top-5/top-10 exposure, Herfindahl index | No schema change | None | `src/components/analytics/ConcentrationView.tsx` | Unit tests |

**Phase 3 exit criteria:**
- Risk metrics only displayed when sufficient valid historical data exists (else explicit insufficiency warning)
- Benchmark comparisons account for FX and data availability
- All tests pass with independently verified vectors

---

### Phase 4 — Mutual Fund SIP Analytics & Stock Analytics

**Goal:** MF SIP tracking, stock-level P&L, dividends, corporate actions.

| Feature | Backend | Database | Provider | Frontend | Tests |
|---|---|---|---|---|---|
| **MF SIP tracking** | `backend/app/services/analytics/sip.py` — SIP XIRR from dated investments | No schema change | AMFI NAV history | `src/components/analytics/SipView.tsx` | Unit tests for SIP vs lump-sum |
| **MF fund-level allocation** | `backend/app/services/analytics/mf.py` — category-wise allocation | No schema change | AMFI scheme mapping | `src/components/analytics/MfAllocation.tsx` | Unit tests |
| **Stock-level P&L** | Already present in valuation; extend per-instrument views | No schema change | TejHQ/Twelve Data | `src/components/analytics/StockDetail.tsx` | Regression tests |
| **Dividend/income tracking** | `backend/app/services/analytics/income.py` — income by month/year/asset | No schema change | None | `src/components/analytics/IncomeView.tsx` | Unit tests |
| **Corporate actions** | `backend/app/services/corporate_actions.py` — splits, bonuses, mergers | Migration: apply corporate actions to lots | O-03 decision required | `src/components/analytics/CorporateActions.tsx` | Unit tests with adjustment factors |
| **Watchlists & price alerts** | `backend/app/services/alerts.py` — threshold, percentage, drawdown alerts | Migration: `alerts`, `alert_notifications` tables | None | `src/components/dashboard/WatchlistView.tsx` | Unit tests |

**Phase 4 exit criteria:**
- MF SIP XIRR matches verified examples
- Stock P&L attribution correct across splits/bonuses
- Alerts fire correctly (in-app only; email/Telegram/WhatsApp deferred)

---

### Phase 5 — Tax Reporting, Goals & Advanced Reporting

**Goal:** India-focused tax reporting, financial goals, professional exports.

| Feature | Backend | Database | Provider | Frontend | Tests |
|---|---|---|---|---|---|
| **Tax rules engine** | `backend/app/services/tax.py` — versioned FY rules, STCG/LTCG, holding periods | Migration: `tax_rule_versions` table | None | `src/components/reports/TaxReport.tsx` | Independently verified test cases per FY |
| **Capital gains report** | `backend/app/services/reports.py` — realised gains by FY | No schema change | None | `src/components/reports/CapitalGains.tsx` | Regression tests |
| **Financial goals** | `backend/app/services/goals.py` — target amount/date, progress, required contribution | Migration: `goals`, `goal_contributions` tables | None | `src/components/goals/GoalsView.tsx` | Unit tests |
| **CSV export** | `backend/app/services/reports.py` — all valuation/transaction exports | No schema change | None | `src/components/reports/ExportView.tsx` | Round-trip tests |
| **Excel export** | `openpyxl`-based export | No schema change | None | `src/components/reports/ExportView.tsx` | Round-trip tests |
| **PDF export** | `weasyprint`/`reportlab`-based export | No schema change | None | `src/components/reports/ExportView.tsx` | Rendering tests |

**Phase 5 exit criteria:**
- Tax calculations match independently verified FY examples (clearly labelled as estimates)
- All exports use same backend calculation services as dashboard
- No hardcoded tax rates without versioned config

---

## 2. Feature Dependency Graph

```
Phase 1 Foundation (complete, finishing T13-T16)
        |
Phase 2 Analytics Engine (XIRR, TWR, cash-flow, historical snapshots)
        |
Phase 3 Benchmarks & Risk (benchmark providers, comparison, volatility, drawdown, Sharpe, concentration)
        |
Phase 4 MF SIP & Stock Analytics (SIP XIRR, MF allocation, stock P&L, dividends, corporate actions, watchlists/alerts)
        |
Phase 5 Tax, Goals & Reporting (versioned tax rules, capital gains, goals, CSV/Excel/PDF exports)
```

**Cross-cutting (every phase):**
- Security review per feature
- Regression test sweep
- Documentation updates
- Dependency governance (no paid services without approval)

---

## 3. Acceptance Criteria Definition of Done

For every feature in every phase:

1. **Requirements satisfied** — feature matches the approved specification
2. **Architecture followed** — service-layer business logic, thin route handlers, Pydantic schemas, typed frontend client
3. **Input validation and error handling** — Pydantic validation, sanitized error envelopes, no internal leakage
4. **Tests written and executed** — Pytest backend, Vitest frontend, Playwright E2E for critical journeys; results reported honestly
5. **Security implications reviewed** — read-only security review for security-sensitive changes
6. **Documentation updated** — `docs/` updated when architecture or behavior changes
7. **No regressions** — full existing test suite passes after every phase

---

## 4. Risk Register

| Risk | Impact | Mitigation |
|---|---|---|
| Real provider APIs unavailable or paid | Phase 2 blocked | Provider gate checklist; no paid services without explicit approval |
| XIRR/TWR methodology ambiguity | Phase 2 quality | O-17 decision required before implementation; independently verified test vectors |
| Corporate action data incomplete | Phase 4 quality | Explicitly model limitations; never synthesize cash flows |
| Benchmark data source unsuitable | Phase 3 blocked | Research free sources first; design provider interface; mark unsupported if no source |
| Tax rule jurisdiction ambiguity | Phase 5 quality | Versioned FY config; clearly labelled estimates; no professional tax advice |
| Scope drift toward trading | Product violation | No order interfaces at any phase; read-only provider interfaces |

---

## 5. Next Immediate Actions

1. **Complete Phase 1 remaining items** (Docker Compose, backup drill, CoinGecko security findings)
2. **Begin Phase 2** — create `backend/app/services/analytics/xirr.py` with Newton-Raphson solver and test vectors
3. **Create `docs/FEATURE_MATRIX.md`** mapping every feature to frontend/backend/database/provider/testing requirements
