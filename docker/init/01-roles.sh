#!/bin/sh
set -eu

# Provision schema-owner and runtime least-privilege roles on initial cluster bootstrap.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v owner_pw="$DWORTH_OWNER_PASSWORD" \
  -v app_pw="$DWORTH_APP_PASSWORD" <<'EOSQL'
SELECT format('CREATE ROLE dworth_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT PASSWORD %L', :'owner_pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dworth_owner')
\gexec

SELECT format('ALTER ROLE dworth_owner WITH PASSWORD %L', :'owner_pw')
\gexec

SELECT format('CREATE ROLE dworth_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD %L', :'app_pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dworth_app')
\gexec

SELECT format('ALTER ROLE dworth_app WITH PASSWORD %L', :'app_pw')
\gexec

ALTER DATABASE dworth OWNER TO dworth_owner;
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname dworth <<'EOSQL'
ALTER SCHEMA public OWNER TO dworth_owner;
EOSQL
