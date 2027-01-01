from __future__ import annotations

import os
import uuid

import psycopg
import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from tests.conftest import TEST_OWNER_URL, alembic_config


_OWNER_URL = make_url(TEST_OWNER_URL)
_TEST_DATABASE = (_OWNER_URL.database or "").lower()
if not (_TEST_DATABASE == "dworth_test" or _TEST_DATABASE.startswith("dworth_test_")):
    raise RuntimeError("backup-role tests require an isolated dworth_test database")


def _role_url(role: str, env_name: str):
    """Use externally provisioned test credentials, or local passwordless auth."""
    configured = os.environ.get(env_name, "").strip()
    if configured:
        url = make_url(configured)
    else:
        # Do not copy the migration owner's password into backup/restore URLs.
        url = _OWNER_URL.set(username=role, password=None)
    if (url.database or "").lower() != _TEST_DATABASE:
        raise RuntimeError("backup-role connection must target the isolated test database")
    return url


def _engine(role: str, env_name: str):
    return create_engine(_role_url(role, env_name), future=True)


def _role_attributes(conn, role: str) -> tuple[bool, ...]:
    return tuple(
        conn.execute(
            text(
                "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                "rolinherit, rolreplication, rolbypassrls "
                "FROM pg_roles WHERE rolname = :role"
            ),
            {"role": role},
        ).one()
    )


def _assert_no_role_memberships(conn, role: str) -> None:
    memberships = conn.execute(
        text(
            "SELECT count(*) FROM pg_auth_members membership "
            "JOIN pg_roles target ON target.oid = membership.roleid "
            "JOIN pg_roles member ON member.oid = membership.member "
            "WHERE target.rolname = :role OR member.rolname = :role"
        ),
        {"role": role},
    ).scalar_one()
    assert memberships == 0


def test_backup_role_is_read_only_for_existing_tables_and_sequences():
    engine = _engine("dworth_backup", "DWORTH_TEST_BACKUP_URL")
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == "dworth_backup"
            assert _role_attributes(conn, "dworth_backup") == (
                True, False, False, False, False, False, False
            )
            _assert_no_role_memberships(conn, "dworth_backup")
            assert conn.execute(
                text("SELECT has_schema_privilege(current_user, 'public', 'USAGE')")
            ).scalar_one()
            assert not conn.execute(
                text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
            ).scalar_one()
            assert not conn.execute(
                text("SELECT has_database_privilege(current_user, current_database(), 'CREATE')")
            ).scalar_one()

            tables = conn.execute(
                text(
                    "SELECT relation.oid::regclass::text "
                    "FROM pg_class relation "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'public' "
                    "AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')"
                )
            ).scalars().all()
            assert tables
            for table in tables:
                assert conn.execute(
                    text("SELECT has_table_privilege(current_user, :table_name, 'SELECT')"),
                    {"table_name": table},
                ).scalar_one(), table
                for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"):
                    assert not conn.execute(
                        text("SELECT has_table_privilege(current_user, :table_name, :privilege)"),
                        {"table_name": table, "privilege": privilege},
                    ).scalar_one(), (table, privilege)

            sequences = conn.execute(
                text(
                    "SELECT sequence.oid::regclass::text "
                    "FROM pg_class sequence "
                    "JOIN pg_namespace namespace ON namespace.oid = sequence.relnamespace "
                    "WHERE namespace.nspname = 'public' AND sequence.relkind = 'S'"
                )
            ).scalars().all()
            for sequence in sequences:
                assert conn.execute(
                    text("SELECT has_sequence_privilege(current_user, :sequence_name, 'SELECT')"),
                    {"sequence_name": sequence},
                ).scalar_one(), sequence
                for privilege in ("USAGE", "UPDATE"):
                    assert not conn.execute(
                        text("SELECT has_sequence_privilege(current_user, :sequence_name, :privilege)"),
                        {"sequence_name": sequence, "privilege": privilege},
                    ).scalar_one(), (sequence, privilege)

            # Confirm PostgreSQL rejects persistent writes, not just privilege metadata.
            denied_statements = (
                "INSERT INTO public.audit_log "
                "(id, actor, entity_type, entity_id, action) "
                "VALUES (gen_random_uuid(), 'test', 'test', gen_random_uuid(), 'test')",
                "UPDATE public.users SET email = email WHERE false",
                "DELETE FROM public.users WHERE false",
                "TRUNCATE public.audit_log",
            )
            for statement in denied_statements:
                with pytest.raises(DBAPIError):
                    conn.execute(text(statement))
                conn.rollback()

            assert conn.execute(text("SELECT count(*) FROM public.users")).scalar_one() >= 0

            # The migration leaves the established application grants unchanged.
            assert conn.execute(
                text("SELECT has_table_privilege('dworth_app', 'public.users', 'UPDATE')")
            ).scalar_one()
            assert conn.execute(
                text("SELECT has_table_privilege('dworth_app', 'public.audit_log', 'INSERT')")
            ).scalar_one()
            assert not conn.execute(
                text("SELECT has_table_privilege('dworth_app', 'public.audit_log', 'UPDATE')")
            ).scalar_one()
    finally:
        engine.dispose()


