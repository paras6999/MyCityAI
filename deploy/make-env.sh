#!/bin/sh
# Creates deploy/.env (municipal) and deploy/police.env (police) with random secrets for this VM.
# Run once on the server from the repo root:   sh deploy/make-env.sh
set -e
cd "$(dirname "$0")"
if [ -f .env ]; then echo "deploy/.env already exists - not touching it"; exit 0; fi
ip=$(curl -s -H "Metadata-Flavor: Google" \
  "http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip" \
  || curl -s https://api.ipify.org)
host="$(echo "$ip" | tr . -).sslip.io"
rand() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
staff=$(rand 12)
police=$(rand 12)
bridge=$(rand 32)
sed -e "s|^PUBLIC_HOST=.*|PUBLIC_HOST=$host|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 32)|" \
    -e "s|^POLICE_DB_PASSWORD=.*|POLICE_DB_PASSWORD=$(rand 32)|" \
    -e "s|^JWT_SECRET=.*|JWT_SECRET=$(rand 48)|" \
    -e "s|^SEED_STAFF_PASSWORD=.*|SEED_STAFF_PASSWORD=$staff|" \
    -e "s|^SENSOR_API_KEY=.*|SENSOR_API_KEY=$(rand 32)|" \
    -e "s|^BRIDGE_API_KEY=.*|BRIDGE_API_KEY=$bridge|" \
    .env.example > .env
chmod 600 .env

# Police secrets: a separate file that only the police container reads.
cams="CAM-01|Kagal S.T. Stand|16.579176|74.312935|sample_cameras/3148319_cars_stuck_in_traffic_640x360.mp4"
cams="$cams;CAM-02|NH48 / Kolhapur Road junction|16.581703|74.310971|sample_cameras/27077352_indian_traffic_view_640x360.mp4"
cams="$cams;CAM-03|Bazar Line Road|16.576245|74.314668|sample_cameras/29199241_busy_intersection_640x360.mp4"
cams="$cams;CAM-04|Kolhapur Road, Kagal|16.566379|74.316505|sample_cameras/3974558_wrecked_car_street_640x360.mp4"
{
  echo "APP_ENV=production"
  echo "JWT_SECRET=$(rand 48)"
  echo "SEED_PASSWORD=$police"
  echo "EVIDENCE_KEY=$(head -c 32 /dev/urandom | base64)"
  echo "EVIDENCE_RETENTION_DAYS=30"
  echo "BRIDGE_SECRET=$bridge"
  echo "ANALYTICS_ENABLED=true"
  echo "ANALYTICS_FPS=1"
  echo "ACCIDENT_MODEL=models/accident-yolov8n.pt"
  echo "ACCIDENT_CAMERAS=CAM-04"
  echo "ACCIDENT_THRESHOLD=0.6"
  echo "ALERT_COOLDOWN_MINUTES=20"
  echo "CAMERAS=$cams"
} > police.env
chmod 600 police.env

echo "Wrote deploy/.env and deploy/police.env"
echo "  Dashboard:   https://$host"
echo "  Citizen web: https://app.$host"
echo "  Police:      https://police.$host"
echo "  Staff password (all seeded municipal logins): $staff"
echo "  Police password (operator, operator2, supervisor, padmin): $police"
