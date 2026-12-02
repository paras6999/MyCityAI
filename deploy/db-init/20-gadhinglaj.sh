#!/bin/sh
# Runs once, when the database volume is created: the database of the second council on this VM
# (Gadhinglaj Nagar Parishad, service backend-gdj). On an existing VM create it by hand:
#   docker compose ... exec db psql -U mycity -d postgres -c "CREATE DATABASE mycity_gadhinglaj OWNER mycity"
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<EOSQL
CREATE DATABASE mycity_gadhinglaj OWNER mycity;
REVOKE CONNECT ON DATABASE mycity_gadhinglaj FROM PUBLIC;
EOSQL
