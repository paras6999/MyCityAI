#!/bin/sh
# Creates deploy/.env with random secrets for this VM. Run once on the server from the repo root:
#   sh deploy/make-env.sh
set -e
cd "$(dirname "$0")"
if [ -f .env ]; then echo "deploy/.env already exists - not touching it"; exit 0; fi
ip=$(curl -s -H "Metadata-Flavor: Google" \
  "http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip" \
  || curl -s https://api.ipify.org)
host="$(echo "$ip" | tr . -).sslip.io"
rand() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
staff=$(rand 12)
sed -e "s|^PUBLIC_HOST=.*|PUBLIC_HOST=$host|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 32)|" \
    -e "s|^JWT_SECRET=.*|JWT_SECRET=$(rand 48)|" \
    -e "s|^SEED_STAFF_PASSWORD=.*|SEED_STAFF_PASSWORD=$staff|" \
    -e "s|^SENSOR_API_KEY=.*|SENSOR_API_KEY=$(rand 32)|" \
    -e "s|^BRIDGE_API_KEY=.*|BRIDGE_API_KEY=$(rand 32)|" \
    .env.example > .env
chmod 600 .env
echo "Wrote deploy/.env"
echo "  Dashboard:   https://$host"
echo "  Citizen web: https://app.$host"
echo "  Staff password (all seeded logins): $staff"
