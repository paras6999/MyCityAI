#!/bin/sh
# Runs once, when the database volume is created: a separate role and database for the police
# system, which cannot connect to the municipal database (docs/Rules.md: separate databases).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<EOSQL
CREATE ROLE police LOGIN PASSWORD '${POLICE_DB_PASSWORD}';
CREATE DATABASE mycity_police OWNER police;
REVOKE ALL ON DATABASE mycity_police FROM PUBLIC;
REVOKE CONNECT ON DATABASE mycity_municipal FROM PUBLIC;
EOSQL
