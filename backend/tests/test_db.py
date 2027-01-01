from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.ingestion import SyncRun
from tests.conftest import TEST_APP_URL, TEST_OWNER_URL, alembic_config


def _engine(url: str):
    return create_engine(url, future=True, connect_args={"options": "-c timezone=utc"})


def test_numeric_column_scales_match_d017():
    engine = _engine(TEST_APP_URL)
    expected = {
        ("manual_valuations", "value_amount"): (20, 4),
        ("manual_valuations", "quantity"): (24, 8),
        ("transactions", "quantity"): (24, 8),
        ("transactions", "unit_price"): (20, 6),
        ("transactions", "gross_amount"): (20, 4),
        ("transactions", "fees_amount"): (20, 4),
        ("transactions", "taxes_amount"): (20, 4),
        ("transactions", "net_amount"): (20, 4),
        ("prices", "value"): (20, 6),
        ("fx_rates", "rate"): (24, 10),
        ("position_snapshots", "quantity"): (24, 8),
        ("position_snapshots", "market_value"): (20, 4),
        ("position_snapshots", "reported_cost_basis"): (20, 4),
    }
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale "
                    "FROM information_schema.columns WHERE table_schema = 'public' "
                    "AND data_type = 'numeric'"
                )
            ).all()
        actual = {
            (r.table_name, r.column_name): (r.numeric_precision, r.numeric_scale)
            for r in rows
        }
        for key, value in expected.items():
            assert actual.get(key) == value, (
                f"{key}: expected {value}, got {actual.get(key)}"
            )
        # No float/real/double columns exist anywhere in the schema.
        with engine.connect() as conn:
            float_cols = conn.execute(
                text(
                    "SELECT table_name, column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema='public' AND data_type IN ('real','double precision')"
                )
            ).all()
        assert float_cols == []
    finally:
        engine.dispose()


def test_database_constraints_enforced():
    engine = _engine(TEST_OWNER_URL)
    try:
        with engine.connect() as conn:
            trans = conn.begin()
            try:
                user_id = uuid.uuid4()
                conn.execute(
                    text(
                        "INSERT INTO users (id, email, password_hash) VALUES (:id, 'constraint@example.com', 'x')"
                    ),
                    {"id": user_id},
                )
                portfolio_id = uuid.uuid4()
                conn.execute(
                    text(
                        "INSERT INTO portfolios (id, user_id, name) VALUES (:id, :uid, 'P')"
                    ),
                    {"id": portfolio_id, "uid": user_id},
                )
                # Manual entry mode forbidden for a market-security account type.
                bad_account_id = uuid.uuid4()
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "INSERT INTO accounts (id, user_id, portfolio_id, account_type, label, currency, entry_mode) "
                                "VALUES (:id, :uid, :pid, 'indian_broker', 'Bad', 'INR', 'manual')"
                            ),
                            {"id": bad_account_id, "uid": user_id, "pid": portfolio_id},
                        )
                # Good manual account.
                account_id = uuid.uuid4()
                conn.execute(
                    text(
                        "INSERT INTO accounts (id, user_id, portfolio_id, account_type, label, currency, entry_mode) "
                        "VALUES (:id, :uid, :pid, 'cash', 'Cash', 'INR', 'manual')"
                    ),
                    {"id": account_id, "uid": user_id, "pid": portfolio_id},
                )
                # Manual valuation source_kind/freshness fixed by DB checks.
                for bad_source, bad_freshness in (
                    ("MARKET", "manual"),
                    ("MANUAL", "eod"),
                ):
                    with pytest.raises(IntegrityError):
                        with conn.begin_nested():
                            conn.execute(
                                text(
                                    "INSERT INTO manual_valuations (id, user_id, account_id, valuation_date, value_amount, currency, source_kind, freshness, entered_by) "
                                    "VALUES (:id, :uid, :aid, '2026-12-29', 10, 'INR', :src, :fresh, :uid)"
                                ),
                                {
                                    "id": uuid.uuid4(),
                                    "uid": user_id,
                                    "aid": account_id,
                                    "src": bad_source,
                                    "fresh": bad_freshness,
                                },
                            )
                # Negative FX rate rejected.
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "INSERT INTO fx_rates (id, base_currency, quote_currency, rate, as_of, fetched_at, source, freshness) "
                                "VALUES (:id, 'USD', 'INR', -1, '2026-12-29', now(), 'fixture', 'eod')"
                            ),
                            {"id": uuid.uuid4()},
                        )
            finally:
                trans.rollback()
    finally:
        engine.dispose()


