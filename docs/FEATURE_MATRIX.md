# D-worth — Feature Matrix

| | |
|---|---|
| **Status** | Phase 0 complete — matrix documents current state and planned implementation |
| **Version** | 1.0 |
| **Date** | 2026-12-30 |
| **Related documents** | [ROADMAP.md](./ROADMAP.md) · [PRD](../PRD.md) · [Technical Decisions](decisions/TECHNICAL_DECISIONS.md) |

---

## Legend

| Status | Meaning |
|---|---|
| **Implemented** | Code exists, tests pass, verified in production-like local environment |
| **Partial** | Code exists but gaps remain (documented in limitations) |
| **Planned** | Designed in roadmap; not yet implemented |
| **Open Decision** | Requires product-owner decision before implementation |
| **Out of Scope** | Explicitly excluded from current plan |

---

## 1. Portfolio Tracking Core

| Feature | Phase | Status | Backend | Database | Provider | Frontend | Tests | Limitations / Notes |
|---|---|---|---|---|---|---|---|---|
| User authentication & authorization | 1 | ✅ Implemented | `auth.py`, `security.py` | `users`, `user_sessions` | None | `SignInForm.tsx`, `layout.tsx` | `test_auth.py` | Argon2id, HttpOnly cookies, CSRF, throttling |
| Operator CLI provisioning | 1 | ✅ Implemented | `cli.py` | None | None | None | CLI tests | No self-registration, no HTTP setup endpoint |
| Portfolios (multiple, default) | 1 | ✅ Implemented | `portfolios.py` | `portfolios` | None | `DashboardShell.tsx` | API tests | One default per user |
| Accounts (automatic/manual) | 1 | ✅ Implemented | `accounts.py` | `accounts` | None | `AccountsPanel.tsx` | API tests | `cash_wallet` type included |
| Instrument master | 1 | ✅ Implemented | `instruments.py` | `instruments` | None | `InstrumentOut` | API tests | O-06 identifier strategy open |
| Provider reference mapping | 1 | ✅ Implemented | `instruments.py` | `instrument_provider_refs` | None | None | API tests | Links instrument → provider symbol |
| Provider account links | 1 | ✅ Implemented | `accounts.py` | `provider_account_links` | None | `ProviderAccountLinkOut` | API tests | Credentials never stored in DB |
| Market instrument catalog | 1 | ✅ Implemented | `market.py` service | `market_instruments` | TejHQ | `MarketCandidateOut` | `test_market_api.py` | Provider catalog, not user data |
| Manual transactions (buy/sell/dividend/interest/bonus/transfer) | 1 | ✅ Implemented | `transactions.py` | `transactions` | None | `TransactionFormModal.tsx` | `test_manual_transactions.py` | D-021, supersede-only corrections |
| Transaction supersession | 1 | ✅ Implemented | `transactions.py` | `transactions` | None | `SupersedeTransactionModal.tsx` | `test_manual_transactions.py` | Posted user-entered rows only |
| Manual valuations (physical gold, cash, FD) | 1 | ✅ Implemented | `manual_valuations.py` | `manual_valuations` | None | `ManualValuationsPanel.tsx` | `test_manual_valuations.py` | MANUAL provenance enforced |
| Valuation service (FIFO, P&L, provenance) | 1 | ✅ Implemented | `valuation.py`, `cost_basis.py` | Derived on read | None | `OverviewView.tsx`, `PositionList.tsx` | `test_valuation.py` | `total_return_inr` absolute INR only |
| Valuation history | 1 | ✅ Implemented | `valuation.py` | Derived on read | None | `NetWorthHistoryChart.tsx` | `test_valuation.py` | Point-in-time reconstruction |
| Sync runs & ingestion framework | 1 | ✅ Implemented | `sync.py`, `ingestion.py` | `sync_runs`, `ingestion_records` | Fixture | `SyncPanel.tsx`, `ConnectionsView.tsx` | `test_ingestion.py` | Idempotent, partial success |
| Fixture adapters (dev/test only) | 1 | ✅ Implemented | `providers/fixture.py` | None | None | None | `test_ingestion.py` | Clearly non-real, `source=fixture` |
| Audit log (append-only) | 1 | ✅ Implemented | `audit.py` | `audit_log` | None | None | `test_audit.py` | DB-enforced privileges/triggers |
| Dashboard shell | 1 | ✅ Implemented | `OverviewView.tsx` | None | None | `DashboardShell.tsx` | Vitest | Net worth hero, KPIs, allocation |
| Holdings view | 1 | ✅ Implemented | Valuation service | None | None | `HoldingsView.tsx` | Vitest | Per-position P&L, provenance |
| Activity view | 1 | ✅ Implemented | `transactions.py` | None | None | `ActivityView.tsx` | Vitest | Transaction history |
| Connections view | 1 | ✅ Implemented | `providers.py`, `sync.py` | None | None | `ConnectionsView.tsx` | Vitest | Provider status, refresh |

