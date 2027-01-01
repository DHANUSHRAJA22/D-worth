"""Ingestion orchestration (T7).

Single service shared by manual API triggers and the scheduler. Natural keys
plus ``ingestion_records`` make reruns idempotent; existing financial records
are never silently overwritten or deleted. Raw provider payloads are not
archived in Phase 1 (O-08 provisional): only ``raw_hash`` is stored.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.decimals import validate_numeric
from app.core.errors import AppError
from app.models.ingestion import IngestionRecord, SyncRun
from app.models.ledger import PositionSnapshot, Transaction
from app.models.market import FxRate, Price
from app.models.portfolio import (
    Account,
    Instrument,
    InstrumentProviderRef,
    ProviderAccountLink,
)
from app.providers.base import (
    AccountContext,
    FxRateDTO,
    InstrumentDTO,
    PositionSnapshotDTO,
    PriceDTO,
    ProviderError,
    ProviderItemError,
    ProviderPayloadError,
    ProviderTimeoutError,
    TransactionDTO,
    SCOPES,
)
from app.providers.registry import get_provider
from app.services.audit import write_audit
from app.services.observability import safe_error_summary

TRIGGERS = ("scheduled", "manual")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _hash_payload(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _in_scope(scope: str, *names: str) -> bool:
    return scope == "all" or scope in names


def _dto_dict(dto: Any) -> dict[str, Any]:
    return asdict(dto)


class IngestionService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # -- public entry point ---------------------------------------------------

    def run_sync(
        self,
        *,
        provider_code: str,
        scope: str,
        trigger: str,
        user_id: uuid.UUID | None,
        account_id: uuid.UUID | None = None,
    ) -> SyncRun:
        if scope not in SCOPES:
            raise AppError(422, "validation_error", "Unsupported sync scope")
        if trigger not in TRIGGERS:
            raise AppError(422, "validation_error", "Unsupported sync trigger")
        adapter = get_provider(provider_code, self.settings)

        if account_id is not None:
            account = self.db.get(Account, account_id)
            if account is None or (user_id is not None and account.user_id != user_id):
                raise AppError(404, "not_found", "Account not found")

        run = self._claim_run(
            provider_code=provider_code,
            scope=scope,
            trigger=trigger,
            user_id=user_id,
            account_id=account_id,
        )
        stats: dict[str, int] = {
            "fetched": 0,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "failed": 0,
            "conflicts": 0,
        }
        errors: list[str] = []
        try:
            self._execute(run, adapter, scope, stats, errors)
            total_failed = stats["failed"] + stats["conflicts"]
            success_count = stats["created"] + stats["skipped"] + stats["updated"]
            if total_failed == 0:
                run.status = "succeeded"
            elif success_count > 0:
                run.status = "partial"
            else:
                run.status = "failed"
            run.stats = stats
            run.error_summary = self._summarize(errors) if errors else None
            run.finished_at = _utcnow()
            self._audit_run(run, action="sync_run.completed")
            self.db.commit()
            return run
        except Exception as exc:  # noqa: BLE001 - sanitized failure recording
            self.db.rollback()
            persisted = self.db.get(SyncRun, run.id)
            if persisted is None:  # pragma: no cover - defensive
                raise
            persisted.status = "failed"
            persisted.stats = stats
            persisted.error_summary = safe_error_summary(exc)
            persisted.finished_at = _utcnow()
            self._audit_run(persisted, action="sync_run.failed")
            self.db.commit()
            return persisted

    def _audit_run(self, run: SyncRun, *, action: str) -> None:
        write_audit(
            self.db,
            user_id=run.user_id,
            actor=run.trigger,
            entity_type="sync_run",
            entity_id=run.id,
            action=action,
            after_state={
                "provider_code": run.provider_code,
                "scope": run.scope,
                "account_id": run.account_id,
                "trigger": run.trigger,
                "status": run.status,
                "stats": dict(run.stats or {}),
                "has_errors": bool(run.error_summary),
            },
            sync_run_id=run.id,
        )

    # -- single-flight claim --------------------------------------------------

    def _claim_run(
        self,
        *,
        provider_code: str,
        scope: str,
        trigger: str,
        user_id: uuid.UUID | None,
        account_id: uuid.UUID | None,
    ) -> SyncRun:
        active = self._find_running(provider_code, scope, account_id)
        if active is not None:
            raise self._in_flight_error(active)
        run = SyncRun(
            user_id=user_id,
            provider_code=provider_code,
            account_id=account_id,
            scope=scope,
            trigger=trigger,
            status="running",
            started_at=_utcnow(),
            stats={},
        )
        self.db.add(run)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            existing = self._find_running(provider_code, scope, account_id)
            if existing is not None:
                raise self._in_flight_error(existing) from exc
            raise AppError(409, "conflict", "Unable to start sync run") from exc
        return run

    def _find_running(
        self, provider_code: str, scope: str, account_id: uuid.UUID | None
    ) -> SyncRun | None:
        stmt = select(SyncRun).where(
            SyncRun.provider_code == provider_code,
            SyncRun.scope == scope,
            SyncRun.status == "running",
        )
        if account_id is None:
            stmt = stmt.where(SyncRun.account_id.is_(None))
        else:
            stmt = stmt.where(SyncRun.account_id == account_id)
        return self.db.scalar(stmt)

    @staticmethod
    def _in_flight_error(existing: SyncRun) -> AppError:
        return AppError(
            409,
            "sync_in_flight",
            "A sync run is already in progress for this provider and scope",
            details=[{"field": "sync_run_id", "message": str(existing.id)}],
            headers={"Retry-After": "5"},
        )

    @staticmethod
    def _summarize(errors: list[str]) -> str:
        seen: list[str] = []
        for item in errors:
            safe = safe_error_summary(item, limit=200)
            if safe not in seen:
                seen.append(safe)
            if len(seen) >= 5:
                break
        suffix = (
            f" (+{len(errors) - len(seen)} more)" if len(errors) > len(seen) else ""
        )
        return ("; ".join(seen) + suffix)[:1000]

    # -- execution ------------------------------------------------------------

    def _account_contexts(
        self,
        provider_code: str,
        *,
        user_id: uuid.UUID | None,
        account_id: uuid.UUID | None,
    ) -> list[AccountContext]:
        stmt = (
            select(ProviderAccountLink, Account)
            .join(Account, Account.id == ProviderAccountLink.account_id)
            .where(
                ProviderAccountLink.provider_code == provider_code,
                ProviderAccountLink.status == "active",
                Account.is_active.is_(True),
                Account.entry_mode == "automatic",
                Account.user_id == ProviderAccountLink.user_id,
            )
            .order_by(Account.id)
        )
        if user_id is not None:
            stmt = stmt.where(Account.user_id == user_id)
        if account_id is not None:
            stmt = stmt.where(Account.id == account_id)
        rows = self.db.execute(stmt).all()
        return [
            AccountContext(
                account_id=account.id,
                user_id=account.user_id,
                external_account_ref=link.external_account_ref,
                account_type=account.account_type,
                currency=account.currency,
            )
            for link, account in rows
        ]

    def _execute(
        self,
        run: SyncRun,
        adapter: Any,
        scope: str,
        stats: dict[str, int],
        errors: list[str],
    ) -> None:
        provider_code = run.provider_code
        now = _utcnow()
        instrument_map: dict[str, Instrument] = {}

        needs_instruments = _in_scope(
            scope, "transactions", "holdings", "prices", "nav", "corporate_actions"
        )
        if needs_instruments:
            # Register the provider's instrument master first.
            try:
                for dto in adapter.fetch_instruments():
                    try:
                        instrument = self._ensure_instrument(
                            provider_code, dto, run, now
                        )
                        instrument_map[dto.external_symbol] = instrument
                    except ProviderPayloadError as exc:
                        stats["fetched"] += 1
                        stats["failed"] += 1
                        errors.append(f"instrument {dto.external_symbol}: {exc}")
            except ProviderError as exc:
                stats["failed"] += 1
                errors.append(f"instruments: {exc}")
            self.db.flush()

        account_contexts = self._account_contexts(
            provider_code, user_id=run.user_id, account_id=run.account_id
        )

        if _in_scope(scope, "transactions"):
            self._run_component(
                stats,
                errors,
                "transactions",
                lambda: self._ingest_transactions(
                    run, adapter, account_contexts, instrument_map, stats, errors, now
                ),
            )
        if _in_scope(scope, "holdings"):
            self._run_component(
                stats,
                errors,
                "holdings",
                lambda: self._ingest_snapshots(
                    run, adapter, account_contexts, instrument_map, stats, errors, now
                ),
            )
        if _in_scope(scope, "prices"):
            self._run_component(
                stats,
                errors,
                "prices",
                lambda: self._ingest_prices(
                    run,
                    adapter.fetch_eod_prices(),
                    instrument_map,
                    stats,
                    errors,
                    now,
                    include_nav=False,
                ),
            )
        if _in_scope(scope, "nav"):
            self._run_component(
                stats,
                errors,
                "nav",
                lambda: self._ingest_prices(
                    run,
                    adapter.fetch_navs(),
                    instrument_map,
                    stats,
                    errors,
                    now,
                    include_nav=True,
                ),
            )
        if _in_scope(scope, "fx"):
            self._run_component(
                stats,
                errors,
                "fx",
                lambda: self._ingest_fx(run, adapter.fetch_rates(), stats, errors, now),
            )
        # 'accounts' and 'corporate_actions' have no fixture feed in Phase 1.

    @staticmethod
    def _run_component(stats: dict[str, int], errors: list[str], name: str, fn) -> None:
        try:
            fn()
        except ProviderTimeoutError as exc:
            stats["failed"] += 1
            errors.append(f"{name}: timeout: {safe_error_summary(exc)}")
        except ProviderError as exc:
            stats["failed"] += 1
            errors.append(f"{name}: {safe_error_summary(exc)}")

    # -- instruments ----------------------------------------------------------

    def _ensure_instrument(
        self, provider_code: str, dto: InstrumentDTO, run: SyncRun, now: datetime
    ) -> Instrument:
        ref = self.db.scalar(
            select(InstrumentProviderRef).where(
                InstrumentProviderRef.provider_code == provider_code,
                InstrumentProviderRef.external_symbol == dto.external_symbol,
            )
        )
        if ref is not None:
            instrument = self.db.get(Instrument, ref.instrument_id)
            if instrument is None:  # pragma: no cover - FK guarantees existence
                raise ProviderPayloadError("instrument reference is dangling")
            return instrument

        currency = dto.currency.upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ProviderPayloadError("invalid instrument currency")
        instrument = None
        if dto.isin:
            instrument = self.db.scalar(
                select(Instrument).where(Instrument.isin == dto.isin)
            )
        if instrument is None and dto.exchange and dto.ticker:
            instrument = self.db.scalar(
                select(Instrument).where(
                    Instrument.exchange == dto.exchange, Instrument.ticker == dto.ticker
                )
            )
        if instrument is None:
            instrument = Instrument(
                asset_class=dto.asset_class,
                name=dto.name,
                currency=currency,
                isin=dto.isin,
                exchange=dto.exchange,
                ticker=dto.ticker,
                metadata_=dict(dto.metadata),
            )
            self.db.add(instrument)
            self.db.flush()
            write_audit(
                self.db,
                user_id=run.user_id,
                actor=provider_code,
                entity_type="instrument",
                entity_id=instrument.id,
                action="instrument.discovered",
                after_state={
                    "asset_class": instrument.asset_class,
                    "name": instrument.name,
                    "currency": instrument.currency,
                    "isin": instrument.isin,
                    "exchange": instrument.exchange,
                    "ticker": instrument.ticker,
                    "provider_code": provider_code,
                },
                sync_run_id=run.id,
            )
        self.db.add(
            InstrumentProviderRef(
                instrument_id=instrument.id,
                provider_code=provider_code,
                external_symbol=dto.external_symbol,
            )
        )
        self.db.flush()
        return instrument

    def _resolve_instrument(
        self, provider_code: str, symbol: str | None, cache: dict[str, Instrument]
    ) -> Instrument:
        if not symbol:
            raise ProviderPayloadError("instrument symbol is required")
        if symbol in cache:
            return cache[symbol]
        ref = self.db.scalar(
            select(InstrumentProviderRef).where(
                InstrumentProviderRef.provider_code == provider_code,
                InstrumentProviderRef.external_symbol == symbol,
            )
        )
        if ref is None:
            raise ProviderPayloadError(f"unknown instrument symbol {symbol!r}")
        instrument = self.db.get(Instrument, ref.instrument_id)
        if instrument is None:  # pragma: no cover
            raise ProviderPayloadError("instrument reference is dangling")
        cache[symbol] = instrument
        return instrument

    # -- ingestion records ----------------------------------------------------

    def _get_record(
        self,
        provider_code: str,
        account_id: uuid.UUID | None,
        entity_type: str,
        external_id: str,
    ) -> IngestionRecord | None:
        stmt = select(IngestionRecord).where(
            IngestionRecord.provider_code == provider_code,
            IngestionRecord.entity_type == entity_type,
            IngestionRecord.external_id == external_id,
        )
        if account_id is None:
            stmt = stmt.where(IngestionRecord.account_id.is_(None))
        else:
            stmt = stmt.where(IngestionRecord.account_id == account_id)
        return self.db.scalar(stmt)

    def _touch_record(
        self,
        *,
        provider_code: str,
        account_id: uuid.UUID | None,
        entity_type: str,
        external_id: str,
        raw_hash: str,
        run: SyncRun,
        now: datetime,
        existing: IngestionRecord | None = None,
        update_hash: bool = False,
    ) -> IngestionRecord:
        record = existing or self._get_record(
            provider_code, account_id, entity_type, external_id
        )
        if record is None:
            record = IngestionRecord(
                provider_code=provider_code,
                account_id=account_id,
                entity_type=entity_type,
                external_id=external_id,
                raw_hash=raw_hash,
                raw_payload=None,  # O-08 Phase 1: no raw payload archive
                first_seen_at=now,
                last_seen_at=now,
                last_sync_run_id=run.id,
            )
            self.db.add(record)
        else:
            record.last_seen_at = now
            record.last_sync_run_id = run.id
            if update_hash:
                record.raw_hash = raw_hash
        self.db.flush()
        return record

    # -- transactions ---------------------------------------------------------

    def _ingest_transactions(
        self,
        run: SyncRun,
        adapter: Any,
        accounts: list[AccountContext],
        instrument_map: dict[str, Instrument],
        stats: dict[str, int],
        errors: list[str],
        now: datetime,
    ) -> None:
        iterator = iter(adapter.fetch_transactions(accounts))
        while True:
            try:
                dto = next(iterator)
            except StopIteration:
                break
            except ProviderItemError as exc:
                stats["fetched"] += 1
                stats["failed"] += 1
                errors.append(f"transaction {exc.external_id}: {exc}")
                continue
            stats["fetched"] += 1
            try:
                outcome = self._apply_transaction(run, dto, instrument_map, now)
            except (ProviderPayloadError, ValueError) as exc:
                stats["failed"] += 1
                errors.append(f"transaction {dto.external_id}: {exc}")
                continue
            if outcome == "created":
                stats["created"] += 1
            elif outcome == "conflict":
                stats["conflicts"] += 1
                errors.append(
                    f"transaction {dto.external_id}: conflicting provider payload"
                )
            else:
                stats["skipped"] += 1

    def _apply_transaction(
        self,
        run: SyncRun,
        dto: TransactionDTO,
        instrument_map: dict[str, Instrument],
        now: datetime,
    ) -> str:
        account = self.db.get(Account, dto.account_id)
        if account is None or account.user_id != dto.user_id:
            raise ProviderPayloadError("transaction account is not owned by this user")
        if account.entry_mode != "automatic":
            raise ProviderPayloadError(
                "transaction account must use automatic entry mode"
            )
        instrument = self._resolve_instrument(
            dto.provider_code, dto.instrument_symbol, instrument_map
        )

        currency = dto.currency.upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ProviderPayloadError("invalid transaction currency")
        if dto.transaction_type not in (
            "buy",
            "sell",
            "dividend",
            "interest",
            "fee",
            "tax",
            "transfer_in",
            "transfer_out",
            "bonus",
            "split",
            "reverse_split",
            "maturity",
            "principal_in",
            "principal_out",
            "other",
        ):
            raise ProviderPayloadError("invalid transaction type")
        quantity = (
            None if dto.quantity is None else validate_numeric(dto.quantity, "quantity")
        )
        if quantity is not None and quantity < 0:
            raise ProviderPayloadError("quantity must be non-negative")
        unit_price = (
            None
            if dto.unit_price is None
            else validate_numeric(dto.unit_price, "price")
        )
        gross = (
            None
            if dto.gross_amount is None
            else validate_numeric(dto.gross_amount, "money")
        )
        fees = validate_numeric(dto.fees_amount, "money")
        taxes = validate_numeric(dto.taxes_amount, "money")
        net = (
            None
            if dto.net_amount is None
            else validate_numeric(dto.net_amount, "money")
        )
        if fees < 0 or taxes < 0:
            raise ProviderPayloadError("fees and taxes must be non-negative")
        if not isinstance(dto.trade_date, date):
            raise ProviderPayloadError("trade_date is required")
        if dto.settlement_date is not None and not isinstance(
            dto.settlement_date, date
        ):
            raise ProviderPayloadError("invalid settlement_date")

        payload = _dto_dict(dto)
        raw_hash = _hash_payload(payload)
        record = self._get_record(
            dto.provider_code, dto.account_id, "transaction", dto.external_id
        )
        existing = self.db.scalar(
            select(Transaction).where(
                Transaction.provider_code == dto.provider_code,
                Transaction.account_id == dto.account_id,
                Transaction.external_id == dto.external_id,
            )
        )

        # O-07 Phase 1: one feed type per account. Reject mixing ledger and snapshots.
        snapshot_exists = self.db.scalar(
            select(PositionSnapshot.id)
            .where(PositionSnapshot.account_id == dto.account_id)
            .limit(1)
        )
        if snapshot_exists is not None:
            raise ProviderPayloadError(
                "mixed feed not supported: account already has holdings snapshots"
            )

        if existing is not None:
            if record is not None and record.raw_hash == raw_hash:
                self._touch_record(
                    provider_code=dto.provider_code,
                    account_id=dto.account_id,
                    entity_type="transaction",
                    external_id=dto.external_id,
                    raw_hash=raw_hash,
                    run=run,
                    now=now,
                    existing=record,
                )
                return "skipped"
            return "conflict"

        if record is not None:
            # A record was seen before but the transaction row is missing: never
            # silently recreate or overwrite; surface a conflict.
            return "conflict"

        # Provider-synced rows keep NULL unit-price provenance: the allowed
        # provenance vocabulary is ('user','provider_eod','provider_quote')
        # and a provider code is not a valid provenance source (migration
        # 0004). Unknown provenance stays a visible NULL state.
        transaction = Transaction(
            user_id=dto.user_id,
            account_id=dto.account_id,
            instrument_id=instrument.id,
            transaction_type=dto.transaction_type,
            trade_date=dto.trade_date,
            settlement_date=dto.settlement_date,
            quantity=quantity,
            unit_price=unit_price,
            gross_amount=gross,
            fees_amount=fees,
            taxes_amount=taxes,
            net_amount=net,
            currency=currency,
            provider_code=dto.provider_code,
            external_id=dto.external_id,
            sync_run_id=run.id,
            status="posted",
        )
        self.db.add(transaction)
        self.db.flush()
        write_audit(
            self.db,
            user_id=dto.user_id,
            actor=dto.provider_code,
            entity_type="transaction",
            entity_id=transaction.id,
            action="transaction.imported",
            after_state={
                "account_id": transaction.account_id,
                "instrument_id": transaction.instrument_id,
                "transaction_type": transaction.transaction_type,
                "trade_date": transaction.trade_date,
                "quantity": transaction.quantity,
                "unit_price": transaction.unit_price,
                "fees_amount": transaction.fees_amount,
                "taxes_amount": transaction.taxes_amount,
                "net_amount": transaction.net_amount,
                "currency": transaction.currency,
                "provider_code": transaction.provider_code,
                "external_id": transaction.external_id,
            },
            sync_run_id=run.id,
        )
        self._touch_record(
            provider_code=dto.provider_code,
            account_id=dto.account_id,
            entity_type="transaction",
            external_id=dto.external_id,
            raw_hash=raw_hash,
            run=run,
            now=now,
            update_hash=True,
        )
        return "created"

    # -- snapshots ------------------------------------------------------------

    def _ingest_snapshots(
        self,
        run: SyncRun,
        adapter: Any,
        accounts: list[AccountContext],
        instrument_map: dict[str, Instrument],
        stats: dict[str, int],
        errors: list[str],
        now: datetime,
    ) -> None:
        iterator = iter(adapter.fetch_position_snapshots(accounts))
        while True:
            try:
                dto = next(iterator)
            except StopIteration:
                break
            except ProviderItemError as exc:
                stats["fetched"] += 1
                stats["failed"] += 1
                errors.append(f"snapshot {exc.external_id}: {exc}")
                continue
            stats["fetched"] += 1
            try:
                outcome = self._apply_snapshot(run, dto, instrument_map, now)
            except (ProviderPayloadError, ValueError) as exc:
                stats["failed"] += 1
                errors.append(f"snapshot {dto.external_id}: {exc}")
                continue
            if outcome == "created":
                stats["created"] += 1
            elif outcome == "conflict":
                stats["conflicts"] += 1
                errors.append(
                    f"snapshot {dto.external_id}: conflicting provider payload"
                )
            else:
                stats["skipped"] += 1

    def _apply_snapshot(
        self,
        run: SyncRun,
        dto: PositionSnapshotDTO,
        instrument_map: dict[str, Instrument],
        now: datetime,
    ) -> str:
        account = self.db.get(Account, dto.account_id)
        if account is None or account.user_id != dto.user_id:
            raise ProviderPayloadError("snapshot account is not owned by this user")
        if account.entry_mode != "automatic":
            raise ProviderPayloadError("snapshot account must use automatic entry mode")
        instrument = self._resolve_instrument(
            dto.provider_code, dto.instrument_symbol, instrument_map
        )

        # O-07 Phase 1: one feed type per account.
        ledger_exists = self.db.scalar(
            select(Transaction.id)
            .where(Transaction.account_id == dto.account_id)
            .limit(1)
        )
        if ledger_exists is not None:
            raise ProviderPayloadError(
                "mixed feed not supported: account already has ledger transactions"
            )

        quantity = validate_numeric(dto.quantity, "quantity")
        if quantity < 0:
            raise ProviderPayloadError("snapshot quantity must be non-negative")
        cost_basis = (
            None
            if dto.reported_cost_basis is None
            else validate_numeric(dto.reported_cost_basis, "money")
        )
        market_value = (
            None
            if dto.market_value is None
            else validate_numeric(dto.market_value, "money")
        )
        currency = dto.currency.upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ProviderPayloadError("invalid snapshot currency")
        if dto.cost_basis_currency is not None and (
            len(dto.cost_basis_currency) != 3 or not dto.cost_basis_currency.isalpha()
        ):
            raise ProviderPayloadError("invalid cost basis currency")

        raw_hash = _hash_payload(_dto_dict(dto))
        record = self._get_record(
            dto.provider_code, dto.account_id, "position_snapshot", dto.external_id
        )
        existing = self.db.scalar(
            select(PositionSnapshot).where(
                PositionSnapshot.account_id == dto.account_id,
                PositionSnapshot.instrument_id == instrument.id,
                PositionSnapshot.provider_code == dto.provider_code,
                PositionSnapshot.as_of == dto.as_of,
            )
        )
        if existing is not None:
            if record is not None and record.raw_hash == raw_hash:
                self._touch_record(
                    provider_code=dto.provider_code,
                    account_id=dto.account_id,
                    entity_type="position_snapshot",
                    external_id=dto.external_id,
                    raw_hash=raw_hash,
                    run=run,
                    now=now,
                    existing=record,
                )
                return "skipped"
            return "conflict"
        if record is not None:
            return "conflict"

        snapshot = PositionSnapshot(
            user_id=dto.user_id,
            account_id=dto.account_id,
            instrument_id=instrument.id,
            as_of=dto.as_of,
            quantity=quantity,
            reported_cost_basis=cost_basis,
            cost_basis_currency=dto.cost_basis_currency.upper()
            if dto.cost_basis_currency
            else None,
            market_value=market_value,
            currency=currency,
            provider_code=dto.provider_code,
            sync_run_id=run.id,
            fetched_at=dto.fetched_at,
        )
        self.db.add(snapshot)
        self.db.flush()
        write_audit(
            self.db,
            user_id=dto.user_id,
            actor=dto.provider_code,
            entity_type="position_snapshot",
            entity_id=snapshot.id,
            action="position_snapshot.imported",
            after_state={
                "account_id": snapshot.account_id,
                "instrument_id": snapshot.instrument_id,
                "as_of": snapshot.as_of,
                "quantity": snapshot.quantity,
                "currency": snapshot.currency,
                "provider_code": snapshot.provider_code,
                "external_id": dto.external_id,
            },
            sync_run_id=run.id,
        )
        self._touch_record(
            provider_code=dto.provider_code,
            account_id=dto.account_id,
            entity_type="position_snapshot",
            external_id=dto.external_id,
            raw_hash=raw_hash,
            run=run,
            now=now,
            update_hash=True,
        )
        return "created"

    # -- prices ---------------------------------------------------------------

    def _ingest_prices(
        self,
        run: SyncRun,
        iterator: Any,
        instrument_map: dict[str, Instrument],
        stats: dict[str, int],
        errors: list[str],
        now: datetime,
        *,
        include_nav: bool,
    ) -> None:
        it = iter(iterator)
        while True:
            try:
                dto = next(it)
            except StopIteration:
                break
            except ProviderItemError as exc:
                stats["fetched"] += 1
                stats["failed"] += 1
                errors.append(f"price {exc.external_id}: {exc}")
                continue
            stats["fetched"] += 1
            try:
                outcome = self._apply_price(
                    run, dto, instrument_map, now, include_nav=include_nav
                )
            except (ProviderPayloadError, ValueError) as exc:
                stats["failed"] += 1
                errors.append(f"price {dto.instrument_symbol}: {exc}")
                continue
            if outcome == "created":
                stats["created"] += 1
            elif outcome == "conflict":
                stats["conflicts"] += 1
                errors.append(
                    f"price {dto.instrument_symbol}: conflicting provider payload"
                )
            else:
                stats["skipped"] += 1

    def _apply_price(
        self,
        run: SyncRun,
        dto: PriceDTO,
        instrument_map: dict[str, Instrument],
        now: datetime,
        *,
        include_nav: bool,
    ) -> str:
        instrument = self._resolve_instrument(
            dto.provider_code, dto.instrument_symbol, instrument_map
        )
        allowed_kinds = ("nav",) if include_nav else ("eod_close", "last")
        if dto.price_kind not in allowed_kinds:
            raise ProviderPayloadError("price kind does not match sync scope")
        if dto.freshness not in ("live", "delayed", "eod"):
            raise ProviderPayloadError("invalid freshness")
        value = validate_numeric(dto.value, "price")
        if value < 0:
            raise ProviderPayloadError("price must be non-negative")
        currency = dto.currency.upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ProviderPayloadError("invalid price currency")
        source = dto.source or dto.provider_code

        raw_hash = _hash_payload(_dto_dict(dto))
        external_id = dto.provider_ref or (
            f"{dto.provider_code}:price:{dto.price_kind}:{dto.instrument_symbol}:"
            f"{dto.as_of.isoformat()}"
        )
        record = self._get_record(dto.provider_code, None, "price", external_id)
        existing = self.db.scalar(
            select(Price).where(
                Price.instrument_id == instrument.id,
                Price.price_kind == dto.price_kind,
                Price.source == source,
                Price.as_of == dto.as_of,
            )
        )
        if existing is not None:
            if (
                existing.value == value
                and existing.currency == currency
                and record is not None
                and record.raw_hash == raw_hash
            ):
                self._touch_record(
                    provider_code=dto.provider_code,
                    account_id=None,
                    entity_type="price",
                    external_id=external_id,
                    raw_hash=raw_hash,
                    run=run,
                    now=now,
                    existing=record,
                )
                return "skipped"
            return "conflict"
        if record is not None:
            return "conflict"

        price = Price(
            instrument_id=instrument.id,
            price_kind=dto.price_kind,
            value=value,
            currency=currency,
            as_of=dto.as_of,
            fetched_at=dto.fetched_at,
            source=source,
            freshness=dto.freshness,
            provider_ref=dto.provider_ref,
        )
        self.db.add(price)
        self.db.flush()
        write_audit(
            self.db,
            user_id=run.user_id,
            actor=dto.provider_code,
            entity_type="price",
            entity_id=price.id,
            action="price.recorded",
            after_state={
                "instrument_id": price.instrument_id,
                "price_kind": price.price_kind,
                "value": price.value,
                "currency": price.currency,
                "as_of": price.as_of,
                "source": price.source,
                "freshness": price.freshness,
            },
            sync_run_id=run.id,
        )
        self._touch_record(
            provider_code=dto.provider_code,
            account_id=None,
            entity_type="price",
            external_id=external_id,
            raw_hash=raw_hash,
            run=run,
            now=now,
            update_hash=True,
        )
        return "created"

    # -- FX -------------------------------------------------------------------

    def _ingest_fx(
        self,
        run: SyncRun,
        iterator: Any,
        stats: dict[str, int],
        errors: list[str],
        now: datetime,
    ) -> None:
        it = iter(iterator)
        while True:
            try:
                dto = next(it)
            except StopIteration:
                break
            except ProviderItemError as exc:
                stats["fetched"] += 1
                stats["failed"] += 1
                errors.append(f"fx {exc.external_id}: {exc}")
                continue
            stats["fetched"] += 1
            try:
                outcome = self._apply_fx(run, dto, now)
            except (ProviderPayloadError, ValueError) as exc:
                stats["failed"] += 1
                errors.append(f"fx {dto.base_currency}/{dto.quote_currency}: {exc}")
                continue
            if outcome == "created":
                stats["created"] += 1
            elif outcome == "conflict":
                stats["conflicts"] += 1
                errors.append(
                    f"fx {dto.base_currency}/{dto.quote_currency}: conflicting provider payload"
                )
            else:
                stats["skipped"] += 1

    def _apply_fx(self, run: SyncRun, dto: FxRateDTO, now: datetime) -> str:
        base = dto.base_currency.upper()
        quote = dto.quote_currency.upper()
        for code in (base, quote):
            if len(code) != 3 or not code.isalpha():
                raise ProviderPayloadError("invalid FX currency")
        if base == quote:
            raise ProviderPayloadError("FX pair must have distinct currencies")
        rate = validate_numeric(dto.rate, "fx")
        if rate <= 0:
            raise ProviderPayloadError("FX rate must be positive")
        if dto.freshness not in ("live", "delayed", "eod"):
            raise ProviderPayloadError("invalid freshness")
        if not isinstance(dto.as_of, date):
            raise ProviderPayloadError("FX as_of date is required")
        source = dto.source or dto.provider_code

        raw_hash = _hash_payload(_dto_dict(dto))
        external_id = dto.provider_ref or (
            f"{dto.provider_code}:fx:{base}:{quote}:{source}:{dto.as_of.isoformat()}"
        )
        record = self._get_record(dto.provider_code, None, "fx_rate", external_id)
        existing = self.db.scalar(
            select(FxRate).where(
                FxRate.base_currency == base,
                FxRate.quote_currency == quote,
                FxRate.source == source,
                FxRate.as_of == dto.as_of,
            )
        )
        if existing is not None:
            if (
                existing.rate == rate
                and record is not None
                and record.raw_hash == raw_hash
            ):
                self._touch_record(
                    provider_code=dto.provider_code,
                    account_id=None,
                    entity_type="fx_rate",
                    external_id=external_id,
                    raw_hash=raw_hash,
                    run=run,
                    now=now,
                    existing=record,
                )
                return "skipped"
            return "conflict"
        if record is not None:
            return "conflict"

        fx = FxRate(
            base_currency=base,
            quote_currency=quote,
            rate=rate,
            as_of=dto.as_of,
            fetched_at=dto.fetched_at,
            source=source,
            freshness=dto.freshness,
            provider_ref=dto.provider_ref,
        )
        self.db.add(fx)
        self.db.flush()
        write_audit(
            self.db,
            user_id=run.user_id,
            actor=dto.provider_code,
            entity_type="fx_rate",
            entity_id=fx.id,
            action="fx_rate.recorded",
            after_state={
                "base_currency": fx.base_currency,
                "quote_currency": fx.quote_currency,
                "rate": fx.rate,
                "as_of": fx.as_of,
                "source": fx.source,
                "freshness": fx.freshness,
            },
            sync_run_id=run.id,
        )
        self._touch_record(
            provider_code=dto.provider_code,
            account_id=None,
            entity_type="fx_rate",
            external_id=external_id,
            raw_hash=raw_hash,
            run=run,
            now=now,
            update_hash=True,
        )
        return "created"