def test_audit_triggers_block_mutation_even_for_owner():
    engine = _engine(TEST_OWNER_URL)
    audit_id = uuid.uuid4()
    try:
        with engine.connect() as conn:
            trans = conn.begin()
            try:
                conn.execute(
                    text(
                        "INSERT INTO audit_log (id, actor, entity_type, entity_id, action) "
                        "VALUES (:id, 'test', 'entity', :eid, 'test.event')"
                    ),
                    {"id": audit_id, "eid": uuid.uuid4()},
                )
                for statement in (
                    "UPDATE audit_log SET action = 'tampered' WHERE id = :id",
                    "DELETE FROM audit_log WHERE id = :id",
                ):
                    with pytest.raises(Exception) as exc:
                        with conn.begin_nested():
                            conn.execute(text(statement), {"id": audit_id})
                    assert "append-only" in str(exc.value)
                with pytest.raises(Exception) as exc:
                    with conn.begin_nested():
                        conn.execute(text("TRUNCATE TABLE audit_log"))
                assert "append-only" in str(exc.value)
            finally:
                trans.rollback()
    finally:
        engine.dispose()


def test_runtime_role_cannot_mutate_audit_log_or_run_ddl():
    engine = _engine(TEST_APP_URL)
    try:
        with engine.connect() as conn:
            role = conn.execute(
                text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user"
                )
            ).one()
            assert tuple(role) == (False, False, False)
            conn.rollback()
            for statement in (
                "UPDATE audit_log SET action = 'x'",
                "DELETE FROM audit_log",
                "TRUNCATE audit_log",
                "CREATE TABLE public.evil (id int)",
                "ALTER TABLE public.users ADD COLUMN evil text",
                "DROP TABLE public.audit_log",
            ):
                conn.rollback()
                with pytest.raises(ProgrammingError):
                    conn.execute(text(statement))
                conn.rollback()
            # SELECT and INSERT on audit_log are granted to the runtime role.
            conn.rollback()
            conn.execute(
                text(
                    "INSERT INTO audit_log (id, actor, entity_type, entity_id, action) "
                    "VALUES (:id, 'runtime', 'entity', :eid, 'runtime.insert')"
                ),
                {"id": uuid.uuid4(), "eid": uuid.uuid4()},
            )
            count = conn.execute(text("SELECT count(*) FROM audit_log")).scalar_one()
            assert count >= 1
            conn.rollback()
    finally:
        engine.dispose()


def test_runtime_settings_never_contain_owner_credentials():
    field_names = set(Settings.model_fields.keys())
    assert not any("owner" in name.lower() for name in field_names)
    assert not any("migrat" in name.lower() for name in field_names)
    settings = Settings(
        app_env="development",
        cookie_secure=False,
        frontend_origin="http://localhost:3000",
    )
    dumped = settings.model_dump_json()
    assert "dworth_owner" not in dumped
    assert "OWNER_DATABASE_URL" not in dumped
    # Alembic env is the only place that reads the owner credential.
    alembic_env = (
        Path(__file__).resolve().parents[1] / "alembic" / "env.py"
    ).read_text(encoding="utf-8")
    assert "DWORTH_OWNER_DATABASE_URL" in alembic_env
    assert not hasattr(settings, "owner_database_url")


