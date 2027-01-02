"""Add dedicated least-privilege logical backup and restore roles.

Revision ID: 0002_d020_backup_restore_roles
Revises: 0001_phase1_baseline
Create Date: 2026-12-29
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0002_d020_backup_restore_roles"
down_revision: Union[str, None] = "0001_phase1_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # Role credentials are intentionally not managed here. Provision passwords
    # (if password authentication is used) through the operator's secret store.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dworth_backup') THEN
                EXECUTE 'CREATE ROLE dworth_backup LOGIN NOSUPERUSER NOCREATEDB '
                        'NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dworth_restore') THEN
                EXECUTE 'CREATE ROLE dworth_restore LOGIN CREATEDB NOSUPERUSER '
                        'NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
            END IF;

            -- Existing cluster roles are not demoted, detached, or reassigned.
            -- Fail closed on unsafe attributes/memberships; CREATEDB is the one
            -- explicit restore-role privilege approved by the operator.
            IF EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = 'dworth_backup'
                  AND (NOT rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole
                       OR rolinherit OR rolreplication OR rolbypassrls)
            ) THEN
                RAISE EXCEPTION
                    'pre-existing dworth_backup role has incompatible attributes';
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = 'dworth_restore'
                  AND (NOT rolcanlogin OR rolsuper OR NOT rolcreatedb OR rolcreaterole
                       OR rolinherit OR rolreplication OR rolbypassrls)
            ) THEN
                RAISE EXCEPTION
                    'pre-existing dworth_restore role has incompatible attributes';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_auth_members AS membership
                WHERE membership.member IN (
                    SELECT oid FROM pg_roles
                    WHERE rolname IN ('dworth_backup', 'dworth_restore')
                ) OR (
                    membership.roleid IN (
                        SELECT oid FROM pg_roles
                        WHERE rolname IN ('dworth_backup', 'dworth_restore')
                    )
                    -- PostgreSQL 16+ / managed Neon automatically grants ADMIN
                    -- ownership of a newly created role to current_user; reject
                    -- any other membership or non-admin grant.
                    AND NOT (
                        membership.member = (
                            SELECT oid FROM pg_roles WHERE rolname = current_user
                        )
                        AND membership.admin_option
                    )
                )
            ) THEN
                RAISE EXCEPTION
                    'backup/restore roles have role memberships; resolve them before migration';
            END IF;

            -- These role names must not own source/live objects. Restore-created
            -- databases in other databases are expected to be owned by restore.
            IF EXISTS (
                SELECT 1
                FROM pg_shdepend AS dependency
                WHERE dependency.refclassid = 'pg_authid'::regclass
                  AND dependency.refobjid IN (
                      SELECT oid FROM pg_roles
                      WHERE rolname IN ('dworth_backup', 'dworth_restore')
                  )
                  AND dependency.deptype = 'o'
                  AND dependency.dbid = (
                      SELECT oid FROM pg_database WHERE datname = current_database()
                  )
            ) OR EXISTS (
                SELECT 1 FROM pg_database
                WHERE datname = current_database()
                  AND datdba IN (
                      SELECT oid FROM pg_roles
                      WHERE rolname IN ('dworth_backup', 'dworth_restore')
                  )
            ) THEN
                RAISE EXCEPTION
                    'backup/restore roles own objects in the current database; resolve before migration';
            END IF;
        END
        $$;
        """
    )

    # Database ACLs are local to the source/application database. PUBLIC's
    # existing TEMP grant is left unchanged; temp tables do not write persistent
    # source data. Restore receives no explicit CONNECT grant here.
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format(
                'REVOKE ALL PRIVILEGES ON DATABASE %I FROM dworth_backup, dworth_restore',
                current_database()
            );
            EXECUTE format(
                'GRANT CONNECT ON DATABASE %I TO dworth_backup',
                current_database()
            );
        END
        $$;
        """
    )

    op.execute("REVOKE ALL ON SCHEMA public FROM dworth_backup, dworth_restore")
    op.execute("GRANT USAGE ON SCHEMA public TO dworth_backup")

    # pg_dump needs table contents and sequence state; backup receives no
    # persistent write, TRUNCATE, REFERENCES, TRIGGER, or schema DDL privilege.
    op.execute(
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM dworth_backup, dworth_restore"
    )
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO dworth_backup")
    op.execute(
        "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM dworth_backup, dworth_restore"
    )
    op.execute("GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO dworth_backup")

    # Alembic runs as the schema owner; future owner-created objects remain
    # dump-readable while dworth_restore receives no default table grants.
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE ALL ON TABLES FROM dworth_backup, dworth_restore"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT ON TABLES TO dworth_backup"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE ALL ON SEQUENCES FROM dworth_backup, dworth_restore"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT ON SEQUENCES TO dworth_backup"
    )


def downgrade() -> None:
    # Cluster-global roles, their passwords, and their CREATEDB attribute may
    # be in use by an operator or own restored databases. Retain them and the
    # scoped grants rather than deleting roles or breaking existing backups.
    # In particular, CREATEDB intentionally remains after downgrade.
    pass