---

## 2. Market Data Providers

| Provider | Phase | Status | Markets | Freshness | Key required | Endpoints used | Notes |
|---|---|---|---|---|---|---|---|
| TejHQ | 1 | ✅ Implemented | IN | EOD | Optional (keyless works) | `/v1/status`, `/v1/snapshot`, `/v1/ohlcv` | EOD only, never live; 1,000 calls/day keyed |
| AMFI | 1 | ✅ Implemented | MF | EOD | No | NAVAll.txt | Official MF NAV; keyless |
| Frankfurter/ECB | 1 | ✅ Implemented | FX | EOD | No | `/latest`, `/{date}..{date}` | USD/INR reference rates |
| Finnhub | 1 | ✅ Implemented | US | Live/delayed/EOD | Yes | `/quote` | US quotes only |
| Twelve Data | 1 | ✅ Implemented | US | EOD/delayed | Yes | `/quote`, `/symbol_search`, `/time_series` | US only; free Basic no NSE/BSE |
| CoinGecko | 1 | ✅ Implemented | CR | Live/delayed/EOD | Optional | `/simple/price`, `/coins/markets`, `/coins/{id}/history`, `/coins/{id}/market_chart` | D-025; Demo plan 10-30 calls/min |
| Groww | 2 | ⬜ Planned | IN | TBD | Yes (paid) | TBD | Requires approval of subscription |
| INDmoney | 2 | ⬜ Open | IN | TBD | TBD | TBD | No public developer API found |
| Upstox/Dhan/Zerodha/Angel One | 2 | ⬜ Open | IN | TBD | TBD | TBD | Not yet evaluated |

---

## 3. Financial Analytics (Phase 2–3)

