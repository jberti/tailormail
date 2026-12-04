#!/bin/sh
# Daily PostgreSQL backup with retention.
#   PGHOST PGUSER PGPASSWORD PGDATABASE   connection (standard libpq variables)
#   BACKUP_DIR                            where dumps go (default /backups)
#   BACKUP_RETENTION_DAYS                 delete dumps older than this (default 14)
#   BACKUP_HOUR                           UTC hour of the daily run (default 3)
#   BACKUP_ONCE=1                         take one backup now and exit (used for tests and manual runs)
set -eu

DIR="${BACKUP_DIR:-/backups}"
KEEP="${BACKUP_RETENTION_DAYS:-14}"
HOUR="${BACKUP_HOUR:-3}"
mkdir -p "$DIR"

backup() {
  stamp="$(date -u +%Y%m%d-%H%M%S)"
  target="$DIR/tailormail-$stamp.dump"
  # Write to a temporary name first so a half-written file is never mistaken for a backup.
  if pg_dump --format=custom --file="$target.partial"; then
    mv "$target.partial" "$target"
    echo "backup ok: $target"
  else
    rm -f "$target.partial"
    echo "backup FAILED" >&2
    return 1
  fi
  find "$DIR" -name 'tailormail-*.dump' -type f -mtime "+$KEEP" -print -delete
}

if [ "${BACKUP_ONCE:-0}" = "1" ]; then
  backup
  exit $?
fi

while true; do
  now="$(date -u +%s)"
  today="$(date -u +%Y-%m-%d)"
  next="$(date -u -d "$today ${HOUR}:00:00" +%s 2>/dev/null || echo $((now + 86400)))"
  [ "$next" -le "$now" ] && next=$((next + 86400))
  echo "next backup in $((next - now)) seconds"
  sleep $((next - now))
  backup || true
done
