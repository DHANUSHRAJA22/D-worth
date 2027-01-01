"""Holdings derivation and basic valuation with full provenance (T8).

Phase 1 rules:
- Ledger accounts: holdings are derived from posted transactions with
  ``trade_date <= valuation_date``.
- Snapshot accounts: holdings come from the latest snapshot per instrument
  with ``as_of <= end of valuation date``.
- Mixed ledger + snapshot accounts are flagged and skipped (O-07 working
  assumption).
- Manual accounts use the latest active manual valuation
  (``valuation_date <= valuation date``).
- Price/NAV selection: latest record with ``as_of <= end of valuation date``.
- FX (O-05 Phase 1 provisional): latest stored direct rate to INR with rate
  date ``<= valuation date``; missing rate yields an explicit
  ``unconvertible`` state.
- Missing price yields an explicit ``unpriced`` state, never zero.
- Stale values (O-20, D-019): never relabelled; shown with ``is_stale`` and a
  warning; included in the total with visible stale warnings. The staleness
  threshold is ``stale_after_days`` (default 7 days; calendar days between the
  price/FX effective date and the valuation date).
- The total sums full-precision INR values and is rounded once (ROUND_HALF_UP)
  at the presentation boundary.
- ``total_return_inr`` aggregates full-precision unrealized P&L + realized P&L
  + dividends and is quantized once (ROUND_HALF_UP, money class) at the
  presentation boundary. It is a point-in-time return amount only; percentage
  return conventions remain OPEN (O-17), so no ``total_return_pct`` is exposed.
  Manual-account values never contribute (same exclusion as invested/P&L).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.decimals import PrecisionError, quantize_for_storage, quantize_half_up
from app.core.errors import AppError
from app.models.identity import User
from app.models.ledger import PositionSnapshot, Transaction
from app.models.market import FxRate, ManualValuation, Price
from app.models.portfolio import Account, Instrument, Portfolio
from app.schemas.valuation import (
    AccountBreakdownOut,
    AssetClassBreakdownOut,
    FxProvenanceOut,
    PositionValuationOut,
    PriceProvenanceOut,
    UnconvertedReturnOut,
    ValuationHistoryOut,
    ValuationHistoryPointOut,
    ValuationOut,
)
from app.services.cost_basis import FifoSummary, LedgerEvent, compute_fifo_summary

INFLOW_TYPES = ("buy", "transfer_in", "bonus")
OUTFLOW_TYPES = ("sell", "transfer_out")


def _latest_price(
    db: Session, instrument_id: uuid.UUID, cutoff: datetime
) -> Price | None:
    return db.scalar(
        select(Price)
        .where(Price.instrument_id == instrument_id, Price.as_of <= cutoff)
        .order_by(Price.as_of.desc(), Price.fetched_at.desc(), Price.created_at.desc())
        .limit(1)
    )


def _latest_fx(
    db: Session, base_currency: str, quote_currency: str, valuation_date: date
) -> FxRate | None:
    return db.scalar(
        select(FxRate)
        .where(
            FxRate.base_currency == base_currency,
            FxRate.quote_currency == quote_currency,
            FxRate.as_of <= valuation_date,
        )
        .order_by(
            FxRate.as_of.desc(), FxRate.fetched_at.desc(), FxRate.created_at.desc()
        )
        .limit(1)
    )


def _price_provenance(price: Price) -> PriceProvenanceOut:
    return PriceProvenanceOut(
        value=price.value,
        price_kind=price.price_kind,
        source=price.source,
        as_of=price.as_of,
        fetched_at=price.fetched_at,
        freshness=price.freshness,
    )


def _fx_provenance(fx: FxRate) -> FxProvenanceOut:
    return FxProvenanceOut(
        source=fx.source,
        rate=fx.rate,
        as_of=fx.as_of,
        freshness=fx.freshness,
        base_currency=fx.base_currency,
        quote_currency=fx.quote_currency,
    )


def _money_out(value: Decimal) -> Decimal:
    return quantize_half_up(value, "money")


def _is_stale_calendar(
    effective: date | datetime, valuation_date: date, threshold_days: int
) -> bool:
    """Check if a price/effective date is stale compared to valuation date.

    Handles both date and datetime inputs for effective date.
    """
    if isinstance(effective, datetime):
        effective = effective.date()
    return (valuation_date - effective).days > threshold_days


@dataclass
class _EffectiveLedger:
    trades: list[Transaction] = field(default_factory=list)
    last_actions: dict[uuid.UUID, date] = field(default_factory=dict)
    unknown_action_dates: set[uuid.UUID] = field(default_factory=set)


def _effective_ledger(db: Session, user_id: uuid.UUID, account_id: uuid.UUID, day: date) -> _EffectiveLedger:
    """Select each active trade version in the share units effective on day."""
    rows = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.account_id == account_id,
            Transaction.status.in_(("posted", "superseded")),
        )
    ).all()
    by_id = {row.id: row for row in rows}
    selected = []
    ledger = _EffectiveLedger()
    for leaf in rows:
        if leaf.status != "posted":
            continue
        chosen = cursor = leaf
        while cursor.supersedes_transaction_id is not None:
            parent = by_id.get(cursor.supersedes_transaction_id)
            if parent is None:
                break
            if cursor.corporate_action_type and cursor.instrument_id is not None:
                ex_date = cursor.corporate_action_ex_date
                if ex_date is None and cursor.trade_date <= day:
                    ledger.unknown_action_dates.add(cursor.instrument_id)
                elif ex_date is not None:
                    if ex_date > day:
                        chosen = parent
                    else:
                        previous = ledger.last_actions.get(cursor.instrument_id)
                        if previous is None or previous < ex_date:
                            ledger.last_actions[cursor.instrument_id] = ex_date
            cursor = parent
        if chosen.trade_date <= day:
            # Preserve original order among same-day buys when replacing a lot.
            selected.append((chosen.trade_date, cursor.created_at, cursor.id, chosen))
    ledger.trades = [
        row for _, _, _, row in sorted(selected, key=lambda item: item[:3])
        if row.instrument_id not in ledger.unknown_action_dates
    ]
    return ledger


class _Valuer:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        user: User,
        valuation_date: date,
    ) -> None:
        self.db = db
        self.settings = settings
        self.user = user
        self.valuation_date = valuation_date
        self.cutoff = datetime.combine(valuation_date, time.max, tzinfo=timezone.utc)
        self.reporting_currency = settings.reporting_currency.upper()
        self.stale_days = settings.stale_after_days

    # -- conversion -----------------------------------------------------------

    def _convert_to_reporting(
        self, native_value: Decimal, currency: str
    ) -> tuple[Decimal | None, FxRate | None, str | None]:
        if currency == self.reporting_currency:
            return native_value, None, None
        fx = _latest_fx(self.db, currency, self.reporting_currency, self.valuation_date)
        if fx is None:
            return (
                None,
                None,
                (
                    f"No {currency}/{self.reporting_currency} FX rate available on or before "
                    f"{self.valuation_date.isoformat()}"
                ),
            )
        return native_value * fx.rate, fx, None

    def _fx_warning(self, fx: FxRate) -> str | None:
        if _is_stale_calendar(fx.as_of, self.valuation_date, self.stale_days):
            return (
                f"FX rate is stale: {fx.base_currency}/{fx.quote_currency} from "
                f"{fx.as_of.isoformat()}"
            )
        return None

    # -- manual account -------------------------------------------------------

    def _value_manual_account(self, account: Account) -> list[PositionValuationOut]:
        valuation = self.db.scalar(
            select(ManualValuation)
            .where(
                ManualValuation.user_id == self.user.id,
                ManualValuation.account_id == account.id,
                ManualValuation.status == "active",
                ManualValuation.valuation_date <= self.valuation_date,
            )
            .order_by(
                ManualValuation.valuation_date.desc(), ManualValuation.created_at.desc()
            )
            .limit(1)
        )
        if valuation is None:
            return []
        instrument = (
            self.db.get(Instrument, valuation.instrument_id)
            if valuation.instrument_id is not None
            else None
        )
        native_value = valuation.value_amount
        value_inr_full, fx, fx_error = self._convert_to_reporting(
            native_value, valuation.currency
        )
        warnings: list[str] = []
        is_stale = False
        status = "priced"
        if value_inr_full is None:
            status = "unconvertible"
            if fx_error:
                warnings.append(fx_error)
        elif fx is not None:
            fx_warning = self._fx_warning(fx)
            if fx_warning:
                is_stale = True
                warnings.append(fx_warning)
        return [
            PositionValuationOut(
                account_id=account.id,
                account_label=account.label,
                account_type=account.account_type,
                entry_mode=account.entry_mode,
                holding_source="manual",
                holding_as_of=valuation.valuation_date,
                instrument_id=valuation.instrument_id,
                instrument_name=instrument.name if instrument else None,
                asset_class=instrument.asset_class if instrument else None,
                quantity=valuation.quantity,
                quantity_unit=valuation.quantity_unit,
                currency=valuation.currency,
                native_value=_money_out(native_value),
                value_inr=_money_out(value_inr_full)
                if value_inr_full is not None
                else None,
                status=status,
                is_manual=True,
                is_stale=is_stale,
                manual_valuation_id=valuation.id,
                manual_valuation_date=valuation.valuation_date,
                price=None,
                fx=_fx_provenance(fx) if fx is not None else None,
                warning="; ".join(warnings) if warnings else None,
            )
        ]

    # -- automatic account ----------------------------------------------------

    def _holdings_for_account(
        self, account: Account, ledger: _EffectiveLedger
    ) -> tuple[list[tuple[uuid.UUID, Decimal, str, date]], bool]:
        transactions = ledger.trades
        snapshots = list(
            self.db.scalars(
                select(PositionSnapshot)
                .where(
                    PositionSnapshot.user_id == self.user.id,
                    PositionSnapshot.account_id == account.id,
                    PositionSnapshot.as_of <= self.cutoff,
                )
                .order_by(
                    PositionSnapshot.as_of.desc(), PositionSnapshot.fetched_at.desc()
                )
            ).all()
        )
        if (transactions or ledger.unknown_action_dates) and snapshots:
            return [], True

        if transactions:
            quantities: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0"))
            latest_trade_date: dict[uuid.UUID, date] = {}
            for txn in transactions:
                if txn.instrument_id is None:
                    continue
                qty = txn.quantity if txn.quantity is not None else Decimal("0")
                if txn.transaction_type in INFLOW_TYPES:
                    quantities[txn.instrument_id] += qty
                elif txn.transaction_type in OUTFLOW_TYPES:
                    quantities[txn.instrument_id] -= qty
                else:
                    continue
                prev = latest_trade_date.get(txn.instrument_id)
                if prev is None or txn.trade_date > prev:
                    latest_trade_date[txn.instrument_id] = txn.trade_date
            return [
                (
                    instrument_id,
                    qty,
                    "ledger",
                    latest_trade_date.get(instrument_id) or self.valuation_date,
                )
                for instrument_id, qty in quantities.items()
                if qty > 0
            ], False

        if snapshots:
            latest_by_instrument: dict[uuid.UUID, PositionSnapshot] = {}
            for snap in snapshots:
                if snap.instrument_id in latest_by_instrument:
                    continue
                latest_by_instrument[snap.instrument_id] = snap
            return [
                (snap.instrument_id, snap.quantity, "snapshot", snap.as_of.date())
                for snap in latest_by_instrument.values()
                if snap.quantity > 0
            ], False

        return [], False

    def _value_automatic_account(
        self, account: Account, ledger: _EffectiveLedger
    ) -> tuple[list[PositionValuationOut], bool]:
        holdings, mixed = self._holdings_for_account(account, ledger)
        if mixed:
            return [], True
        positions: list[PositionValuationOut] = []
        for instrument_id, quantity, source, source_date in holdings:
            positions.append(
                self._value_holding(
                    account, instrument_id, quantity, source, source_date,
                    ledger.last_actions.get(instrument_id),
                )
            )
        return positions, False

    def _value_holding(
        self,
        account: Account,
        instrument_id: uuid.UUID,
        quantity: Decimal,
        source: str,
        source_date: date,
        action_date: date | None,
    ) -> PositionValuationOut:
        instrument = self.db.get(Instrument, instrument_id)
        currency = instrument.currency if instrument is not None else account.currency
        asset_class = instrument.asset_class if instrument is not None else None
        instrument_name = instrument.name if instrument is not None else None

        price = _latest_price(self.db, instrument_id, self.cutoff)
        price_predates_action = price is not None and action_date is not None and price.as_of.date() < action_date
        if price is None or instrument is None or price_predates_action:
            return PositionValuationOut(
                account_id=account.id,
                account_label=account.label,
                account_type=account.account_type,
                entry_mode=account.entry_mode,
                holding_source=source,
                holding_as_of=source_date,
                instrument_id=instrument_id,
                instrument_name=instrument_name,
                asset_class=asset_class,
                quantity=quantity,
                quantity_unit=None,
                currency=currency,
                native_value=None,
                value_inr=None,
                status="unpriced",
                is_manual=False,
                is_stale=False,
                price=None,
                fx=None,
                warning=(
                    f"No price in the share units effective on {action_date} for {instrument_name or instrument_id}"
                    if price_predates_action else
                    f"No price available for {instrument_name or instrument_id} on or before "
                    f"{self.valuation_date.isoformat()}"
                ),
            )
        if price.currency != currency:
            return PositionValuationOut(
                account_id=account.id,
                account_label=account.label,
                account_type=account.account_type,
                entry_mode=account.entry_mode,
                holding_source=source,
                holding_as_of=source_date,
                instrument_id=instrument_id,
                instrument_name=instrument_name,
                asset_class=asset_class,
                quantity=quantity,
                quantity_unit=None,
                currency=currency,
                native_value=None,
                value_inr=None,
                status="unpriced",
                is_manual=False,
                is_stale=False,
                price=_price_provenance(price),
                fx=None,
                warning=(
                    f"Price currency {price.currency} does not match instrument currency "
                    f"{currency}"
                ),
            )

        native_full = quantity * price.value
        value_inr_full, fx, fx_error = self._convert_to_reporting(native_full, currency)

        warnings: list[str] = []
        is_stale = False
        if _is_stale_calendar(price.as_of, self.valuation_date, self.stale_days):
            is_stale = True
            warnings.append(
                f"Price is stale: {price.source} {price.price_kind} as of "
                f"{price.as_of.isoformat()}"
            )
        if fx is not None:
            fx_warning = self._fx_warning(fx)
            if fx_warning:
                is_stale = True
                warnings.append(fx_warning)
        if fx_error:
            warnings.append(fx_error)

        status = "priced" if value_inr_full is not None else "unconvertible"
        return PositionValuationOut(
            account_id=account.id,
            account_label=account.label,
            account_type=account.account_type,
            entry_mode=account.entry_mode,
            holding_source=source,
            holding_as_of=source_date,
            instrument_id=instrument_id,
            instrument_name=instrument_name,
            asset_class=asset_class,
            quantity=quantity,
            quantity_unit=None,
            currency=currency,
            native_value=_money_out(native_full),
            value_inr=_money_out(value_inr_full)
            if value_inr_full is not None
            else None,
            status=status,
            is_manual=False,
            is_stale=is_stale,
            price=_price_provenance(price),
            fx=_fx_provenance(fx) if fx is not None else None,
            warning="; ".join(warnings) if warnings else None,
        )

    # -- top level ------------------------------------------------------------
    # Aggregation lives in compute_valuation below so it can use a single
    # consistent full-precision pass over every position.


def _pct_out(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    if denominator <= Decimal("0"):
        return None
    return quantize_half_up((numerator / denominator) * Decimal("100"), "money")


def _price_out(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return quantize_half_up(value, "price")


def _fifo_map_for_account(
    transactions: list[Transaction], valuation_date: date
) -> tuple[dict[uuid.UUID, FifoSummary], dict[uuid.UUID, bool], dict[uuid.UUID, date]]:
    events_by_inst: dict[uuid.UUID, list[LedgerEvent]] = defaultdict(list)
    user_entered_by_inst: dict[uuid.UUID, bool] = defaultdict(bool)
    latest_date_by_inst: dict[uuid.UUID, date] = {}
    for txn in transactions:
        if txn.instrument_id is None:
            continue
        events_by_inst[txn.instrument_id].append(
            LedgerEvent(
                trade_date=txn.trade_date,
                transaction_type=txn.transaction_type,
                quantity=txn.quantity if txn.quantity is not None else Decimal("0"),
                unit_price=txn.unit_price
                if txn.unit_price is not None
                else Decimal("0"),
                fees_amount=txn.fees_amount,
                taxes_amount=txn.taxes_amount,
                gross_amount=txn.gross_amount,
            )
        )
        if txn.provider_code is None:
            user_entered_by_inst[txn.instrument_id] = True
        prev = latest_date_by_inst.get(txn.instrument_id)
        if prev is None or txn.trade_date > prev:
            latest_date_by_inst[txn.instrument_id] = txn.trade_date
    summaries = {
        inst_id: compute_fifo_summary(evts, as_of=valuation_date)
        for inst_id, evts in events_by_inst.items()
    }
    return summaries, user_entered_by_inst, latest_date_by_inst


def compute_valuation(
    db: Session,
    settings: Settings,
    user: User,
    *,
    valuation_date: date | None = None,
    portfolio_id: uuid.UUID | None = None,
) -> ValuationOut:
    valuation_date = valuation_date or datetime.now(timezone.utc).date()
    if portfolio_id is not None:
        portfolio = db.scalar(
            select(Portfolio).where(
                Portfolio.id == portfolio_id, Portfolio.user_id == user.id
            )
        )
        if portfolio is None:
            raise AppError(404, "not_found", "Portfolio not found")

    stmt = select(Account).where(
        Account.user_id == user.id, Account.is_active.is_(True)
    )
    if portfolio_id is not None:
        stmt = stmt.where(Account.portfolio_id == portfolio_id)
    accounts = list(db.scalars(stmt.order_by(Account.created_at, Account.id)).all())

    valuer = _Valuer(db, settings, user, valuation_date)
    positions: list[PositionValuationOut] = []
    top_warnings: list[str] = []
    mixed_feed_count = 0
    unknown_history = False
    return_is_partial = False
    unconverted_returns: list[UnconvertedReturnOut] = []

    invested_full = Decimal("0")
    unrealized_pnl_full = Decimal("0")
    realized_pnl_full = Decimal("0")
    dividends_full = Decimal("0")

    for account in accounts:
        if account.entry_mode == "manual":
            positions.extend(valuer._value_manual_account(account))
        else:
            ledger = _effective_ledger(db, user.id, account.id, valuation_date)
            for instrument_id in sorted(ledger.unknown_action_dates):
                unknown_history = True
                top_warnings.append(
                    f"{account.label}: excluded instrument {instrument_id} because "
                    "its legacy corporate action has no recorded effective date"
                )
            account_positions, mixed = valuer._value_automatic_account(account, ledger)
            if mixed:
                mixed_feed_count += 1
                top_warnings.append(
                    f"Account '{account.label}' has both ledger and snapshot feeds; "
                    "mixed-feed valuation is not supported in Phase 1"
                )
            else:
                fifo_map, user_entered_map, _ = _fifo_map_for_account(
                    ledger.trades, valuation_date
                )
                positions_by_id = {pos.instrument_id: pos for pos in account_positions}
                for pos in account_positions:
                    inst = db.get(Instrument, pos.instrument_id)
                    pos.symbol = inst.ticker if inst else None
                for inst_id, fifo in fifo_map.items():
                    pos = positions_by_id.get(inst_id)
                    if pos is not None:
                        pos.is_user_entered = user_entered_map.get(inst_id, False)
                        pos.average_buy_price = _price_out(fifo.average_buy_price)
                        currency = pos.currency
                        if pos.status != "priced":
                            return_is_partial = True
                    else:
                        if not fifo.realized_pnl_native and not fifo.dividends_native:
                            continue
                        inst = db.get(Instrument, inst_id)
                        currency = inst.currency if inst is not None else account.currency
                    rate = Decimal("1")
                    if currency != valuer.reporting_currency:
                        fx = pos.fx if pos is not None else None
                        if fx is None:
                            fx = _latest_fx(db, currency, valuer.reporting_currency, valuation_date)
                        if fx is None:
                            if fifo.realized_pnl_native or fifo.dividends_native:
                                unconverted_returns.append(UnconvertedReturnOut(
                                    account_id=account.id,
                                    instrument_id=inst_id,
                                    currency=currency,
                                    realized_pnl_native=_money_out(fifo.realized_pnl_native),
                                    dividends_native=_money_out(fifo.dividends_native),
                                ))
                                top_warnings.append(
                                    f"{account.label}: returns for {inst_id} have no "
                                    f"{currency}/{valuer.reporting_currency} FX rate as of {valuation_date}"
                                )
                            return_is_partial = True
                            continue
                        rate = fx.rate
                        if pos is None and _is_stale_calendar(fx.as_of, valuation_date, valuer.stale_days):
                            top_warnings.append(
                                f"{account.label}: returns for {inst_id} use stale "
                                f"{currency}/{valuer.reporting_currency} FX from {fx.source} as of {fx.as_of}"
                            )
                    realized = fifo.realized_pnl_native * rate
                    dividends = fifo.dividends_native * rate
                    realized_pnl_full += realized
                    dividends_full += dividends
                    if pos is not None:
                        cost = fifo.cost_basis_native * rate
                        pos.cost_basis_inr = _money_out(cost)
                        pos.realized_pnl_inr = _money_out(realized)
                        pos.dividends_inr = _money_out(dividends)
                        if pos.status == "priced" and pos.price is not None and pos.quantity is not None:
                            unrealized = pos.quantity * pos.price.value * rate - cost
                            invested_full += cost
                            unrealized_pnl_full += unrealized
                            pos.unrealized_pnl_inr = _money_out(unrealized)
                            pos.unrealized_pnl_pct = _pct_out(unrealized, cost)
                positions.extend(account_positions)

    # Aggregate return components stay at full precision until a single
    # ROUND_HALF_UP quantization at the presentation boundary (D-017). Manual
    # accounts never contribute to these accumulators (exclusion preserved).
    total_return_full = unrealized_pnl_full + realized_pnl_full + dividends_full

    # Sum full-precision INR values, then round once at the presentation boundary.
    total_full = Decimal("0")
    stale_count = 0
    unpriced_count = 0
    unconvertible_count = 0

    asset_buckets: dict[str, dict[str, object]] = {}
    account_buckets: dict[uuid.UUID, dict[str, object]] = {}

    def _new_bucket(**meta: object) -> dict[str, object]:
        return {
            **meta,
            "total_full": Decimal("0"),
            "position_count": 0,
            "manual_count": 0,
            "stale_count": 0,
            "unpriced_count": 0,
            "unconvertible_count": 0,
        }

    for position in positions:
        asset_key = position.asset_class or position.account_type
        asset_bucket = asset_buckets.get(asset_key)
        if asset_bucket is None:
            asset_bucket = _new_bucket(asset_class=asset_key)
            asset_buckets[asset_key] = asset_bucket

        account_bucket = account_buckets.get(position.account_id)
        if account_bucket is None:
            account_bucket = _new_bucket(
                account_id=position.account_id,
                account_label=position.account_label,
                account_type=position.account_type,
                entry_mode=position.entry_mode,
            )
            account_buckets[position.account_id] = account_bucket

        asset_bucket["position_count"] = int(asset_bucket["position_count"]) + 1  # type: ignore[arg-type]
        account_bucket["position_count"] = int(account_bucket["position_count"]) + 1  # type: ignore[arg-type]
        if position.is_manual:
            asset_bucket["manual_count"] = int(asset_bucket["manual_count"]) + 1  # type: ignore[arg-type]
            account_bucket["manual_count"] = int(account_bucket["manual_count"]) + 1  # type: ignore[arg-type]

        if position.status == "priced":
            # Recompute full precision from provenance to avoid rounded position values.
            if position.is_manual:
                native_full = (
                    position.native_value
                    if position.native_value is not None
                    else Decimal("0")
                )
                position_inr_full = (
                    native_full * position.fx.rate
                    if position.fx is not None
                    else native_full
                )
            else:
                qty = (
                    position.quantity if position.quantity is not None else Decimal("0")
                )
                price_val = (
                    position.price.value if position.price is not None else Decimal("0")
                )
                native_full = qty * price_val
                position_inr_full = (
                    native_full * position.fx.rate
                    if position.fx is not None
                    else native_full
                )
            total_full += position_inr_full
            asset_bucket["total_full"] = asset_bucket["total_full"] + position_inr_full  # type: ignore[operator]
            account_bucket["total_full"] = (
                account_bucket["total_full"] + position_inr_full
            )  # type: ignore[operator]
        elif position.status == "unpriced":
            unpriced_count += 1
            asset_bucket["unpriced_count"] = int(asset_bucket["unpriced_count"]) + 1  # type: ignore[arg-type]
            account_bucket["unpriced_count"] = int(account_bucket["unpriced_count"]) + 1  # type: ignore[arg-type]
        elif position.status == "unconvertible":
            unconvertible_count += 1
            asset_bucket["unconvertible_count"] = (
                int(asset_bucket["unconvertible_count"]) + 1
            )  # type: ignore[arg-type]
            account_bucket["unconvertible_count"] = (
                int(account_bucket["unconvertible_count"]) + 1
            )  # type: ignore[arg-type]
        if position.is_stale:
            stale_count += 1
            asset_bucket["stale_count"] = int(asset_bucket["stale_count"]) + 1  # type: ignore[arg-type]
            account_bucket["stale_count"] = int(account_bucket["stale_count"]) + 1  # type: ignore[arg-type]
        if position.warning:
            top_warnings.append(f"{position.account_label}: {position.warning}")

    try:
        total_inr = quantize_for_storage(total_full, "money", field="total_inr")
        invested_inr = quantize_for_storage(
            invested_full, "money", field="invested_inr"
        )
        unrealized_pnl_inr = quantize_for_storage(
            unrealized_pnl_full, "money", field="unrealized_pnl_inr"
        )
        realized_pnl_inr = quantize_for_storage(
            realized_pnl_full, "money", field="realized_pnl_inr"
        )
        dividends_inr = quantize_for_storage(
            dividends_full, "money", field="dividends_inr"
        )
        total_return_inr = quantize_for_storage(
            total_return_full, "money", field="total_return_inr"
        )
        by_asset_class = [
            AssetClassBreakdownOut(
                asset_class=str(bucket["asset_class"]),
                total_inr=quantize_for_storage(
                    bucket["total_full"],  # type: ignore[arg-type]
                    "money",
                    field=f"by_asset_class[{bucket['asset_class']}].total_inr",
                ),
                allocation_pct=_pct_out(bucket["total_full"], total_full),  # type: ignore[arg-type]
                total_is_partial=(
                    int(bucket["unpriced_count"]) > 0  # type: ignore[arg-type]
                    or int(bucket["unconvertible_count"]) > 0  # type: ignore[arg-type]
                ),
                position_count=int(bucket["position_count"]),  # type: ignore[arg-type]
                manual_count=int(bucket["manual_count"]),  # type: ignore[arg-type]
                stale_count=int(bucket["stale_count"]),  # type: ignore[arg-type]
                unpriced_count=int(bucket["unpriced_count"]),  # type: ignore[arg-type]
                unconvertible_count=int(bucket["unconvertible_count"]),  # type: ignore[arg-type]
            )
            for key in sorted(asset_buckets)
            for bucket in (asset_buckets[key],)
        ]
        by_account = [
            AccountBreakdownOut(
                account_id=bucket["account_id"],  # type: ignore[arg-type]
                account_label=str(bucket["account_label"]),
                account_type=str(bucket["account_type"]),
                entry_mode=str(bucket["entry_mode"]),
                total_inr=quantize_for_storage(
                    bucket["total_full"],  # type: ignore[arg-type]
                    "money",
                    field=f"by_account[{bucket['account_id']}].total_inr",
                ),
                allocation_pct=_pct_out(bucket["total_full"], total_full),  # type: ignore[arg-type]
                total_is_partial=(
                    int(bucket["unpriced_count"]) > 0  # type: ignore[arg-type]
                    or int(bucket["unconvertible_count"]) > 0  # type: ignore[arg-type]
                ),
                position_count=int(bucket["position_count"]),  # type: ignore[arg-type]
                manual_count=int(bucket["manual_count"]),  # type: ignore[arg-type]
                stale_count=int(bucket["stale_count"]),  # type: ignore[arg-type]
                unpriced_count=int(bucket["unpriced_count"]),  # type: ignore[arg-type]
                unconvertible_count=int(bucket["unconvertible_count"]),  # type: ignore[arg-type]
            )
            for bucket in account_buckets.values()
        ]
    except PrecisionError as exc:
        raise AppError(422, "precision_overflow", str(exc)) from exc

    total_is_partial = (
        unpriced_count > 0 or unconvertible_count > 0 or mixed_feed_count > 0 or unknown_history
    )
    return ValuationOut(
        generated_at=datetime.now(timezone.utc),
        valuation_date=valuation_date,
        reporting_currency=valuer.reporting_currency,
        total_inr=total_inr,
        invested_inr=invested_inr,
        unrealized_pnl_inr=unrealized_pnl_inr,
        unrealized_pnl_pct=_pct_out(unrealized_pnl_full, invested_full),
        realized_pnl_inr=realized_pnl_inr,
        dividends_inr=dividends_inr,
        total_return_inr=total_return_inr,
        return_is_partial=return_is_partial or mixed_feed_count > 0 or unknown_history,
        unconverted_returns=unconverted_returns,
        total_is_partial=total_is_partial,
        stale_count=stale_count,
        unpriced_count=unpriced_count,
        unconvertible_count=unconvertible_count,
        warnings=top_warnings,
        positions=positions,
        by_asset_class=by_asset_class,
        by_account=by_account,
    )


def compute_valuation_history(
    db: Session,
    settings: Settings,
    user: User,
    *,
    from_date: date,
    to_date: date,
    portfolio_id: uuid.UUID | None = None,
    max_points: int = 31,
) -> ValuationHistoryOut:
    if from_date > to_date:
        raise AppError(
            422, "validation_error", "from_date must be on or before to_date"
        )
    total_days = (to_date - from_date).days
    step = max(1, (total_days + max_points - 1) // max_points) if total_days > 0 else 1
    dates: list[date] = []
    cursor = from_date
    while cursor <= to_date:
        dates.append(cursor)
        cursor += timedelta(days=step)
    if dates[-1] != to_date:
        dates.append(to_date)

    points: list[ValuationHistoryPointOut] = []
    for d in dates:
        snap = compute_valuation(
            db, settings, user, valuation_date=d, portfolio_id=portfolio_id
        )
        points.append(
            ValuationHistoryPointOut(
                valuation_date=d,
                total_inr=snap.total_inr,
                total_is_partial=snap.total_is_partial,
                stale_count=snap.stale_count,
                unpriced_count=snap.unpriced_count,
                unconvertible_count=snap.unconvertible_count,
            )
        )
    return ValuationHistoryOut(
        reporting_currency=settings.reporting_currency,
        from_date=from_date,
        to_date=to_date,
        points=points,
    )
