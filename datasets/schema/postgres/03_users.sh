#!/bin/bash
# 読み取り専用ユーザー semcat_ro と Analytics Labs のカタログストア用DBを作る
set -euo pipefail
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d ec_db <<SQL
CREATE ROLE semcat_ro LOGIN PASSWORD '${SEMCAT_RO_PASSWORD}';
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE ec_db TO semcat_ro;
GRANT USAGE ON SCHEMA public TO semcat_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO semcat_ro;
ALTER ROLE semcat_ro SET default_transaction_read_only = on;
ALTER ROLE semcat_ro SET statement_timeout = '30s';
ALTER ROLE semcat_ro CONNECTION LIMIT 8;

CREATE ROLE labs_catalog LOGIN PASSWORD '${LABS_CATALOG_PASSWORD}';
CREATE DATABASE labs_catalog OWNER labs_catalog;
REVOKE CONNECT ON DATABASE labs_catalog FROM PUBLIC;
REVOKE CONNECT ON DATABASE ec_db FROM PUBLIC;
GRANT CONNECT ON DATABASE ec_db TO semcat_ro;
SQL
