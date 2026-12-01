#!/usr/bin/env sh
set -eu
project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$project_root"
umask 077
backup_name="vinafood_$(date -u +%Y%m%dT%H%M%SZ).archive.gz"
mkdir -p data/backups
docker compose exec -T mongo sh -c 'umask 077; mkdir -p /data/backup; mongodump --quiet --host localhost --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --db "$MONGO_DB" --archive="/data/backup/$1" --gzip' sh "$backup_name"
docker compose cp "mongo:/data/backup/$backup_name" "data/backups/$backup_name"
chmod 600 "data/backups/$backup_name"
printf '%s\n' "Backup saved to data/backups/$backup_name"
