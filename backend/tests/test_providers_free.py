"""Offline contract tests for free official market-data adapters (D-023)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app.core.config import Settings
from app.providers.amfi import parse_amfi_nav_text
from app.providers.base import ProviderCredentialsError, ProviderPayloadError
from app.providers.finnhub import FinnhubAdapter, parse_finnhub_quote
from app.providers.frankfurter import parse_frankfurter_payload
from app.providers.twelvedata import TwelveDataAdapter, parse_twelvedata_quote


def test_parse_amfi_nav_text_exact_decimal_and_filtering():
    sample = "\n".join(
        [
            "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date",
            "Open Ended Schemes(Equity Scheme - Large Cap Fund)",
            "120503;INF846K01EW2;-;Axis Bluechip Fund - Direct Plan - Growth;65.4321;29-Dec-2026",
            "120504;INF846K01EX0;-;Ignored Scheme;N.A.;29-Dec-2026",
            "119551;INF209K01YM2;-;Aditya Birla Sun Life Tax Relief 96;42.1000;29-Dec-2026",
        ]
    )
    rows = parse_amfi_nav_text(sample, scheme_codes={"120503", "120504"})
    assert len(rows) == 1
    assert rows[0].instrument_symbol == "120503"
    assert rows[0].value == Decimal("65.4321")
    assert rows[0].freshness == "eod"
    assert rows[0].source == "amfi"
    assert rows[0].currency == "INR"


def test_parse_frankfurter_fx_exact_decimal():
    dto = parse_frankfurter_payload(
        {"amount": "1", "base": "USD", "date": "2026-12-29", "rates": {"INR": "88.2512"}},
        base_currency="USD",
        quote_currency="INR",
    )
    assert dto.rate == Decimal("88.2512")
    assert dto.as_of == date(2026, 12, 29)
    assert dto.freshness == "eod"
    assert dto.source == "frankfurter_ecb"


def test_parse_finnhub_quote_honest_freshness():
    now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
    live = parse_finnhub_quote(
        "AAPL",
        {"c": "255.12", "t": str(int(now.timestamp()) - 60)},
        fetched_at=now,
    )
    assert live.value == Decimal("255.12")
    assert live.freshness == "live"

    delayed = parse_finnhub_quote(
        "AAPL",
        {"c": "255.12", "t": str(int(now.timestamp()) - 3600)},
        fetched_at=now,
    )
    assert delayed.freshness == "delayed"

    eod = parse_finnhub_quote(
        "AAPL",
        {"c": "255.12", "t": str(int(now.timestamp()) - 172800)},
        fetched_at=now,
    )
    assert eod.freshness == "eod"

    with pytest.raises(ProviderPayloadError):
        parse_finnhub_quote("BAD", {"c": "0", "t": "0"}, fetched_at=now)


def test_parse_twelvedata_quote_and_missing_key_gating():
    now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
    dto = parse_twelvedata_quote(
        "RELIANCE:NSE",
        {"close": "1245.50", "currency": "INR", "timestamp": str(int(now.timestamp()) - 1800)},
        fetched_at=now,
    )
    assert dto.value == Decimal("1245.50")
    assert dto.currency == "INR"
    assert dto.freshness == "delayed"

    settings = Settings(
        app_env="test",
        cookie_secure=False,
        fixture_mode=True,
        scheduler_enabled=False,
        DWORTH_DATABASE_URL="postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
        _env_file=None,
    )
    with pytest.raises(ProviderCredentialsError):
        FinnhubAdapter(settings)
    with pytest.raises(ProviderCredentialsError):
        TwelveDataAdapter(settings)
