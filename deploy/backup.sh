#!/bin/sh
# Daily database + photo backup (docs/Deploy.md §7, docs/Compliance.md). Run from cron as the VM user:
#   15 2 * * * sh ~/mycityai/deploy/backup.sh >> ~/backups/backup.log 2>&1
# Keeps KEEP_DAYS days on the VM. Copy them off the VM too (Cloud Storage bucket in asia-south1,
# so the records stay in India): set BACKUP_BUCKET=gs://your-bucket in deploy/.env.
set -e
cd "$(dirname "$0")/.."
KEEP_DAYS=${KEEP_DAYS:-30}
dest="$HOME/backups"
stamp=$(date -u +%Y%m%dT%H%MZ)
mkdir -p "$dest"
dc() { docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env "$@"; }

dc exec -T db pg_dump -U mycity -Fc mycity_municipal > "$dest/db-$stamp.dump"
dc exec -T backend tar -cf - -C /data/media . > "$dest/media-$stamp.tar"
sha256sum "$dest/db-$stamp.dump" "$dest/media-$stamp.tar" > "$dest/SHA256-$stamp.txt"
find "$dest" -name 'db-*.dump' -o -name 'media-*.tar' -o -name 'SHA256-*.txt' | while read -r f; do
  [ "$(find "$f" -mtime +"$KEEP_DAYS")" ] && rm -f "$f"
done
bucket=$(grep -s '^BACKUP_BUCKET=' deploy/.env | cut -d= -f2-)
if [ -n "$bucket" ]; then
  gcloud storage cp "$dest/db-$stamp.dump" "$dest/media-$stamp.tar" "$dest/SHA256-$stamp.txt" "$bucket/"
fi
echo "$(date -u) backup $stamp ok"
