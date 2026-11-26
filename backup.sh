#!/bin/sh
# Daily backup of the database and uploaded data. Cron example: 30 2 * * * /opt/nutriscan/backup.sh
set -eu
cd "$(dirname "$0")"; umask 077; mkdir -p backups; d=$(date +%F)
docker compose exec -T db pg_dump -U nutriscan -Fc nutriscan > "backups/db-$d.dump.tmp"
mv "backups/db-$d.dump.tmp" "backups/db-$d.dump"
docker compose exec -T app tar -C /data --exclude=./hf -czf - . > "backups/data-$d.tar.gz.tmp"
mv "backups/data-$d.tar.gz.tmp" "backups/data-$d.tar.gz"
# keep 30 days; also copy backups to a second machine
find backups -type f -mtime +30 -delete
docker compose exec -T app python admin.py purge-photos 7
