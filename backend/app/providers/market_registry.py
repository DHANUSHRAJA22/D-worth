"""Market-data provider factory (separate from the ingestion registry).

``registry.get_provider`` stays fixture-only and unchanged; this factory
resolves the D-023 free market-data stack used by the market APIs:

- ``tejhq``        Indian NSE/BSE EOD equities + gold ETFs (keyless fallback)
- ``amfi``         Official MF NAV (keyless)
- ``twelvedata``   US symbols search + daily history (free key)
- ``finnhub``      US current quotes (free key)
- ``frankfurter_ecb`` USD/INR reference FX (keyless)

Availability rules (never log keys):
- TejHQ works keyless for status/snapshot/ohlcv; a configured key only raises
  quota. ``TejHQAdapter`` therefore constructs without credentials.
- Twelve Data / Finnhub require their configured key and raise
  ``ProviderCredentialsError`` otherwise.
- AMFI / Frankfurter are keyless official sources.
"""

from __future__ import annotations

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.amfi import AMFI_PROVIDER, AmfiNavAdapter
from app.providers.finnhub import FINNHUB_PROVIDER, FinnhubAdapter
from app.providers.frankfurter import FRANKFURTER_PROVIDER, FrankfurterFxAdapter
from app.providers.tejhq import TEJHQ_PROVIDER, TejHQAdapter
from app.providers.twelvedata import TWELVEDATA_PROVIDER, TwelveDataAdapter
from app.providers.coingecko import COINGECKO_PROVIDER, CoinGeckoAdapter

MARKET_PROVIDER_CODES = (
    TEJHQ_PROVIDER,
    AMFI_PROVIDER,
    TWELVEDATA_PROVIDER,
    FINNHUB_PROVIDER,
    FRANKFURTER_PROVIDER,
    COINGECKO_PROVIDER,
)


def _secret_configured(value) -> bool:
    return bool(value and value.get_secret_value().strip())


def market_provider_configured(code: str, settings: Settings) -> bool:
    """Whether a provider is fully configured (keyless sources count as true)."""
    if code in (TEJHQ_PROVIDER, AMFI_PROVIDER, FRANKFURTER_PROVIDER, COINGECKO_PROVIDER):
        return True
    if code == TWELVEDATA_PROVIDER:
        return _secret_configured(settings.twelvedata_api_key)
    if code == FINNHUB_PROVIDER:
        return _secret_configured(settings.finnhub_api_key)
    raise AppError(422, "provider_unavailable", "Unknown market-data provider")


def get_market_provider(code: str, settings: Settings):
    """Return a market-data adapter for ``code`` or a sanitized AppError.

    Unknown codes and unconfigured keyed providers raise ``AppError`` with
    ``provider_unavailable`` (422); callers map provider failures to honest
    warnings instead of fabricating values.
    """
    if code == TEJHQ_PROVIDER:
        return TejHQAdapter(settings)
    if code == AMFI_PROVIDER:
        return AmfiNavAdapter()
    if code == TWELVEDATA_PROVIDER:
        if not _secret_configured(settings.twelvedata_api_key):
            raise AppError(
                422,
                "provider_unavailable",
                "Twelve Data is not configured (DWORTH_TWELVEDATA_API_KEY)",
            )
        return TwelveDataAdapter(settings)
    if code == FINNHUB_PROVIDER:
        if not _secret_configured(settings.finnhub_api_key):
            raise AppError(
                422,
                "provider_unavailable",
                "Finnhub is not configured (DWORTH_FINNHUB_API_KEY)",
            )
        return FinnhubAdapter(settings)
    if code == FRANKFURTER_PROVIDER:
        return FrankfurterFxAdapter()
    if code == COINGECKO_PROVIDER:
        return CoinGeckoAdapter(settings)
    raise AppError(422, 'provider_unavailable', 'Unknown market-data provider')


