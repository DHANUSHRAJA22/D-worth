from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    The runtime NEVER receives migration/owner database credentials; only
    ``database_url`` (the least-privilege runtime role) is part of this model.
    """

    model_config = SettingsConfigDict(
        env_prefix="DWORTH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "D-worth"
    api_prefix: str = "/api/v1"

    # Runtime database connection (dworth_app role only). No credential-bearing
    # fallback is permitted; configuration must come from DWORTH_DATABASE_URL.
    database_url: SecretStr = Field(
        validation_alias="DWORTH_DATABASE_URL",
        min_length=1,
    )

    # Browser configuration.
    frontend_origin: str = "http://localhost:3000"
    session_cookie_name: str = "dworth_session"
    csrf_cookie_name: str = "dworth_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    # Cookie security. Secure defaults to True and may only be disabled for
    # local HTTP development/test on localhost (never in production).
    cookie_secure: bool = True
    cookie_samesite: Literal["lax", "strict"] = "lax"

    # Session lifetimes.
    session_idle_hours: int = 12
    session_absolute_days: int = 7

    # Login throttling (in-process; sufficient for single-user local mode).
    login_max_attempts: int = 5
    login_window_seconds: int = 300
    login_lockout_seconds: int = 900

    # Password policy.
    password_min_length: int = 12
    password_max_length: int = 1024

    # Argon2id parameters (RFC 9106 low-memory profile defaults; test/dev may
    # lower memory cost via environment).
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536
    argon2_parallelism: int = 4
    argon2_hash_len: int = 32
    argon2_salt_len: int = 16

    # Scheduler (D-016). Disabled by default; always disabled in tests.
    scheduler_enabled: bool = False
    worker_count: int = 1
    scheduler_timezone: str = "Asia/Kolkata"
    scheduler_fixture_interval_minutes: int = 60

    # Fixture adapters are development/test only and never enabled in production.
    fixture_mode: bool = False
    # Test-only failure injection for verifying partial-failure handling.
    fixture_fail_external_id: str | None = None
    # Local development-only login bypass (never allowed in production/test).
    skip_auth: bool = False

    # Phase 1 provisional O-20 staleness threshold for EOD/NAV/FX values.
    stale_after_days: int = 7
    reporting_currency: str = "INR"

    # Optional free-tier market-data API keys (D-023). Never logged or committed.
    finnhub_api_key: SecretStr | None = None
    twelvedata_api_key: SecretStr | None = None
    # TejHQ Indian EOD market data (D-023 extension). The free key is optional:
    # /v1/status, /v1/snapshot and /v1/ohlcv work keyless. Never logged.
    tejhq_api_key: SecretStr | None = None
    # CoinGecko Demo API for cryptocurrency (D-025). Optional key for higher limits.
    # Header: x-cg-demo-api-key. Never logged or committed.
    coingecko_api_key: SecretStr | None = None

    @model_validator(mode="after")
    def _validate_safety_invariants(self) -> "Settings":
        raw_database_url = self.database_url.get_secret_value()
        if "\x00" in raw_database_url:
            raise ValueError("DWORTH_DATABASE_URL is invalid")
        if "://" not in raw_database_url:
            raise ValueError("DWORTH_DATABASE_URL must be a valid PostgreSQL URL")
        scheme, remainder = raw_database_url.split("://", 1)
        if scheme not in ("postgresql", "postgresql+psycopg"):
            raise ValueError(
                "DWORTH_DATABASE_URL must use the PostgreSQL or PostgreSQL/psycopg scheme"
            )
        if "/" not in remainder:
            raise ValueError("DWORTH_DATABASE_URL must include a database name")
        authority, database_path = remainder.split("/", 1)
        if not database_path.strip(" ?"):
            raise ValueError("DWORTH_DATABASE_URL must include a database name")
        if "@" in authority:
            host_part = authority.rsplit("@", 1)[1]
        else:
            host_part = authority
        if not host_part:
            raise ValueError("DWORTH_DATABASE_URL must include a host")
        if "?" in authority:
            raise ValueError("DWORTH_DATABASE_URL is invalid")

        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError("Cookie Secure flag cannot be disabled in production")
        if not self.cookie_secure:
            if self.app_env not in ("development", "test"):
                raise ValueError(
                    "Insecure cookies are only permitted for local HTTP development"
                )
            origin = self.frontend_origin.strip().lower()
            host_part = origin.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
            if host_part not in ("localhost", "127.0.0.1"):
                raise ValueError(
                    "Insecure localhost cookie profile requires a localhost frontend origin"
                )
        if self.app_env == "production" and self.fixture_fail_external_id:
            raise ValueError("Fixture failure injection is not permitted in production")
        if self.app_env == "production" and self.fixture_mode:
            raise ValueError("Fixture adapters cannot be enabled in production")
        if self.skip_auth:
            if self.app_env != "development":
                raise ValueError(
                    "DWORTH_SKIP_AUTH is only permitted when DWORTH_APP_ENV=development"
                )
            origin = self.frontend_origin.strip().lower()
            origin_host = origin.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
            if origin_host not in ("localhost", "127.0.0.1"):
                raise ValueError(
                    "DWORTH_SKIP_AUTH requires a localhost frontend origin"
                )
        if self.app_env == "test" and self.scheduler_enabled:
            raise ValueError("Scheduler must be disabled in automated tests")
        if self.scheduler_enabled and self.worker_count != 1:
            raise ValueError(
                "Scheduler requires exactly one backend process (worker_count=1)"
            )
        if self.password_min_length < 8:
            raise ValueError("Password minimum length must be at least 8")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