def test_single_running_sync_unique_index_enforced(db_engine):
    """The partial unique index allows only one running run per provider/scope/account."""
    from sqlalchemy.orm import sessionmaker

    engine = _engine(TEST_APP_URL)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    ids: list[uuid.UUID] = []
    scope = "fx"
    try:
        db1 = factory()
        run1 = SyncRun(
            provider_code="fixture", scope=scope, trigger="manual", status="running"
        )
        db1.add(run1)
        db1.commit()
        ids.append(run1.id)
        db1.close()

        db2 = factory()
        dup = SyncRun(
            provider_code="fixture", scope=scope, trigger="scheduled", status="running"
        )
        db2.add(dup)
        with pytest.raises(IntegrityError):
            db2.commit()
        db2.rollback()
        db2.close()

        # A different scope is allowed concurrently.
        db3 = factory()
        other = SyncRun(
            provider_code="fixture", scope="nav", trigger="manual", status="running"
        )
        db3.add(other)
        db3.commit()
        ids.append(other.id)
        db3.close()
    finally:
        with engine.begin() as conn:
            for run_id in ids:
                conn.execute(
                    text("DELETE FROM sync_runs WHERE id = :id"), {"id": run_id}
                )
        engine.dispose()


def test_alembic_upgrade_downgrade_roundtrip_on_fresh_database():
    """Fresh DB: upgrade -> downgrade -> upgrade succeeds, triggers/roles installed."""
    import psycopg

    owner_url = make_url(TEST_OWNER_URL)
    admin_kwargs = {
        "host": owner_url.host,
        "port": owner_url.port or 5432,
        "user": owner_url.username,
        "dbname": "postgres",
    }
    if owner_url.password:
        admin_kwargs["password"] = owner_url.password
    temp_db = f"dworth_mig_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(**admin_kwargs) as conn:
        conn.autocommit = True
        conn.execute(f'CREATE DATABASE "{temp_db}"')

    temp_url = TEST_OWNER_URL.rsplit("/", 1)[0] + f"/{temp_db}"
    previous = os.environ.get("DWORTH_OWNER_DATABASE_URL")
    os.environ["DWORTH_OWNER_DATABASE_URL"] = temp_url
    cfg = alembic_config()
    try:
        command.upgrade(cfg, "head")
        engine = _engine(temp_url)
        try:
            with engine.connect() as conn:
                tables = {
                    row[0]
                    for row in conn.execute(
                        text(
                            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
                        )
                    ).all()
                }
                expected = {
                    "users",
                    "user_sessions",
                    "portfolios",
                    "accounts",
                    "instruments",
                    "instrument_provider_refs",
                    "data_providers",
                    "provider_account_links",
                    "transactions",
                    "position_snapshots",
                    "prices",
                    "fx_rates",
                    "manual_valuations",
                    "sync_runs",
                    "ingestion_records",
                    "audit_log",
                }
                assert expected <= tables
                triggers = {
                    row[0]
                    for row in conn.execute(
                        text(
                            "SELECT tgname FROM pg_trigger WHERE tgrelid = 'audit_log'::regclass AND NOT tgisinternal"
                        )
                    ).all()
                }
                assert triggers == {
                    "trg_audit_log_no_update_delete",
                    "trg_audit_log_no_truncate",
                }
                provider_count = conn.execute(
                    text("SELECT count(*) FROM data_providers")
                ).scalar_one()
                assert provider_count == 9
        finally:
            engine.dispose()

        command.downgrade(cfg, "base")
        engine = _engine(temp_url)
        try:
            with engine.connect() as conn:
                remaining = {
                    row[0]
                    for row in conn.execute(
                        text(
                            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
                        )
                    ).all()
                }
                assert "users" not in remaining and "audit_log" not in remaining
        finally:
            engine.dispose()

        # Re-upgrade after downgrade succeeds cleanly.
        command.upgrade(cfg, "head")
        engine = _engine(temp_url)
        try:
            with engine.connect() as conn:
                assert (
                    conn.execute(text("SELECT count(*) FROM users")).scalar_one() == 0
                )
        finally:
            engine.dispose()
    finally:
        if previous is None:
            os.environ.pop("DWORTH_OWNER_DATABASE_URL", None)
        else:
            os.environ["DWORTH_OWNER_DATABASE_URL"] = previous
        with psycopg.connect(**admin_kwargs) as conn:
            conn.autocommit = True
            conn.execute(f'DROP DATABASE IF EXISTS "{temp_db}" WITH (FORCE)')
