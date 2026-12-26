#!/usr/bin/env sh
set -eu
if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then echo "Usage: $0 backups/file.sql" >&2; exit 2; fi
: "${POSTGRES_USER:=interniq}"
: "${POSTGRES_DB:=interniq}"
echo "WARNING: this replaces the target database contents."
read -r -p "Type RESTORE to continue: " answer
[ "$answer" = "RESTORE" ] || exit 1
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" < "$1"
echo "Restore completed."
