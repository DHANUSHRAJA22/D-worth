# D-worth — Local Backup & Restore Runbook (D-020)

| | |
|---|---|
| **Policy** | D-020 / O-10 (Accepted 2026-12-29) |
| **Format** | PostgreSQL 17 logical custom-format archive (`pg_dump --format=custom`) |
| **Location** | Local directory outside the repository & DB volume (default `%LOCALAPPDATA%\D-worth\backups`) |
| **Retention** | 14 days (expired `dworth_*.dump` archives pruned after a successful backup) |
| **Roles** | `dworth_backup` (read-only source dump) and `dworth_restore` (`CREATEDB`, no access to source DB), created by Alembic migration `0002_d020_backup_restore_roles` |

## Prerequisites

1. **PostgreSQL 17 client tools:** `pg_dump.exe`, `pg_restore.exe`, and `psql.exe` on `PATH` or in `DWORTH_PG_BIN_DIR`.
   - Note: The minimal runtime at `C:\Users\rdhan\AppData\Local\Tools\pg17\bin\` on the current dev machine includes `postgres.exe`, `initdb.exe`, and `pg_ctl.exe`, but does **not** include `pg_dump.exe`, `pg_restore.exe`, or `psql.exe`. Install the full PostgreSQL 17 client binaries before executing a real backup or restore drill.
2. **libpq service file** (`%APPDATA%\postgresql\.pg_service.conf` or `DWORTH_PG_SERVICE_FILE`) containing a `[dworth_backup]` section targeting `localhost` / `127.0.0.1` / `::1` with **no password** inside the file.
3. **ACL-protected PGPASS file** referenced by `DWORTH_PGPASS_FILE`. Only the current Windows user, `SYSTEM`, and local `Administrators` may have Allow ACEs.
4. **Backup directory** outside this repository (default `%LOCALAPPDATA%\D-worth\backups`).

Never place database passwords in command-line arguments, `.env` files checked into git, logs, or agent prompts.

## Creating a backup

```powershell
$env:DWORTH_PG_SERVICE = "dworth_backup"
$env:DWORTH_PGPASS_FILE = "<ABSOLUTE-PATH-TO-PROTECTED-PGPASS-FILE>"
# Optional if pg_dump.exe is not on PATH:
# $env:DWORTH_PG_BIN_DIR = "<PATH-TO-PG17-BIN>"
# Optional dry run:
.\infrastructure\backup\Backup-Dworth.ps1 -WhatIf
# Real backup:
.\infrastructure\backup\Backup-Dworth.ps1
```

On success, the script writes JSON with `status: "succeeded"`, `archive_path`, `size_bytes`, `sha256`, `created_utc`, `pg_dump_version`, `retention_days: 14`, and `expired_archives_removed`.

## Verifying an archive (non-destructive)

```powershell
pg_restore.exe --list "<PATH-TO-DUMP-FILE>"
```

## Restoring into a clean disposable database (restore drill)

Never restore directly over the live application database. Always target a fresh, uniquely named database (for example `dworth_restore_drill_YYYYMMDD`) using the `dworth_restore` role:

```powershell
# 1. Create clean target database (uses libpq service/pgpass; no password on CLI)
createdb.exe --no-password --username=dworth_restore --host=127.0.0.1 --port=5433 dworth_restore_drill_20261229

# 2. Restore custom-format archive
pg_restore.exe --no-password --username=dworth_restore --host=127.0.0.1 --port=5433 `
  --dbname=dworth_restore_drill_20261229 --no-owner --no-privileges "<PATH-TO-DUMP-FILE>"

# 3. Verify row counts / schema integrity (read-only)
psql.exe --no-password --username=dworth_restore --host=127.0.0.1 --port=5433 `
  --dbname=dworth_restore_drill_20261229 -c "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name;"
psql.exe --no-password --username=dworth_restore --host=127.0.0.1 --port=5433 `
  --dbname=dworth_restore_drill_20261229 -c "SELECT version_num FROM alembic_version;"
```

Record the source DB name, disposable target DB name, archive SHA-256, `pg_dump`/`pg_restore` version, timestamp, and verification result without recording credentials or sensitive financial records.

## Restore Drill Status

- **Status:** **Not yet executed** — blocked on missing `pg_dump.exe` / `pg_restore.exe` / `psql.exe` binaries on this host.
- Least-privilege roles (`dworth_backup`, `dworth_restore`) and migration compatibility are verified by `backend/tests/test_backup_roles.py`.
