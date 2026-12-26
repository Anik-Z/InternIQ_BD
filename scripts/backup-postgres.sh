#!/usr/bin/env sh
set -eu
: "${POSTGRES_USER:=interniq}"
: "${POSTGRES_DB:=interniq}"
mkdir -p backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "backups/interniq-${stamp}.dump"
echo "Backup created: backups/interniq-${stamp}.dump"
