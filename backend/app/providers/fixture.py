"""Deterministic, clearly non-real fixture adapters (development/test only).

These adapters never call an external service and never contain real market
prices or real provider identifiers. Every emitted value is labelled with
``source = fixture`` and an unmistakable fixture name/symbol.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.core.config import Settings
from app.providers.base import (
    AccountContext,
    FxRateDTO,
    InstrumentDTO,
    PositionSnapshotDTO,
    PriceDTO,
    ProviderCapabilities,
    ProviderItemError,
    TransactionDTO,
)

FIXTURE_PROVIDER = "fixture"
FIXTURE_SOURCE = "fixture"
FIXTURE_DATE = date(2026, 12, 29)
FIXTURE_AS_OF = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)  # 15:30 IST EOD
FIXTURE_FETCHED_AT = datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)

FIXTURE_CAPABILITIES = ProviderCapabilities(
    code=FIXTURE_PROVIDER,
    name="Fixture adapter (development/test only)",
    markets=frozenset({"IN", "US"}),
    feeds=frozenset({"ledger", "snapshot"}),
    freshness="eod",
    official=False,
    development_only=True,
)

FIXTURE_INSTRUMENTS: tuple[InstrumentDTO, ...] = (
    InstrumentDTO(
        provider_code=FIXTURE_PROVIDER,
        external_symbol="FIXTURE:INEQ:ALPHA",
        asset_class="indian_equity",
        name="Fixture Indian Equity Alpha (not real)",
        currency="INR",
        isin="INE00FIX0001",
        exchange="NSE",
        ticker="FIXALPHA",
        metadata={"fixture": "true"},
    ),
    InstrumentDTO(
        provider_code=FIXTURE_PROVIDER,
        external_symbol="FIXTURE:USEQ:BETA",
        asset_class="us_equity",
        name="Fixture US Equity Beta (not real)",
        currency="USD",
        isin=None,
        exchange="NASDAQ",
        ticker="FIXBETA",
        metadata={"fixture": "true"},
    ),
    InstrumentDTO(
        provider_code=FIXTURE_PROVIDER,
        external_symbol="FIXTURE:MF:GROWTH",
        asset_class="indian_mutual_fund",
        name="Fixture Mutual Fund Growth (not real)",
        currency="INR",
        metadata={"fixture": "true"},
    ),
    InstrumentDTO(
        provider_code=FIXTURE_PROVIDER,
        external_symbol="FIXTURE:ETF:GOLD",
        asset_class="gold_etf",
        name="Fixture Gold ETF (not real)",
        currency="INR",
        isin="INE00FIX0002",
        exchange="NSE",
        ticker="FIXGOLD",
        metadata={"fixture": "true"},
    ),
    InstrumentDTO(
        provider_code=FIXTURE_PROVIDER,
        external_symbol="FIXTURE:SGB:2030",
        asset_class="sgb",
        name="Fixture Sovereign Gold Bond 2030 (not real)",
        currency="INR",
        isin="INE00FIX0003",
        exchange="NSE",
        ticker="FIXSGB",
        metadata={"fixture": "true"},
    ),
    InstrumentDTO(
        provider_code=FIXTURE_PROVIDER,
        external_symbol="FIXTURE:ETF:US",
        asset_class="etf",
        name="Fixture US ETF (not real)",
        currency="USD",
        exchange="NYSEARCA",
        ticker="FIXUSETF",
        metadata={"fixture": "true"},
    ),
)

_EOD_PRICES = {
    "FIXTURE:INEQ:ALPHA": Decimal("1342.500000"),
    "FIXTURE:USEQ:BETA": Decimal("162.400000"),
    "FIXTURE:ETF:GOLD": Decimal("72.150000"),
    "FIXTURE:SGB:2030": Decimal("9850.000000"),
    "FIXTURE:ETF:US": Decimal("210.750000"),
}
_NAVS = {"FIXTURE:MF:GROWTH": Decimal("45.678900")}
_CURRENCIES = {
    "FIXTURE:INEQ:ALPHA": "INR",
    "FIXTURE:USEQ:BETA": "USD",
    "FIXTURE:MF:GROWTH": "INR",
    "FIXTURE:ETF:GOLD": "INR",
    "FIXTURE:SGB:2030": "INR",
    "FIXTURE:ETF:US": "USD",
}
_FX_RATE_USD_INR = Decimal("88.2500000000")


class _FixtureIterator:
    """Iterator that can surface a per-item failure without terminating the feed."""

    def __init__(self, items: list[tuple[str, object | None]]) -> None:
        self._items = items
        self._index = 0

    def __iter__(self) -> "_FixtureIterator":
        return self

    def __next__(self):
        if self._index >= len(self._items):
            raise StopIteration
        external_id, dto = self._items[self._index]
        self._index += 1
        if dto is None:
            raise ProviderItemError(
                "Injected fixture item failure", external_id=external_id
            )
        return dto


class FixtureAdapter:
    """Implements PortfolioSourceProvider, MarketDataProvider, NavProvider, FxRateProvider."""

    capabilities = FIXTURE_CAPABILITIES

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _item(self, external_id: str, dto: object) -> tuple[str, object | None]:
        """Return (external_id, dto) or (external_id, None) when failure is injected."""
        if self._settings.fixture_fail_external_id == external_id:
            return external_id, None
        return external_id, dto

    # -- portfolio source -----------------------------------------------------

    def fetch_accounts(self) -> Iterable[AccountContext]:
        return iter(())

    def fetch_instruments(self) -> Iterable[InstrumentDTO]:
        return iter(FIXTURE_INSTRUMENTS)

    def _ledger_symbols(self, account: AccountContext) -> list[str]:
        if account.account_type == "indian_broker":
            return ["FIXTURE:INEQ:ALPHA", "FIXTURE:ETF:GOLD"]
        if account.account_type == "us_broker":
            return ["FIXTURE:USEQ:BETA", "FIXTURE:ETF:US"]
        if account.account_type == "other":
            return ["FIXTURE:SGB:2030"]
        return []

    def fetch_transactions(self, accounts: Iterable[AccountContext]) -> Iterable[TransactionDTO]:
        items: list[tuple[str, object | None]] = []
        for account in sorted(accounts, key=lambda a: str(a.account_id)):
            # Snapshot-feed account types do not emit ledger transactions.
            if account.account_type == "mutual_fund_folio":
                continue
            if account.account_type not in ("indian_broker", "us_broker", "other"):
                continue
            ref = account.external_account_ref
            if account.account_type == "indian_broker":
                rows = [
                    ("1", "FIXTURE:INEQ:ALPHA", "buy", date(2026, 11, 10), Decimal("10"),
                     Decimal("1200.000000"), Decimal("12000.0000"), Decimal("15.0000"),
                     Decimal("0.0000"), Decimal("-12015.0000"), "INR"),
                    ("2", "FIXTURE:INEQ:ALPHA", "buy", date(2026, 12, 1), Decimal("5"),
                     Decimal("1260.000000"), Decimal("6300.0000"), Decimal("10.0000"),
                     Decimal("0.0000"), Decimal("-6310.0000"), "INR"),
                    ("3", "FIXTURE:INEQ:ALPHA", "sell", date(2026, 12, 20), Decimal("3"),
                     Decimal("1300.000000"), Decimal("3900.0000"), Decimal("8.0000"),
                     Decimal("5.0000"), Decimal("3887.0000"), "INR"),
                    ("4", "FIXTURE:ETF:GOLD", "buy", date(2026, 12, 5), Decimal("20"),
                     Decimal("68.000000"), Decimal("1360.0000"), Decimal("4.0000"),
                     Decimal("0.0000"), Decimal("-1364.0000"), "INR"),
                ]
            elif account.account_type == "us_broker":
                rows = [
                    ("1", "FIXTURE:USEQ:BETA", "buy", date(2026, 11, 15), Decimal("8"),
                     Decimal("150.250000"), Decimal("1202.0000"), Decimal("1.0000"),
                     Decimal("0.0000"), Decimal("-1203.0000"), "USD"),
                    ("2", "FIXTURE:ETF:US", "buy", date(2026, 12, 1), Decimal("4"),
                     Decimal("205.000000"), Decimal("820.0000"), Decimal("1.0000"),
                     Decimal("0.0000"), Decimal("-821.0000"), "USD"),
                ]
            else:  # other automatic account
                rows = [
                    ("1", "FIXTURE:SGB:2030", "buy", date(2026, 11, 20), Decimal("2"),
                     Decimal("9700.000000"), Decimal("19400.0000"), Decimal("20.0000"),
                     Decimal("0.0000"), Decimal("-19420.0000"), "INR"),
                ]
            for (seq, symbol, ttype, trade_date, qty, price, gross, fees, taxes,
                 net, currency) in rows:
                external_id = f"fixture:{FIXTURE_PROVIDER}:{ref}:txn:{seq}"
                if symbol not in self._ledger_symbols(account):
                    continue
                items.append(
                    self._item(
                        external_id,
                        TransactionDTO(
                            provider_code=FIXTURE_PROVIDER,
                            account_id=account.account_id,
                            user_id=account.user_id,
                            external_id=external_id,
                            instrument_symbol=symbol,
                            transaction_type=ttype,
                            trade_date=trade_date,
                            quantity=qty,
                            unit_price=price,
                            gross_amount=gross,
                            fees_amount=fees,
                            taxes_amount=taxes,
                            net_amount=net,
                            currency=currency,
                            settlement_date=trade_date + timedelta(days=2),
                        ),
                    )
                )
        return _FixtureIterator(items)

    def fetch_position_snapshots(
        self, accounts: Iterable[AccountContext]
    ) -> Iterable[PositionSnapshotDTO]:
        items: list[tuple[str, object | None]] = []
        for account in sorted(accounts, key=lambda a: str(a.account_id)):
            # Only mutual fund folios use the snapshot feed in Phase 1 fixtures.
            if account.account_type != "mutual_fund_folio":
                continue
            external_id = f"fixture:{FIXTURE_PROVIDER}:{account.external_account_ref}:snapshot:1"
            items.append(
                self._item(
                    external_id,
                    PositionSnapshotDTO(
                        provider_code=FIXTURE_PROVIDER,
                        account_id=account.account_id,
                        user_id=account.user_id,
                        external_id=external_id,
                        instrument_symbol="FIXTURE:MF:GROWTH",
                        as_of=FIXTURE_AS_OF,
                        quantity=Decimal("100.50000000"),
                        reported_cost_basis=Decimal("4000.0000"),
                        cost_basis_currency="INR",
                        market_value=Decimal("4590.7295"),
                        currency="INR",
                        fetched_at=FIXTURE_FETCHED_AT,
                    ),
                )
            )
        return _FixtureIterator(items)

    # -- market data ----------------------------------------------------------

    def _price_dto(self, symbol: str, kind: str, value: Decimal) -> PriceDTO:
        return PriceDTO(
            provider_code=FIXTURE_PROVIDER,
            instrument_symbol=symbol,
            price_kind=kind,
            value=value,
            currency=_CURRENCIES[symbol],
            as_of=FIXTURE_AS_OF,
            fetched_at=FIXTURE_FETCHED_AT,
            source=FIXTURE_SOURCE,
            freshness="eod",
            provider_ref=f"{FIXTURE_PROVIDER}:{kind}:{symbol}:{FIXTURE_DATE.isoformat()}",
        )

    def fetch_eod_prices(self) -> Iterable[PriceDTO]:
        items: list[tuple[str, object | None]] = []
        for symbol in sorted(_EOD_PRICES):
            external_id = f"fixture:{FIXTURE_PROVIDER}:price:eod:{symbol}"
            items.append(self._item(external_id, self._price_dto(symbol, "eod_close", _EOD_PRICES[symbol])))
        return _FixtureIterator(items)

    def fetch_navs(self) -> Iterable[PriceDTO]:
        items: list[tuple[str, object | None]] = []
        for symbol in sorted(_NAVS):
            external_id = f"fixture:{FIXTURE_PROVIDER}:price:nav:{symbol}"
            items.append(self._item(external_id, self._price_dto(symbol, "nav", _NAVS[symbol])))
        return _FixtureIterator(items)

    def fetch_rates(self) -> Iterable[FxRateDTO]:
        external_id = f"fixture:{FIXTURE_PROVIDER}:fx:USD:INR"
        dto = FxRateDTO(
            provider_code=FIXTURE_PROVIDER,
            base_currency="USD",
            quote_currency="INR",
            rate=_FX_RATE_USD_INR,
            as_of=FIXTURE_DATE,
            fetched_at=FIXTURE_FETCHED_AT,
            source=FIXTURE_SOURCE,
            freshness="eod",
            provider_ref=f"{FIXTURE_PROVIDER}:fx:USD:INR:{FIXTURE_DATE.isoformat()}",
        )
        return _FixtureIterator([self._item(external_id, dto)])
