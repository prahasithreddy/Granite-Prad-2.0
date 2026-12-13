#!/usr/bin/env bash
# Nightly SQLite backup with optional off-site sync.
#
# Runs inside the `backup` container. Local snapshots always land in
# /app/backups. If RCLONE_CONFIG is set (or a remote named "offsite" is
# configured), snapshots are also copied off the server.
set -uo pipefail

BACKUP_DIR=/app/backups
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
mkdir -p "$BACKUP_DIR"

log() { echo "[backup] $*"; }

copy_offsite() {
  if ! command -v rclone >/dev/null 2>&1; then
    return 0
  fi
  if ! rclone listremotes 2>/dev/null | grep -q "offsite:"; then
    log "no 'offsite' rclone remote configured; skipping off-site copy."
    return 0
  fi
  if rclone copy "$BACKUP_DIR" "offsite:granite-backups" --include 'granite-*.sqlite3' 2>/dev/null; then
    log "off-site copy complete."
  else
    log "off-site copy failed; the local snapshot is still safe."
  fi
}

while true; do
  log "creating snapshot..."
  STAMP="$(date -u +%Y-%m-%d)"
  TARGET="$BACKUP_DIR/granite-$STAMP.sqlite3"
  # `granite backup` refuses to overwrite, so clear a same-day re-run first.
  rm -f "$TARGET"
  if granite backup "$TARGET"; then
    log "snapshot written: granite-$STAMP.sqlite3"
    copy_offsite
    find "$BACKUP_DIR" -maxdepth 1 -name 'granite-*.sqlite3' -mtime "+$RETENTION_DAYS" -delete 2>/dev/null || true
  else
    log "snapshot failed; will retry on the next run."
  fi
  sleep 86400
done
