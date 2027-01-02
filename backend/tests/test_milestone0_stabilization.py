"""Milestone 0 stabilization verification tests.

Independently verifies:
- Historical pre-split valuation (10 shares @ ₹100 in Jan; 2:1 split in Feb -> Jan stays ₹1,000)
- Consecutive stock splits (2:1 then 3:1 -> 6x shares, constant gross settlement)
- Missing FX return handling (Buy $100, sell $110 -> native gain $10, incomplete INR)
- Single-flight duplicate market refresh guard (409 refresh_in_progress)
- Production safety config invariants (skip_auth, insecure cookies, fixture_mode rejected)
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.identity import User
from app.models.ledger import Transaction
from app.models.market import Price
from app.models.portfolio import Account, Instrument, Portfolio
from app.services import market as market_service
from app.services.corporate_actions import apply_split
from app.services.cost_basis import LedgerEvent, compute_fifo_summary
from app.services.valuation import compute_valuation


@pytest.fixture()
def isolated_db():
    settings = get_settings()
    engine = create_engine(settings.database_url.get_secret_value(), future=True)
    conn = engine.connect()
    trans = conn.begin()
    db = Session(bind=conn, future=True, autoflush=False, expire_on_commit=False)
    try:
        db.commit = db.flush  # type: ignore[method-assign]
        yield db
    finally:
        db.close()
        trans.rollback()
        conn.close()
        engine.dispose()


def _setup_equity_stream(db: Session, *, currency: str = "INR", ticker: str = "TEST"):
    u = User(
        email=f"m0-{uuid.uuid4().hex[:8]}@example.com",
        password_hash="not-a-hash",
        base_currency="INR",
        timezone="Asia/Kolkata",
        is_active=True,
    )
    db.add(u)
    db.flush()
    p = Portfolio(user_id=u.id, name="Main", base_currency="INR", is_default=True)
    db.add(p)
    db.flush()
    acc = Account(
        user_id=u.id,
        portfolio_id=p.id,
        account_type="indian_broker" if currency == "INR" else "us_broker",
        label="Broker",
        currency=currency,
        entry_mode="automatic",
        is_active=True,
    )
    inst = Instrument(
        asset_class="indian_equity" if currency == "INR" else "us_equity",
        name=f"{ticker} Ltd",
        currency=currency,
        exchange="NSE" if currency == "INR" else "NASDAQ",
        ticker=f"{ticker}-{uuid.uuid4().hex[:4]}",
    )
    db.add_all([acc, inst])
    db.flush()
    return u, p, acc, inst


def test_m0_historical_split_preserves_january_valuation(isolated_db: Session):
    db = isolated_db
    settings = get_settings()
    u, _, acc, inst = _setup_equity_stream(db, currency="INR", ticker="SPLIT")

    buy = Transaction(
        user_id=u.id,
        account_id=acc.id,
        instrument_id=inst.id,
        transaction_type="buy",
        trade_date=date(2027, 1, 10),
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        gross_amount=Decimal("1000"),
        currency="INR",
        status="posted",
    )
    db.add(buy)
    db.flush()

    jan_price = Price(
        instrument_id=inst.id,
        price_kind="eod_close",
        value=Decimal("100"),
        currency="INR",
        as_of=datetime(2027, 1, 31, 10, 0, tzinfo=timezone.utc),
        fetched_at=datetime(2027, 1, 31, 11, 0, tzinfo=timezone.utc),
        source="manual_test",
        freshness="eod",
    )
    feb_price = Price(
        instrument_id=inst.id,
        price_kind="eod_close",
        value=Decimal("50"),
        currency="INR",
        as_of=datetime(2027, 2, 20, 10, 0, tzinfo=timezone.utc),
        fetched_at=datetime(2027, 2, 20, 11, 0, tzinfo=timezone.utc),
        source="manual_test",
        freshness="eod",
    )
    db.add_all([jan_price, feb_price])
    db.flush()

    # Apply 2:1 split effective Feb 15
    rep = apply_split(db, u, [buy], Decimal("2"), date(2027, 2, 15))
    assert len(rep) == 1
    assert rep[0].quantity == Decimal("20")
    assert rep[0].unit_price == Decimal("50")
    assert rep[0].gross_amount == Decimal("1000")

    # January valuation MUST remain 10 shares * ₹100 = ₹1,000.00
    val_jan = compute_valuation(db, settings, u, valuation_date=date(2027, 1, 31))
    assert val_jan.total_inr == Decimal("1000.0000")
    assert val_jan.positions[0].quantity == Decimal("10")

    # February post-split valuation MUST be 20 shares * ₹50 = ₹1,000.00
    val_feb = compute_valuation(db, settings, u, valuation_date=date(2027, 2, 20))
    assert val_feb.total_inr == Decimal("1000.0000")
    assert val_feb.positions[0].quantity == Decimal("20")


def test_m0_consecutive_splits(isolated_db: Session):
    db = isolated_db
    u, _, acc, inst = _setup_equity_stream(db, currency="INR", ticker="CSPLIT")
    buy = Transaction(
        user_id=u.id,
        account_id=acc.id,
        instrument_id=inst.id,
        transaction_type="buy",
        trade_date=date(2026, 1, 5),
        quantity=Decimal("10"),
        unit_price=Decimal("300"),
        gross_amount=Decimal("3000"),
        currency="INR",
        status="posted",
    )
    db.add(buy)
    db.flush()
    rep1 = apply_split(db, u, [buy], Decimal("2"), date(2026, 3, 1))
    rep2 = apply_split(db, u, rep1, Decimal("3"), date(2026, 6, 1))
    assert rep2[0].quantity == Decimal("60")
    assert rep2[0].unit_price == Decimal("50")
    assert rep2[0].gross_amount == Decimal("3000")


def test_m0_missing_fx_produces_incomplete_inr_return(isolated_db: Session):
    db = isolated_db
    settings = get_settings()
    u, _, acc, inst = _setup_equity_stream(db, currency="USD", ticker="USFX")

    db.add_all([
        Transaction(
            user_id=u.id, account_id=acc.id, instrument_id=inst.id,
            transaction_type="buy", trade_date=date(2027, 1, 5),
            quantity=Decimal("1"), unit_price=Decimal("100"),
            gross_amount=Decimal("100"), currency="USD", status="posted",
        ),
        Transaction(
            user_id=u.id, account_id=acc.id, instrument_id=inst.id,
            transaction_type="sell", trade_date=date(2027, 1, 15),
            quantity=Decimal("1"), unit_price=Decimal("110"),
            gross_amount=Decimal("110"), currency="USD", status="posted",
        ),
    ])
    db.flush()

    fifo = compute_fifo_summary([
        LedgerEvent(date(2027, 1, 5), "buy", Decimal("1"), Decimal("100")),
        LedgerEvent(date(2027, 1, 15), "sell", Decimal("1"), Decimal("110")),
    ])
    assert fifo.realized_pnl_native == Decimal("10")

    val = compute_valuation(db, settings, u, valuation_date=date(2027, 1, 20))
    assert val.return_is_partial is True
    assert len(val.unconverted_returns) == 1
    assert val.unconverted_returns[0].currency == "USD"
    assert val.unconverted_returns[0].realized_pnl_native == Decimal("10.0000")


def test_m0_single_flight_refresh_prevents_duplicates(isolated_db: Session):
    db = isolated_db
    settings = get_settings()
    u, _, _, _ = _setup_equity_stream(db)
    lock = market_service._user_refresh_lock(u.id)
    assert lock.acquire(blocking=False) is True
    try:
        with pytest.raises(AppError) as exc:
            market_service.refresh_market(db, settings, u)
        assert exc.value.status_code == 409
        assert exc.value.code == "refresh_in_progress"
    finally:
        lock.release()


def test_m0_production_config_rejects_unsafe_flags():
    base = {
        "DWORTH_DATABASE_URL": "postgresql+psycopg://dworth_app:x@127.0.0.1:5432/dworth",
        "app_env": "production",
        "frontend_origin": "https://dworth.example.com",
    }
    with pytest.raises(ValidationError):
        Settings(**base, skip_auth=True, cookie_secure=True, fixture_mode=False)
    with pytest.raises(ValidationError):
        Settings(**base, skip_auth=False, cookie_secure=False, fixture_mode=False)
    with pytest.raises(ValidationError):
        Settings(**base, skip_auth=False, cookie_secure=True, fixture_mode=True)