def test_restore_role_has_no_source_data_access_and_owns_an_isolated_target():
    source_engine = _engine("dworth_restore", "DWORTH_TEST_RESTORE_URL")
    restore_url = _role_url("dworth_restore", "DWORTH_TEST_RESTORE_URL")
    target_db = f"dworth_restore_test_{uuid.uuid4().hex[:12]}"
    maintenance_engine = create_engine(restore_url.set(database="postgres"), future=True)
    target_engine = None
    try:
        with source_engine.connect() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == "dworth_restore"
            assert _role_attributes(conn, "dworth_restore") == (
                True, False, True, False, False, False, False
            )
            _assert_no_role_memberships(conn, "dworth_restore")
            assert not conn.execute(
                text("SELECT has_database_privilege(current_user, current_database(), 'CREATE')")
            ).scalar_one()
            assert not conn.execute(
                text("SELECT has_schema_privilege(current_user, 'public', 'USAGE')")
            ).scalar_one()
            assert not conn.execute(
                text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
            ).scalar_one()

            tables = conn.execute(
                text(
                    "SELECT relation.oid "
                    "FROM pg_class relation "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'public' "
                    "AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')"
                )
            ).scalars().all()
            assert tables
            for table_oid in tables:
                for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                    assert not conn.execute(
                        text("SELECT has_table_privilege(current_user, CAST(:object_oid AS oid), :privilege)"),
                        {"object_oid": table_oid, "privilege": privilege},
                    ).scalar_one(), (table_oid, privilege)

            sequences = conn.execute(
                text(
                    "SELECT sequence.oid "
                    "FROM pg_class sequence "
                    "JOIN pg_namespace namespace ON namespace.oid = sequence.relnamespace "
                    "WHERE namespace.nspname = 'public' AND sequence.relkind = 'S'"
                )
            ).scalars().all()
            for sequence_oid in sequences:
                for privilege in ("SELECT", "USAGE", "UPDATE"):
                    assert not conn.execute(
                        text("SELECT has_sequence_privilege(current_user, CAST(:object_oid AS oid), :privilege)"),
                        {"object_oid": sequence_oid, "privilege": privilege},
                    ).scalar_one(), (sequence_oid, privilege)

            # Some clusters grant TEMP to PUBLIC. It remains session-local and
            # is not persistent table/sequence write access; the migration does
            # not alter this shared database privilege.

        # CREATEDB permits a separate template0 target. Restored objects created
        # by this role belong to dworth_restore until explicitly reconciled.
        with maintenance_engine.connect() as conn:
            conn = conn.execution_options(isolation_level="AUTOCOMMIT")
            conn.exec_driver_sql(f'CREATE DATABASE "{target_db}" TEMPLATE template0')

        target_engine = create_engine(restore_url.set(database=target_db), future=True)
        with target_engine.begin() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == "dworth_restore"
            assert conn.execute(
                text(
                    "SELECT pg_get_userbyid(datdba) FROM pg_database "
                    "WHERE datname = current_database()"
                )
            ).scalar_one() == "dworth_restore"
            schema_name = f"_restore_probe_{uuid.uuid4().hex}"
            conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))
            conn.execute(text(f'CREATE TABLE "{schema_name}".probe (id integer PRIMARY KEY)'))
            assert not conn.execute(
                text("SELECT has_table_privilege('dworth_app', :table_name, 'SELECT')"),
                {"table_name": f'"{schema_name}".probe'},
            ).scalar_one()
            conn.execute(text(f'GRANT USAGE ON SCHEMA "{schema_name}" TO dworth_app'))
            conn.execute(
                text(
                    f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{schema_name}".probe '
                    "TO dworth_app"
                )
            )
            assert conn.execute(
                text("SELECT has_table_privilege('dworth_app', :table_name, 'UPDATE')"),
                {"table_name": f'"{schema_name}".probe'},
            ).scalar_one()
            owner = conn.execute(
                text(
                    "SELECT pg_get_userbyid(class.relowner) "
                    "FROM pg_class class JOIN pg_namespace namespace "
                    "ON namespace.oid = class.relnamespace "
                    "WHERE namespace.nspname = :schema AND class.relname = 'probe'"
                ),
                {"schema": schema_name},
            ).scalar_one()
            assert owner == "dworth_restore"
    finally:
        if target_engine is not None:
            target_engine.dispose()
        with maintenance_engine.connect() as conn:
            conn = conn.execution_options(isolation_level="AUTOCOMMIT")
            conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{target_db}" WITH (FORCE)')
        maintenance_engine.dispose()
        source_engine.dispose()


