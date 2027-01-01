# D-worth
<<<<<<< HEAD

Personal wealth and portfolio tracking platform: a unified dashboard to
monitor, analyze and understand a complete financial portfolio across Indian
and US equities, mutual funds and ETFs, gold, and cash / fixed income.

D-worth is a **tracking and analytics** platform, not a trading application.
It does not place orders. Every market data point records its source,
timestamp and freshness class, and financial calculations use exact
`Decimal` / `NUMERIC` arithmetic and are independently tested.

## Status

- **Phase 0 (Docs & Decisions):** Approved baseline ([PRD](docs/PRD.md), [Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md), [Database Design](docs/database/DATABASE_DESIGN.md), [Decisions](docs/decisions/TECHNICAL_DECISIONS.md) v0.6, [Security](docs/security/SECURITY_REQUIREMENTS.md)).
- **Phase 1 (Foundation):** Implemented with fixture adapters only. Backend (FastAPI, SQLAlchemy, Alembic, Argon2id opaque sessions, CSRF, append-only audit log, APScheduler 3.11, ingestion framework, valuation, manual valuations), frontend (Next.js 16 + React 19 + TypeScript strict + Tailwind 4), tests (Pytest, Vitest, Playwright), and D-020 host backup script are in place.
- **Market data (D-023/D-024, accepted 2026-12-29/2026-12-30):** The approved free stack is TejHQ EOD for Indian stocks/ETFs/gold ETFs (personal single-owner use per TejHQ terms; EOD only, never live), official AMFI NAV for Indian mutual funds, Frankfurter/ECB USD/INR, and Finnhub + Twelve Data for US symbols (Twelve Data's free plan does **not** cover NSE/BSE). Provider adapters for AMFI, Frankfurter/ECB, Finnhub and Twelve Data exist in `backend/app/providers/`; the TejHQ adapter is being implemented against D-024. Implementation and testing are in progress — no verified real-data results are claimed here. See [Market data sources, freshness and storage](#market-data-sources-freshness-and-storage).
- **Phase 2 (Portfolio Tracking):** Provider-independent tracking views and reconciliation foundations can proceed without committing to a vendor. Real broker/market-data integrations follow the approved free stack (D-024); broker/portfolio providers (O-13) remain gated pending decisions.

> **Fixture mode warning:** Phase 1 uses deterministic, clearly non-real fixture data (`source = fixture`). Fixture adapters are disabled in `production`.

## Engineering standards

All contributors (human and AI) must follow [AGENTS.md](AGENTS.md).

## Project layout

```text
frontend/              Next.js + TypeScript web application (Vitest + Playwright)
backend/               FastAPI service, SQLAlchemy models, Alembic migrations, Pytest
docs/                  PRD, architecture, database, security, decisions, operations
infrastructure/backup/ Host-side D-020 PostgreSQL backup script (PowerShell)
.opencode/             Agents, skills, commands and OpenCode MCP configuration
```

## Configuration

Copy `.env.example` to `backend/.env` and replace every placeholder locally. The backend reads `.env` from its working directory, so in the local development setup below the file must live at `backend/.env` (it must contain `DWORTH_DATABASE_URL` etc.). Never commit `.env` or secrets.

- `DWORTH_DATABASE_URL` — runtime least-privilege PostgreSQL role (`dworth_app`). **Required.** The runtime never receives owner/migration credentials.
- `DWORTH_OWNER_DATABASE_URL` — schema-owner role (`dworth_owner`), used **only** by Alembic migration commands.
- `DWORTH_COOKIE_SECURE` — defaults to `true`. May only be set to `false` for local HTTP development/testing when `DWORTH_FRONTEND_ORIGIN` is `localhost` or `127.0.0.1` (never allowed in `production`).
- `DWORTH_FIXTURE_MODE` — defaults to `false`. Set to `true` only in local development/test to enable fixture adapters.
- `DWORTH_SCHEDULER_ENABLED` — defaults to `false`. Always disabled in `test`. **Single-process requirement:** APScheduler runs in-process with an in-memory job store; run exactly one backend process (`WEB_CONCURRENCY=1` / `worker_count=1`).
- `DWORTH_STALE_AFTER_DAYS` — defaults to `7` calendar days (D-019 / O-20).
- `DWORTH_TEJHQ_API_KEY` — optional free TejHQ key for Indian stock/ETF EOD prices (D-024). Without a key, the keyless public TejHQ endpoints are used with lower limits (500 calls/day, 5 requests/10 s, cached). Keys are set only in `backend/.env`; never commit or log them.
- `DWORTH_FINNHUB_API_KEY`, `DWORTH_TWELVEDATA_API_KEY` — optional free-tier keys for US market data (D-023; Twelve Data's free plan covers US/non-Indian symbols only, not NSE/BSE). Same key-handling rules: `backend/.env` only, never committed or logged.
- AMFI NAV and Frankfurter/ECB FX are keyless official sources (D-024) — no configuration required.

## Market data sources, freshness and storage

Approved in D-023/D-024 ([decision register](docs/decisions/TECHNICAL_DECISIONS.md)). Implementation is in progress, so the table below describes the approved design and limits, not verified test results.

### Sources and limits

| Data | Source | Freshness | Access / limits |
| --- | --- | --- | --- |
| Indian stocks, ETFs, gold ETFs (NSE/BSE) | TejHQ — raw unadjusted EOD close (the adjusted endpoint is not used for valuation) | `eod` only — never live | Free key `DWORTH_TEJHQ_API_KEY`: 1,000 calls/day, 300/minute. Keyless public fallback (OHLCV/snapshot/status): 500 calls/day, 5 requests/10 s, with caching. **Personal single-owner use only per TejHQ data terms** — not for showing data to other users or in a public/SaaS product |
| Indian mutual funds | Official AMFI NAV (latest + historical) | `eod` (daily NAV) | Keyless. MFapi.in is optional convenience only, never a source of truth |
| USD/INR FX | Frankfurter / ECB reference rates | `eod`, historical | Keyless |
| US stocks/ETFs | Finnhub (quotes), Twelve Data (history/search/fallback) | `live` / `delayed` / `eod` per provider | Free-tier keys. Twelve Data's free Basic plan covers US/non-Indian symbols only — no NSE/BSE quotes |

Rules: no paid services, no scraping, no unofficial endpoints; prices are never fabricated — a purchase date with no session uses the last available EOD close/NAV **on or before** that date with the actual price date disclosed; stale data is never shown as live.

### Flow and storage

The browser never talks to market-data providers. All fetching is backend-only:

```text
browser → FastAPI (backend) → provider adapters → stored provenance
        → valuation computed on read → formatted UI
```

Market data is stored in PostgreSQL with full provenance (`source`, `as_of`, `fetched_at`, `freshness`) in tables including `prices`, `fx_rates`, `transactions`, `instruments`, `instrument_provider_refs`, the market instrument catalog (`market_instruments`), `manual_valuations`, `sync_runs` and `ingestion_records` (see [Database Design](docs/database/DATABASE_DESIGN.md)). Free-tier rate limits are respected with caching, and scheduled/manual syncs run after publication times. P&L display separates total net worth from Investment P&L (unrealized FIFO-priced market holdings), with realized P&L and dividends shown separately; `total_return_inr` is an absolute INR amount (no total-return percentage while O-17 is open).

## Local development

### Database migrations (owner role only)

```powershell
cd backend
$env:DWORTH_OWNER_DATABASE_URL = "postgresql+psycopg://dworth_owner:<PASSWORD>@localhost:5433/dworth"
$env:DWORTH_DATABASE_URL = "postgresql+psycopg://dworth_app:<PASSWORD>@localhost:5433/dworth"
.\.venv\Scripts\python.exe -m alembic upgrade head
```

### Provision a local user (operator CLI, D-015 / O-12)

There is no self-registration or web setup endpoint. Passwords are read from an interactive hidden prompt and rejected if passed via argv or environment variables.

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli create-user --email you@example.com
# Password reset (revokes existing sessions and records an audit event):
.\.venv\Scripts\python.exe -m app.cli reset-password --email you@example.com
```

### Run backend

```powershell
cd backend
$env:DWORTH_APP_ENV = "development"
$env:DWORTH_DATABASE_URL = "postgresql+psycopg://dworth_app:<PASSWORD>@localhost:5433/dworth"
$env:DWORTH_COOKIE_SECURE = "false"
$env:DWORTH_FIXTURE_MODE = "true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Run frontend

```powershell
cd frontend
npm.cmd run dev
```

Open `http://localhost:3000`.

## Running tests

### Backend (Pytest)

Requires PostgreSQL test DB (`dworth_test`, default `localhost:5433`). Note that `tests/conftest.py` resets `dworth_test` via Alembic downgrade/upgrade.

```powershell
cd backend
$env:DWORTH_DATABASE_URL = "postgresql+psycopg://dworth_app@localhost:5433/dworth_test"
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend (TypeScript, ESLint, Vitest)

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
```

### End-to-End (Playwright)

```powershell
cd frontend
npm.cmd run test:e2e
```

Playwright resets the dedicated `dworth_e2e` database via `backend/scripts/e2e_setup.py`, starts FastAPI and Next.js locally, and runs the smoke journey.

## Backups and restore (D-020)

See [docs/operations/BACKUP_RESTORE.md](docs/operations/BACKUP_RESTORE.md).
=======
portfolio Tracking App
>>>>>>> origin/main
