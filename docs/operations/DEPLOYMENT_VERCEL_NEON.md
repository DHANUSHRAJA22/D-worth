# D-worth Deployment Runbook: Vercel + Neon PostgreSQL

> **Status:** Deployment-ready configuration prepared locally. Live deployment requires authorized Vercel and Neon credentials/projects (never overwrite unrelated projects or databases).

## 1. Environment Split (Least Privilege)

| Variable | Runtime (Vercel/API) | Migrations (CI/Operator) | Purpose |
| --- | --- | --- | --- |
| `DWORTH_DATABASE_URL` | Required (`dworth_app` role via Neon **pooled** `-pooler` host) | — | Least-privilege application runtime connection |
| `DWORTH_OWNER_DATABASE_URL` | **NEVER set in runtime** | Required (`dworth_owner` role via Neon **direct** host) | Alembic migrations only (`alembic upgrade head`) |
| `DWORTH_APP_ENV` | `production` | `production` | Enforces HTTPS cookies, disables dev bypasses |
| `DWORTH_COOKIE_SECURE` | `true` | — | Secure HttpOnly session cookies |
| `DWORTH_FRONTEND_ORIGIN` | `https://<your-domain>` | — | Strict CORS origin allowlist |
| `DWORTH_SCHEDULER_ENABLED` | `false` | — | Serverless-safe; manual refresh only |
| `DWORTH_SKIP_AUTH` | `false` (or unset) | — | Rejected by validator outside `development` |
| `DWORTH_FIXTURE_MODE` | `false` | — | Rejected by validator in `production` |
| `BACKEND_API_URL` | `https://<your-api-domain>` | — | Next.js `/api/*` rewrite target |

## 2. Neon PostgreSQL Pooling & Migrations

- Create two distinct database roles on Neon:
  - `dworth_owner` — owns schema objects; used exclusively with Neon's **direct (non-pooled)** connection string for `alembic upgrade head`.
  - `dworth_app` — runtime role with `SELECT, INSERT, UPDATE, DELETE` on application tables and `SELECT, INSERT` only on `audit_log`; used with Neon's **pooled (`-pooler`)** connection string and `sslmode=require`.
- Never run destructive pytest suites against Neon production.

## 3. Pre-Deploy & Post-Deploy Checklist

1. Run migrations using direct `DWORTH_OWNER_DATABASE_URL`: `alembic upgrade head` (target `0015_decision_platform`).
2. Verify `/api/v1/health` returns `{"status":"ok","database":"ok","environment":"production","scheduler":"disabled","fixture_mode":false}`.
3. Using synthetic test account data, verify sign-in/sign-out, portfolio creation, transaction entry, manual price refresh, privacy mode (`Hide amounts`), AI consent prompt, and JSON Passport export/import round-trip.
4. Confirm backups via `pg_dump` (see `docs/operations/BACKUP_RESTORE.md`) and test restoration into an isolated scratch database.