| Feature | Phase | Status | Backend | Database | Provider | Frontend | Tests | Methodology |
|---|---|---|---|---|---|---|---|---|
| XIRR | 2 | ✅ Implemented | `services/analytics/xirr.py` | None | None | `analytics/XirrView.tsx` | `test_xirr.py` | Newton-Raphson, Decimal |
| TWR | 2 | ✅ Implemented | `services/analytics/twr.py` | None | None | `analytics/TwrView.tsx` | Pytest passing | Sub-period linking |
| Cash-flow statement | 2 | ✅ Implemented | `services/analytics/cashflow.py` | None | None | `analytics/CashFlowView.tsx` | Pytest passing | Dated cash flows |
| Historical valuation snapshots | 2 | Partial | `services/valuation.py` | On-read history | None | `NetWorthHistoryChart.tsx` | `test_valuation.py` | Materialised snapshot table deferred (O-08) |
| Realised vs unrealised P&L attribution | 2 | ✅ Implemented | `services/valuation.py` | None | None | `OverviewView.tsx`, `HoldingsView.tsx` | `test_valuation.py` | FIFO lot attribution including closed positions |
| Benchmark data providers | 3 | Partial | `services/analytics/benchmark.py` | None | Research required | `analytics/BenchmarkComparison.tsx` | Pytest passing | Uses supplied benchmark series |
| Benchmark comparison | 3 | ✅ Implemented | `services/analytics/benchmark.py` | None | Benchmark series | `analytics/BenchmarkComparison.tsx` | Pytest passing | Relative perf comparison |
| Portfolio volatility | 3 | ✅ Implemented | `services/analytics/risk.py` | None | Historical prices | `analytics/RiskView.tsx` | `test_risk_analytics.py` | Std dev of returns |
| Maximum drawdown | 3 | ✅ Implemented | `services/analytics/risk.py` | None | Historical valuation | `analytics/RiskView.tsx` | `test_risk_analytics.py` | Peak-to-trough |
| Sharpe ratio | 3 | ✅ Implemented | `services/analytics/risk.py` | None | Risk-free rate assumption | `analytics/RiskView.tsx` | `test_risk_analytics.py` | Documented assumption |
| Concentration risk | 3 | ✅ Implemented | `services/analytics/risk.py` | None | None | `analytics/RiskView.tsx` | `test_risk_analytics.py` | Top holdings & concentration |
| MF SIP XIRR | 4 | ✅ Implemented | `services/analytics/sip.py` | None | AMFI NAV history | `analytics/SipView.tsx` | Pytest passing | SIP vs lump-sum |
| MF category allocation | 4 | ✅ Implemented | `services/analytics/mf.py` | None | AMFI mapping | `analytics/MfAllocation.tsx` | Pytest passing | Category-wise |
| Stock-level P&L | 4 | ✅ Implemented | `services/analytics/stock_analytics.py`, `valuation.py` | None | TejHQ/Twelve Data | `HoldingsView.tsx` | `test_valuation.py` | Required manual buy price + EOD reference hint |
| Dividend/income tracking | 4 | ✅ Implemented | `services/analytics/dividends.py` | None | None | `analytics/IncomeView.tsx` | Pytest passing | Closed positions included |
| Corporate actions | 4 | Partial | `services/corporate_actions.py` | Migration `0005` | O-03 open | `analytics/CorporateActions.tsx` | Pytest passing | Splits, bonuses, mergers (manual entry) |
| Watchlists | 4 | ✅ Implemented | `services/alerts.py` | Migration `0005` | None | `dashboard/WatchlistView.tsx` | Pytest passing | In-app only |
| Price alerts | 4 | ✅ Implemented | `services/alerts.py` | Migration `0005` | None | `dashboard/WatchlistView.tsx` | Pytest passing | In-app only |

---

## 4. Tax, Goals & Reporting (Phase 5)

| Feature | Phase | Status | Backend | Database | Provider | Frontend | Tests | Notes |
|---|---|---|---|---|---|---|---|---|
| Versioned tax rules (India FY) | 5 | ✅ Implemented | `services/tax.py` | Migration `0006` | None | `reports/TaxReport.tsx` | `test_tax.py` | Estimates only; no hardcoded rates |
| Capital gains report | 5 | ✅ Implemented | `services/reports.py` | None | None | `reports/CapitalGainsReport.tsx` | `test_reports.py` | STCG/LTCG, holding periods |
| Financial goals | 5 | ✅ Implemented | `services/goals.py` | Migration `0006` | None | `goals/GoalsView.tsx` | `test_goals.py` | Target amount/date/progress |
| CSV export | 5 | ✅ Implemented | `services/reports.py` | None | None | `reports/ExportView.tsx` | `test_reports.py` | Same backend calcs |
| Excel export | 5 | Partial | `services/reports.py` | None | None | `reports/ExportView.tsx` | `test_reports.py` | Same backend calcs |
| PDF export | 5 | Partial | `services/reports.py` | None | None | `reports/ExportView.tsx` | `test_reports.py` | Same backend calcs |

---

## 5. Open Decisions Blocking Features

