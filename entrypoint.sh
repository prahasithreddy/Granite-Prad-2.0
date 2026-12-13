#!/usr/bin/env bash
# Granite Buyer Intelligence — container entrypoint.
#
# Modes:
#   migrate  Apply database migrations and optionally bootstrap the admin account, then exit.
#   web      Run the FastAPI app (serves the API and the compiled frontend on one origin).
#   worker   Run the durable job worker (searches, page collection).
#   backup   Nightly SQLite backup loop writing into /app/backups.
#   all      Migrate, then run web + worker in one container (single-container use).
set -euo pipefail

APP_ROOT=/app
BACKEND_DIR="$APP_ROOT/backend"
MODE="${1:-all}"

cd "$BACKEND_DIR"
export PYTHONPATH="$BACKEND_DIR"
export PYTHONUNBUFFERED=1

DB_PATH="${GRANITE_DATABASE_PATH:-data/granite.sqlite3}"
mkdir -p "$(dirname "$DB_PATH")"

log() { echo "[entrypoint] $*"; }

run_migrations() {
  log "applying database migrations..."
  granite init
}

bootstrap_admin() {
  local email="${GRANITE_ADMIN_EMAIL:-}"
  local password="${GRANITE_ADMIN_PASSWORD:-}"
  if [ -z "$email" ]; then
    log "GRANITE_ADMIN_EMAIL not set; skipping admin bootstrap."
    return 0
  fi
  if [ -z "$password" ]; then
    log "GRANITE_ADMIN_PASSWORD not set; skipping admin bootstrap."
    return 0
  fi
  python - "$email" "$password" <<'PY'
import sys

from sqlalchemy import select

from app.core.config import Settings
from app.core.database import make_engine, make_sessions
from app.core.security import hasher
from app.models import User
from app.services.audit import audit

email = sys.argv[1].strip().lower()
password = sys.argv[2]

if len(password) < 12:
    print("[entrypoint] admin password must be at least 12 characters; skipping bootstrap.", flush=True)
    raise SystemExit(0)

engine = make_engine(Settings())
with make_sessions(engine)() as db:
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        # Never reset a password on an existing account at boot. Use
        # `docker compose exec granite granite create-user` / disable-user instead.
        print(f"[entrypoint] account {email} already exists; password left unchanged.", flush=True)
    else:
        user = User(email=email, password_hash=hasher.hash(password), role="admin")
        db.add(user)
        db.flush()
        audit(db, user.id, "user.created_locally", "user", user.id)
        db.commit()
        print(f"[entrypoint] created admin account {email}.", flush=True)
PY
}

run_backup() {
  mkdir -p /app/backups
  while true; do
    log "running daily backup..."
    granite backup "/app/backups/granite-$(date -u +%Y-%m-%d).sqlite3" || log "backup failed; will retry tomorrow."
    # Keep 14 daily snapshots on disk.
    find /app/backups -maxdepth 1 -name 'granite-*.sqlite3' -mtime +14 -delete 2>/dev/null || true
    sleep 86400
  done
}

case "$MODE" in
  migrate)
    run_migrations
    bootstrap_admin
    log "migrations complete."
    ;;
  web)
    exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
    ;;
  worker)
    exec python -m app.worker
    ;;
  backup)
    run_backup
    ;;
  all)
    run_migrations
    bootstrap_admin
    python -m app.worker &
    WORKER_PID=$!
    trap 'kill "$WORKER_PID" 2>/dev/null || true' TERM INT
    uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
    ;;
  /*)
    # An absolute path is executed directly (e.g. /app/backup-loop.sh).
    exec "$MODE"
    ;;
  *)
    echo "unknown mode: $MODE" >&2
    exit 64
    ;;
esac
