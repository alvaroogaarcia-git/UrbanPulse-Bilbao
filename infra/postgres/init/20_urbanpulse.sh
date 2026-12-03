#!/usr/bin/env bash
# UrbanPulse Bilbao — database bootstrap (runs once, on an empty data volume).
# Creates one role + one database per service (database-per-service pattern),
# enables PostGIS in mobility_db and creates every table and index.
set -euo pipefail

: "${USERS_DB_PASSWORD:?USERS_DB_PASSWORD must be set}"
: "${MOBILITY_DB_PASSWORD:?MOBILITY_DB_PASSWORD must be set}"

SQL_DIR="/docker-entrypoint-initdb.d/sql"
PSQL=(psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --no-password)

echo "[urbanpulse] creating roles and databases"
"${PSQL[@]}" --dbname "$POSTGRES_DB" \
  -v users_pw="$USERS_DB_PASSWORD" \
  -v mobility_pw="$MOBILITY_DB_PASSWORD" <<'EOSQL'
CREATE ROLE users_svc    LOGIN PASSWORD :'users_pw';
CREATE ROLE mobility_svc LOGIN PASSWORD :'mobility_pw';
CREATE DATABASE users_db    OWNER users_svc;
CREATE DATABASE mobility_db OWNER mobility_svc;
REVOKE ALL ON DATABASE users_db    FROM PUBLIC;
REVOKE ALL ON DATABASE mobility_db FROM PUBLIC;
GRANT CONNECT ON DATABASE users_db    TO users_svc;
GRANT CONNECT ON DATABASE mobility_db TO mobility_svc;
EOSQL

echo "[urbanpulse] users_db schema"
"${PSQL[@]}" --dbname users_db -f "$SQL_DIR/users_db.sql"

echo "[urbanpulse] mobility_db schema (PostGIS)"
"${PSQL[@]}" --dbname mobility_db -c "CREATE EXTENSION IF NOT EXISTS postgis;"
"${PSQL[@]}" --dbname mobility_db -f "$SQL_DIR/mobility_db.sql"

echo "[urbanpulse] done"