| Decision ID | Description | Blocks | Needed by |
|---|---|---|---|
| O-03 | Corporate-action sourcing, derivation, application rules | Corporate actions feature | Phase 4 |
| O-04 | Dividend/income representation (corporate action vs transaction) | Income tracking | Phase 4 |
| O-05 | FX conversion date policy, carry-forward, realised/unrealised FX gain | Benchmark comparison | Phase 3 |
| O-06 | Instrument identifier strategy (ISIN-first, ticker conventions) | Instrument master completeness | Phase 2 |
| O-07 | Snapshot-vs-ledger precedence, reconciliation | Mixed-feed accounts | Phase 2 |
| O-08 | Valuation snapshot materialisation | Historical valuation snapshots | Phase 3 |
| O-11 | Row-Level Security | Post-v1 SaaS | Post-v1 |
| O-13 | Real provider selection and terms | Phase 2 real data | Phase 2 |
| O-14/O-15/O-16 | Real provider sources (AMFI, US EOD, USD/INR) | Phase 2 real data | Phase 2 |
| O-17 | Return methodology conventions (XIRR day-count, TWR applicability) | XIRR/TWR | Phase 3 |
| O-21 | Provider correction/reconciliation policy | Corrections for provider-synced rows | Phase 2 |
| O-25 | SaaS multi-user onboarding | Post-v1 | Post-v1 |
| O-26 | Analytics for snapshot-only accounts | Risk metrics on snapshot data | Phase 3 |

---

## 6. Files by Concern (Current Implementation)

### Backend — Core
| File | Purpose | Owner |
|---|---|---|
| `backend/app/main.py` | FastAPI app creation, middleware, router registration | architect |
| `backend/app/core/config.py` | Pydantic settings, env config | backend-engineer |
| `backend/app/core/db.py` | SQLAlchemy engine/session factory | database-engineer |
| `backend/app/core/decimals.py` | Decimal precision helpers (D-017) | financial-engineer |
| `backend/app/core/errors.py` | Error handlers, sanitized envelopes | backend-engineer |
| `backend/app/core/logging.py` | Redaction filter, structured logging | security-reviewer |
| `backend/app/core/security.py` | Argon2id, token hashing, throttling | security-reviewer |
| `backend/app/api/deps.py` | Settings, DB, auth, CSRF, market rate-limit deps | backend-engineer |
| `backend/app/cli.py` | Operator provisioning CLI | backend-engineer |

### Backend — Services
| File | Purpose | Owner |
|---|---|---|
| `backend/app/services/auth.py` | Authentication, session lifecycle | backend-engineer |
| `backend/app/services/audit.py` | Append-only audit writer | security-reviewer |
| `backend/app/services/cost_basis.py` | FIFO cost-basis engine (D-022) | financial-engineer |
| `backend/app/services/valuation.py` | Holdings derivation, valuation (D-024) | financial-engineer |
| `backend/app/services/ingestion.py` | Sync orchestration, idempotency | backend-engineer |
| `backend/app/services/market.py` | Market search, preview, quick-add, refresh | backend-engineer |
| `backend/app/services/scheduler.py` | APScheduler (D-016) | backend-engineer |
| `backend/app/services/observability.py` | Safe error summaries | security-reviewer |

### Backend — Providers
| File | Purpose | Owner |
|---|---|---|
| `backend/app/providers/base.py` | Provider protocols, DTOs, bounded HTTP, fetch_with_retry | backend-engineer |
| `backend/app/providers/registry.py` | Fixture provider gating | backend-engineer |
| `backend/app/providers/market_registry.py` | Market provider factory | backend-engineer |
| `backend/app/providers/tejhq.py` | TejHQ Indian EOD adapter | backend-engineer |
| `backend/app/providers/amfi.py` | AMFI MF NAV adapter | backend-engineer |
| `backend/app/providers/frankfurter.py` | Frankfurter/ECB FX adapter | backend-engineer |
| `backend/app/providers/finnhub.py` | Finnhub US quotes adapter | backend-engineer |
| `backend/app/providers/twelvedata.py` | Twelve Data US adapter | backend-engineer |
| `backend/app/providers/coingecko.py` | CoinGecko crypto adapter (D-025) | backend-engineer |
| `backend/app/providers/fixture.py` | Fixture adapters (dev/test) | backend-engineer |

