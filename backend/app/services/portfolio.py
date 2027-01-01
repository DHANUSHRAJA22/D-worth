"""User-scoped portfolio, account, instrument and provider-link services."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.identity import User
from app.models.portfolio import (
    MANUAL_ACCOUNT_TYPES,
    Account,
    DataProvider,
    Instrument,
    InstrumentProviderRef,
    Portfolio,
    ProviderAccountLink,
)
from app.schemas.portfolio import (
    AccountCreate,
    AccountUpdate,
    InstrumentCreate,
    PortfolioCreate,
    PortfolioUpdate,
    ProviderAccountLinkCreate,
)
from app.services.audit import write_audit

MANUAL_INSTRUMENT_ASSET_CLASSES = ("physical_gold", "cash", "fixed_deposit", "other")


def _state(obj: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {field: getattr(obj, field) for field in fields}


def _get_owned_portfolio(db: Session, user: User, portfolio_id: uuid.UUID) -> Portfolio:
    portfolio = db.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user.id)
    )
    if portfolio is None:
        raise AppError(404, "not_found", "Portfolio not found")
    return portfolio


def _get_owned_account(db: Session, user: User, account_id: uuid.UUID) -> Account:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise AppError(404, "not_found", "Account not found")
    return account


def _commit_unique(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", message) from exc


# --- Portfolios --------------------------------------------------------------


def list_portfolios(db: Session, user: User) -> list[Portfolio]:
    return list(
        db.scalars(
            select(Portfolio).where(Portfolio.user_id == user.id).order_by(Portfolio.created_at)
        ).all()
    )


def get_portfolio(db: Session, user: User, portfolio_id: uuid.UUID) -> Portfolio:
    return _get_owned_portfolio(db, user, portfolio_id)


def create_portfolio(db: Session, user: User, data: PortfolioCreate) -> Portfolio:
    existing = list_portfolios(db, user)
    is_default = data.is_default or len(existing) == 0
    if is_default:
        for item in existing:
            item.is_default = False
        db.flush()
    portfolio = Portfolio(
        user_id=user.id,
        name=data.name.strip(),
        base_currency=data.base_currency,
        is_default=is_default,
    )
    db.add(portfolio)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "A portfolio with this name already exists") from exc
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="portfolio",
        entity_id=portfolio.id,
        action="portfolio.created",
        after_state=_state(portfolio, ("name", "base_currency", "is_default")),
    )
    db.commit()
    return portfolio


def update_portfolio(
    db: Session, user: User, portfolio_id: uuid.UUID, data: PortfolioUpdate
) -> Portfolio:
    portfolio = _get_owned_portfolio(db, user, portfolio_id)
    before = _state(portfolio, ("name", "is_default"))
    if data.name is not None:
        portfolio.name = data.name.strip()
    if data.is_default is True and not portfolio.is_default:
        # Clear the previous default and flush before setting the new one so the
        # partial unique index (one default portfolio per user) is never violated.
        for item in list_portfolios(db, user):
            if item.id != portfolio.id and item.is_default:
                item.is_default = False
        db.flush()
        portfolio.is_default = True
    elif data.is_default is False and portfolio.is_default:
        raise AppError(
            422, "invalid_state", "A default portfolio is required; set another portfolio as default instead"
        )
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "A portfolio with this name already exists") from exc
    after = _state(portfolio, ("name", "is_default"))
    if after != before:
        write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="portfolio",
            entity_id=portfolio.id,
            action="portfolio.updated",
            before_state=before,
            after_state=after,
        )
    db.commit()
    return portfolio


# --- Accounts ----------------------------------------------------------------


def list_accounts(db: Session, user: User, portfolio_id: uuid.UUID | None = None) -> list[Account]:
    stmt = select(Account).where(Account.user_id == user.id)
    if portfolio_id is not None:
        _get_owned_portfolio(db, user, portfolio_id)
        stmt = stmt.where(Account.portfolio_id == portfolio_id)
    return list(db.scalars(stmt.order_by(Account.created_at)).all())


def get_account(db: Session, user: User, account_id: uuid.UUID) -> Account:
    return _get_owned_account(db, user, account_id)


def _validate_account_type_mode(account_type: str, entry_mode: str) -> None:
    if entry_mode == "manual" and account_type not in MANUAL_ACCOUNT_TYPES:
        raise AppError(
            422,
            "invalid_account_entry_mode",
            "Manual entry mode is only allowed for gold_physical, cash, fixed_deposit and other accounts",
        )
    if account_type in ("indian_broker", "us_broker", "mutual_fund_folio") and entry_mode != "automatic":
        raise AppError(
            422,
            "invalid_account_entry_mode",
            "Market-security accounts must use automatic entry mode",
        )


def create_account(db: Session, user: User, data: AccountCreate) -> Account:
    _validate_account_type_mode(data.account_type, data.entry_mode)
    portfolio = _get_owned_portfolio(db, user, data.portfolio_id)
    account = Account(
        user_id=user.id,
        portfolio_id=portfolio.id,
        account_type=data.account_type,
        label=data.label.strip(),
        institution_name=data.institution_name.strip() if data.institution_name else None,
        currency=data.currency,
        entry_mode=data.entry_mode,
        is_active=True,
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Unable to create account") from exc
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="account",
        entity_id=account.id,
        action="account.created",
        after_state=_state(
            account,
            ("portfolio_id", "account_type", "label", "currency", "entry_mode", "is_active"),
        ),
    )
    db.commit()
    return account


def update_account(
    db: Session, user: User, account_id: uuid.UUID, data: AccountUpdate
) -> Account:
    account = _get_owned_account(db, user, account_id)
    before = _state(account, ("label", "institution_name", "is_active"))
    if data.label is not None:
        account.label = data.label.strip()
    if data.institution_name is not None:
        account.institution_name = data.institution_name.strip() or None
    if data.is_active is not None:
        account.is_active = data.is_active
    db.flush()
    after = _state(account, ("label", "institution_name", "is_active"))
    if after != before:
        write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="account",
            entity_id=account.id,
            action="account.updated",
            before_state=before,
            after_state=after,
        )
    db.commit()
    return account


# --- Instruments -------------------------------------------------------------


def list_instruments(db: Session) -> list[Instrument]:
    return list(db.scalars(select(Instrument).order_by(Instrument.name)).all())


def get_instrument(db: Session, instrument_id: uuid.UUID) -> Instrument:
    instrument = db.get(Instrument, instrument_id)
    if instrument is None:
        raise AppError(404, "not_found", "Instrument not found")
    return instrument


def create_manual_instrument(db: Session, user: User, data: InstrumentCreate) -> Instrument:
    """Register a generic manual-asset instrument (physical gold, cash, FD, other).

    Market securities are registered only through provider ingestion with real
    identifiers; manual registration is restricted to non-market asset classes.
    """
    if data.asset_class not in MANUAL_INSTRUMENT_ASSET_CLASSES:
        raise AppError(
            422,
            "invalid_asset_class",
            "Only physical_gold, cash, fixed_deposit and other instruments can be registered manually",
        )
    instrument = Instrument(
        asset_class=data.asset_class,
        name=data.name.strip(),
        currency=data.currency,
        isin=None,
        exchange=None,
        ticker=None,
        metadata_={"manual_registration": True},
    )
    db.add(instrument)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="instrument",
        entity_id=instrument.id,
        action="instrument.registered",
        after_state=_state(instrument, ("asset_class", "name", "currency")),
    )
    db.commit()
    return instrument


# --- Providers and links -----------------------------------------------------


def list_providers(db: Session) -> list[DataProvider]:
    return list(db.scalars(select(DataProvider).order_by(DataProvider.code)).all())


def list_provider_account_links(db: Session, user: User) -> list[ProviderAccountLink]:
    return list(
        db.scalars(
            select(ProviderAccountLink)
            .where(ProviderAccountLink.user_id == user.id)
            .order_by(ProviderAccountLink.created_at)
        ).all()
    )


def create_provider_account_link(
    db: Session, user: User, data: ProviderAccountLinkCreate
) -> ProviderAccountLink:
    provider = db.get(DataProvider, data.provider_code)
    if provider is None:
        raise AppError(404, "provider_not_found", "Unknown provider")
    if provider.status != "available":
        raise AppError(
            422,
            "provider_not_available",
            "This provider is not available for ingestion in Phase 1",
        )
    account = _get_owned_account(db, user, data.account_id)
    if account.entry_mode != "automatic":
        raise AppError(
            422,
            "invalid_account_entry_mode",
            "Provider links require an automatic-entry account",
        )
    existing = db.scalar(
        select(ProviderAccountLink).where(
            ProviderAccountLink.provider_code == data.provider_code,
            ProviderAccountLink.external_account_ref == data.external_account_ref,
        )
    )
    if existing is not None:
        raise AppError(409, "conflict", "This provider account reference is already linked")
    link = ProviderAccountLink(
        user_id=user.id,
        provider_code=data.provider_code,
        account_id=account.id,
        external_account_ref=data.external_account_ref.strip(),
        status="active",
    )
    db.add(link)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor="user",
        entity_type="provider_account_link",
        entity_id=link.id,
        action="provider_account_link.created",
        after_state=_state(link, ("provider_code", "account_id", "external_account_ref", "status")),
    )
    db.commit()
    return link


def disable_provider_account_link(
    db: Session, user: User, link_id: uuid.UUID
) -> ProviderAccountLink:
    link = db.scalar(
        select(ProviderAccountLink).where(
            ProviderAccountLink.id == link_id, ProviderAccountLink.user_id == user.id
        )
    )
    if link is None:
        raise AppError(404, "not_found", "Provider account link not found")
    if link.status != "disabled":
        before = {"status": link.status}
        link.status = "disabled"
        write_audit(
            db,
            user_id=user.id,
            actor="user",
            entity_type="provider_account_link",
            entity_id=link.id,
            action="provider_account_link.disabled",
            before_state=before,
            after_state={"status": "disabled"},
        )
        db.commit()
    return link


def get_provider_refs_for_instrument(db: Session, instrument_id: uuid.UUID) -> list[InstrumentProviderRef]:
    return list(
        db.scalars(
            select(InstrumentProviderRef).where(
                InstrumentProviderRef.instrument_id == instrument_id
            )
        ).all()
    )