def test_migration_upgrade_downgrade_keeps_roles_and_existing_data_safe():
    """Validate revision round-trip in a disposable, uniquely named test DB."""
    owner_url = make_url(TEST_OWNER_URL)
    admin_kwargs = {
        "host": owner_url.host,
        "port": owner_url.port or 5432,
        "user": owner_url.username,
        "dbname": "postgres",
    }
    if owner_url.password:
        admin_kwargs["password"] = owner_url.password
    temp_db = f"dworth_role_test_{uuid.uuid4().hex[:12]}"
    temp_url = owner_url.set(database=temp_db).render_as_string(hide_password=False)
    previous = os.environ.get("DWORTH_OWNER_DATABASE_URL")
    try:
        with psycopg.connect(**admin_kwargs) as conn:
            conn.autocommit = True
            conn.execute(f'CREATE DATABASE "{temp_db}"')

        os.environ["DWORTH_OWNER_DATABASE_URL"] = temp_url
        cfg = alembic_config()
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0001_phase1_baseline")

        engine = create_engine(temp_url, future=True)
        try:
            with engine.connect() as conn:
                roles = conn.execute(
                    text("SELECT rolname FROM pg_roles WHERE rolname IN ('dworth_backup', 'dworth_restore')")
                ).scalars().all()
                assert set(roles) == {"dworth_backup", "dworth_restore"}
                assert conn.execute(
                    text("SELECT rolcreatedb FROM pg_roles WHERE rolname = 'dworth_restore'")
                ).scalar_one()
                assert conn.execute(text("SELECT to_regclass('public.users') IS NOT NULL")).scalar_one()
                assert conn.execute(
                    text("SELECT has_schema_privilege('dworth_backup', 'public', 'USAGE')")
                ).scalar_one()
        finally:
            engine.dispose()

        # Re-upgrade over retained roles must remain idempotent and restore the
        # grants for objects that are recreated by the baseline revision.
        command.upgrade(cfg, "head")
        engine = create_engine(temp_url, future=True)
        try:
            probe_table = f"_backup_default_probe_{uuid.uuid4().hex}"
            with engine.begin() as conn:
                assert conn.execute(
                    text("SELECT has_table_privilege('dworth_backup', 'public.users', 'SELECT')")
                ).scalar_one()
                assert not conn.execute(
                    text("SELECT has_table_privilege('dworth_backup', 'public.users', 'UPDATE')")
                ).scalar_one()
                conn.execute(text(f'CREATE TABLE public."{probe_table}" (id integer)'))
                assert conn.execute(
                    text("SELECT has_table_privilege('dworth_backup', :table_name, 'SELECT')"),
                    {"table_name": f"public.{probe_table}"},
                ).scalar_one()
                assert not conn.execute(
                    text("SELECT has_table_privilege('dworth_backup', :table_name, 'INSERT')"),
                    {"table_name": f"public.{probe_table}"},
                ).scalar_one()
                conn.execute(text(f'DROP TABLE public."{probe_table}"'))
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