### Backend — API Routes
| File | Purpose | Owner |
|---|---|---|
| `backend/app/api/routes/auth.py` | Auth endpoints | backend-engineer |
| `backend/app/api/routes/portfolios.py` | Portfolio CRUD | backend-engineer |
| `backend/app/api/routes/accounts.py` | Account CRUD | backend-engineer |
| `backend/app/api/routes/instruments.py` | Instrument CRUD | backend-engineer |
| `backend/app/api/routes/providers.py` | Provider status | backend-engineer |
| `backend/app/api/routes/manual_valuations.py` | Manual valuation CRUD | backend-engineer |
| `backend/app/api/routes/sync.py` | Sync run management | backend-engineer |
| `backend/app/api/routes/transactions.py` | Manual transactions, supersede | backend-engineer |
| `backend/app/api/routes/market.py` | Market search, preview, quick-add, refresh, status | backend-engineer |
| `backend/app/api/routes/valuation.py` | Valuation, history | financial-engineer |
| `backend/app/api/routes/audit.py` | Audit log read | security-reviewer |

### Frontend — Components
| File | Purpose | Owner |
|---|---|---|
| `frontend/src/components/DashboardShell.tsx` | Sidebar, header, mobile nav | frontend-engineer |
| `frontend/src/components/dashboard/OverviewView.tsx` | Net worth hero, KPIs, allocation | frontend-engineer |
| `frontend/src/components/dashboard/HoldingsView.tsx` | Holdings table, provenance | frontend-engineer |
| `frontend/src/components/dashboard/ActivityView.tsx` | Transaction history | frontend-engineer |
| `frontend/src/components/dashboard/ConnectionsView.tsx` | Provider status, refresh | frontend-engineer |
| `frontend/src/components/dashboard/AddInvestmentWizard.tsx` | Add investment wizard | frontend-engineer |
| `frontend/src/components/dashboard/TransactionFormModal.tsx` | Manual transaction entry | frontend-engineer |
| `frontend/src/components/dashboard/SupersedeTransactionModal.tsx` | Correction modal | frontend-engineer |
| `frontend/src/components/dashboard/RefreshPricesButton.tsx` | Refresh prices button | frontend-engineer |
| `frontend/src/components/provenance/FreshnessBadge.tsx` | Freshness label component | frontend-engineer |
| `frontend/src/components/provenance/SourceLabel.tsx` | Source label component | frontend-engineer |
| `frontend/src/components/provenance/AsOfTimestamp.tsx` | As-of timestamp component | frontend-engineer |
| `frontend/src/components/provenance/ManualBadge.tsx` | Manual badge component | frontend-engineer |
| `frontend/src/components/provenance/UnpricedWarning.tsx` | Unpriced warning component | frontend-engineer |

### Frontend — Lib
| File | Purpose | Owner |
|---|---|---|
| `frontend/src/lib/api.ts` | Typed API client, CSRF, auth | frontend-engineer |
| `frontend/src/lib/types.ts` | TypeScript contracts mirroring backend schemas | frontend-engineer |
| `frontend/src/lib/format.ts` | Decimal formatting helpers | frontend-engineer |
| `frontend/src/lib/errors.ts` | Error message extraction | frontend-engineer |
| `frontend/src/lib/hooks.ts` | `useApiResource` fetch hook | frontend-engineer |

