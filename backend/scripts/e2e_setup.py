"""Reset and seed the dedicated local end-to-end test database.

Test-only helper used by the Playwright smoke journey. It is NOT an operator
provisioning path: it invokes the operator CLI function with an injected
password prompt for a fixture test account, so the test password is never
passed through argv, environment variables or logs. Never point this script at
a real database: it drops and recreates the named e2e database.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

E2E_EMAIL = "e2e@example.com"
# Test-only credential matching frontend/e2e/support.ts. Not used anywhere else.
E2E_PASSWORD = "E2eTestPassword!2026"
E2E_DB_NAME = "dworth_e2e"

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _base_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items()}


def main() -> int:
    import psycopg

    owner_url = os.environ["DWORTH_E2E_OWNER_DATABASE_URL"]
    app_url = os.environ["DWORTH_E2E_DATABASE_URL"]
    db_name = os.environ.get("DWORTH_E2E_DB_NAME", E2E_DB_NAME)
    if db_name != E2E_DB_NAME:
        raise SystemExit(f"Refusing to reset unexpected database name: {db_name}")
    pghost = os.environ.get("DWORTH_E2E_PGHOST", "localhost")
    pgport = int(os.environ.get("DWORTH_E2E_PGPORT", "5433"))

    with psycopg.connect(
        host=pghost, port=pgport, user="dworth_owner", dbname="postgres", autocommit=True
    ) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{db_name}" OWNER dworth_owner')

    migration_env = _base_env()
    migration_env["DWORTH_OWNER_DATABASE_URL"] = owner_url
    migration_env["DWORTH_DATABASE_URL"] = app_url
    migration_env.setdefault("DWORTH_APP_ENV", "development")
    migration_env.setdefault("DWORTH_COOKIE_SECURE", "false")
    migration_env.setdefault("DWORTH_FIXTURE_MODE", "true")
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=migration_env,
        check=True,
    )

    sys.path.insert(0, str(BACKEND_DIR))
    from app.cli import main as cli_main
    from app.core.config import Settings
    from app.core.db import build_session_factory

    settings = Settings(
        app_env="development",
        DWORTH_DATABASE_URL=app_url,
        fixture_mode=True,
        cookie_secure=False,
    )
    factory = build_session_factory(settings)
    code = cli_main(
        ["create-user", "--email", E2E_EMAIL],
        password_prompt=lambda _prompt: E2E_PASSWORD,
        settings=settings,
        session_factory=factory,
    )
    if code != 0:
        return code
    print(f"Seeded e2e database {db_name} with test user {E2E_EMAIL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
