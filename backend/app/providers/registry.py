"""Provider registry with explicit availability/configuration gating."""

from __future__ import annotations

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.fixture import FIXTURE_PROVIDER, FixtureAdapter

SUPPORTED_PROVIDER_CODES = (FIXTURE_PROVIDER,)


def get_provider(provider_code: str, settings: Settings):
    """Return a configured provider adapter or raise a sanitized error.

    Fixture adapters are only available when fixture mode is explicitly
    enabled for a non-production environment. Future real providers have no
    adapter implementation in Phase 1 and are rejected explicitly.
    """
    if provider_code == FIXTURE_PROVIDER:
        if not settings.fixture_mode or settings.app_env == "production":
            raise AppError(
                422,
                "provider_unavailable",
                "Fixture provider is disabled in this environment",
            )
        return FixtureAdapter(settings)
    raise AppError(
        422,
        "provider_unavailable",
        "Provider is not available in Phase 1",
    )