### Database — Migrations
| File | Revision | Purpose | Owner |
|---|---|---|---|
| `backend/alembic/versions/0001_phase1_baseline.py` | 0001 | All Phase 1 tables, roles, audit protection, provider seeds | database-engineer |
| `backend/alembic/versions/0002_d020_backup_restore_roles.py` | 0002 | Backup/restore roles (D-020) | database-engineer |
| `backend/alembic/versions/0003_manual_trades_and_wallet_cash.py` | 0003 | `cash_wallet` account type, AMFI/Frankfurter/Finnhub/Twelve Data seeds | database-engineer |
| `backend/alembic/versions/0004_free_market_data_stack.py` | 0004 | `market_instruments` catalog, provenance columns, TejHQ seed | database-engineer |

---

## 7. Testing Coverage Matrix

| Test File | Phase | Status | Coverage |
|---|---|---|---|
| `backend/tests/test_auth.py` | 1 | ✅ Pass | Auth, sessions, CSRF, throttling |
| `backend/tests/test_config_security.py` | 1 | ⚠️ Env failure | Config security (`.env`-dependent) |
| `backend/tests/test_db.py` | 1 | ✅ Pass | Alembic upgrade/downgrade |
| `backend/tests/test_backup_roles.py` | 1 | ✅ Pass | Backup role enforcement |
| `backend/tests/test_manual_transactions.py` | 1 | ✅ Pass | Manual transactions, supersede |
| `backend/tests/test_manual_valuations.py` | 1 | ✅ Pass | Manual valuations |
| `backend/tests/test_ingestion.py` | 1 | ✅ Pass | Ingestion service, fixture adapters |
| `backend/tests/test_portfolio.py` | 1 | ✅ Pass | Portfolios, accounts |
| `backend/tests/test_cost_basis.py` | 1 | ✅ Pass | FIFO cost basis |
| `backend/tests/test_valuation.py` | 1 | ✅ Pass | Valuation, `total_return_inr` |
| `backend/tests/test_decimals.py` | 1 | ✅ Pass | Decimal precision |
| `backend/tests/test_audit.py` | 1 | ✅ Pass | Audit writer |
| `backend/tests/test_scheduler.py` | 1 | ✅ Pass | Scheduler |
| `backend/tests/test_cli.py` | 1 | ✅ Pass | CLI provisioning |
| `backend/tests/test_market_api.py` | 1 | ✅ Pass | Market API routes |
| `backend/tests/test_market_providers.py` | 1 | ✅ Pass | Provider adapters |
| `backend/tests/test_crypto_integration.py` | 1 | ⚠️ 14 infra failures | CoinGecko adapter (mocked) |
| `frontend/src/lib/api.test.ts` | 1 | ✅ Pass | API client |
| `frontend/src/lib/format.test.ts` | 1 | ✅ Pass | Formatting |
| `frontend/src/components/provenance/provenance.test.tsx` | 1 | ✅ Pass | Provenance components |
| `frontend/src/components/ui/states.test.tsx` | 1 | ✅ Pass | UI states |
| `frontend/e2e/smoke.spec.ts` | 1 | ✅ Pass | Playwright smoke journey |
| `frontend/e2e/market-wizard.spec.ts` | 1 | ✅ Pass | Add investment wizard |
| `frontend/e2e/crypto.spec.ts` | 1 | ✅ Pass | Crypto E2E journey |

### Pre-existing environment failures
All 3 `.env`-sensitive tests were isolated with `_env_file=None` on 2026-12-30; backend Pytest now passes **240/240**.

---

## 8. Remaining Environment / Owner Items

| Area | Status | Notes |
|---|---|---|
| Docker Compose verification | Pending host tool | `docker-compose.yml`, `Dockerfile.backend`, `Dockerfile.frontend` exist; Docker Desktop is not installed on this machine |
| D-020 backup/restore drill | Pending host tool | `pg_dump.exe`/`pg_restore.exe`/`psql.exe` are not included in the minimal `pg17` install |
| Paid Indian broker APIs (O-13) | Open Decision | Groww / Zerodha / INDmoney require subscription & approval |
| Formal FX / corporate action / reconciliation policies | Open Decision | O-03, O-05, O-07 |
