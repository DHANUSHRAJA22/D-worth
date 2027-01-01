"""AMFI official daily mutual fund NAV adapter (free, keyless, EOD).

Latest NAV source: https://www.amfiindia.com/spages/NAVAll.txt
Historical report source:
https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?tp=1&frmdt=..&todt=..

Both are semicolon-delimited text. The current NAVAll layout carries Plan and
Option columns (8 fields); older captures had 6. The historical report layout
is: Scheme Code;Scheme Name;Plan;Option;ISIN Div Payout/ISIN Growth;
ISIN Div Reinvestment;Net Asset Value;Date
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation

from app.providers.base import (
    PriceDTO,
    ProviderCapabilities,
    ProviderPayloadError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    open_provider_request,
    read_bounded_text,
)

AMFI_PROVIDER = "amfi"
AMFI_NAV_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"
AMFI_HISTORY_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx"
AMFI_USER_AGENT = "D-worth/0.1 (personal portfolio tracker)"


@dataclass(frozen=True)
class AmfiSchemeRow:
    """One parsed NAVAll scheme row with full plan/option metadata."""

    scheme_code: str
    isin_growth: str | None
    isin_reinvestment: str | None
    name: str
    plan: str | None
    option: str | None
    nav: Decimal
    nav_date: date


def _parse_amfi_date(value: str) -> date:
    return datetime.strptime(value, "%d-%b-%Y").date()


def _parse_nav(value: str) -> Decimal | None:
    if not value or value.upper() in ("N.A.", "NA", "-"):
        return None
    try:
        nav = Decimal(value)
    except InvalidOperation:
        return None
    return nav if nav >= Decimal("0") else None


def _normalize_isin(value: str | None) -> str | None:
    """AMFI uses '-' placeholders for absent ISINs; never store them as ISINs."""
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.upper() in ("-", "N.A.", "NA", ""):
        return None
    return cleaned


def parse_amfi_scheme_rows(text: str) -> list[AmfiSchemeRow]:
    """Parse NAVAll.txt content into Decimal-exact scheme rows.

    Handles both the current 8-field layout (with Plan/Option) and the legacy
    6-field layout. Section header lines and rows without a numeric scheme
    code or a valid non-negative NAV are skipped, never fabricated.
    """
    rows: list[AmfiSchemeRow] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or ";" not in line:
            continue
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 6 or not parts[0].isdigit():
            continue
        if len(parts) >= 8:
            (
                scheme_code,
                isin_growth,
                isin_reinv,
                name,
                plan,
                option,
                nav_str,
                date_str,
            ) = parts[:8]
        else:
            scheme_code, isin_growth, isin_reinv, name, nav_str, date_str = parts[:6]
            plan = option = None
        nav = _parse_nav(nav_str)
        if nav is None:
            continue
        try:
            nav_date = _parse_amfi_date(date_str)
        except ValueError:
            continue
        rows.append(
            AmfiSchemeRow(
                scheme_code=scheme_code,
                isin_growth=_normalize_isin(isin_growth),
                isin_reinvestment=_normalize_isin(isin_reinv),
                name=name,
                plan=plan,
                option=option,
                nav=nav,
                nav_date=nav_date,
            )
        )
    return rows


def parse_amfi_history_text(text: str) -> list[AmfiSchemeRow]:
    """Parse the AMFI historical NAV report (period window, all schemes).

    Layout: Scheme Code;Scheme Name;Plan;Option;ISIN Div Payout/ISIN Growth;
    ISIN Div Reinvestment;Net Asset Value;Date
    """
    rows: list[AmfiSchemeRow] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or ";" not in line:
            continue
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 8 or not parts[0].isdigit():
            continue
        scheme_code, name, plan, option, isin_growth, isin_reinv, nav_str, date_str = (
            parts[:8]
        )
        nav = _parse_nav(nav_str)
        if nav is None:
            continue
        try:
            nav_date = _parse_amfi_date(date_str)
        except ValueError:
            continue
        rows.append(
            AmfiSchemeRow(
                scheme_code=scheme_code,
                isin_growth=_normalize_isin(isin_growth),
                isin_reinvestment=_normalize_isin(isin_reinv),
                name=name,
                plan=plan or None,
                option=option or None,
                nav=nav,
                nav_date=nav_date,
            )
        )
    return rows


AMFI_CAPABILITIES = ProviderCapabilities(
    code=AMFI_PROVIDER,
    name="AMFI India Daily Mutual Fund NAV",
    markets=frozenset({"IN"}),
    feeds=frozenset({"nav"}),
    scopes=frozenset({"nav"}),
    freshness="eod",
    official=True,
    development_only=False,
)


def parse_amfi_nav_text(
    text: str,
    *,
    fetched_at: datetime | None = None,
    scheme_codes: set[str] | None = None,
) -> list[PriceDTO]:
    """Parse AMFI NAVAll.txt content into exact Decimal PriceDTO records."""
    fetched = fetched_at or datetime.now(timezone.utc)
    results: list[PriceDTO] = []
    for row in parse_amfi_scheme_rows(text):
        if scheme_codes is not None and row.scheme_code not in scheme_codes:
            continue
        # AMFI publishes daily EOD NAVs (represented as 18:00 UTC / 23:30 IST).
        as_of = datetime.combine(row.nav_date, time(18, 0), tzinfo=timezone.utc)
        results.append(
            PriceDTO(
                provider_code=AMFI_PROVIDER,
                instrument_symbol=row.scheme_code,
                price_kind="nav",
                value=row.nav,
                currency="INR",
                as_of=as_of,
                fetched_at=fetched,
                source=AMFI_PROVIDER,
                freshness="eod",
                provider_ref=(
                    f"{AMFI_PROVIDER}:nav:{row.scheme_code}:{row.nav_date.isoformat()}"
                ),
            )
        )
    return results


class AmfiNavAdapter:
    capabilities = AMFI_CAPABILITIES

    def __init__(self, *, timeout_seconds: float = 15.0) -> None:
        self._timeout = timeout_seconds

    def _get_text(self, url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": AMFI_USER_AGENT})
        try:
            with open_provider_request(req, timeout=self._timeout) as resp:
                body = read_bounded_text(resp, provider="AMFI NAV")
        except TimeoutError as exc:
            raise ProviderTimeoutError("AMFI NAV request timed out") from exc
        except urllib.error.URLError as exc:
            raise ProviderUnavailableError(
                "AMFI NAV endpoint is currently unavailable"
            ) from exc
        if not body.strip():
            raise ProviderPayloadError("AMFI NAV response was empty")
        return body

    def fetch_navs(self, scheme_codes: set[str] | None = None) -> Iterable[PriceDTO]:
        return parse_amfi_nav_text(
            self._get_text(AMFI_NAV_URL), scheme_codes=scheme_codes
        )

    def fetch_scheme_rows(self) -> list[AmfiSchemeRow]:
        """Full latest-NAV scheme catalog (for the MF instrument cache)."""
        return parse_amfi_scheme_rows(self._get_text(AMFI_NAV_URL))

    def fetch_nav_history(self, from_date: date, to_date: date) -> list[AmfiSchemeRow]:
        """Official historical NAV report for a bounded window.

        AMFI limits a single download to a 90-day period; callers must keep
        windows narrow (this adapter refuses wider windows rather than
        silently truncating).
        """
        if (to_date - from_date).days > 90:
            raise ProviderPayloadError(
                "AMFI historical NAV window exceeds the 90-day report limit"
            )
        query = urllib.parse.urlencode(
            {
                "tp": "1",
                "frmdt": from_date.strftime("%d-%b-%Y"),
                "todt": to_date.strftime("%d-%b-%Y"),
            }
        )
        body = self._get_text(f"{AMFI_HISTORY_URL}?{query}")
        return parse_amfi_history_text(body)
