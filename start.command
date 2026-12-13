#!/bin/bash
# Granite — start the app (double-click this file in Finder).
# Starts the backend API + search worker, builds the app if needed, and opens
# it in your browser. Everything keeps running in the background afterwards,
# so you can close this window. Use stop.command to shut it down.
set -uo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
RUNDIR="$ROOT/.run"
PORT=8766
URL="http://127.0.0.1:$PORT"

mkdir -p "$RUNDIR"
echo "Granite — starting local services..."

# --- Backend Python environment (created once, reused after) ---
if [ ! -x "$BACKEND/.venv/bin/python" ]; then
  echo "Setting up the backend for the first time — this can take a minute..."
  python3 -m venv "$BACKEND/.venv" || { echo "Could not find Python 3. Install it from python.org and try again."; exit 1; }
  "$BACKEND/.venv/bin/python" -m pip install --upgrade pip --quiet
  "$BACKEND/.venv/bin/pip" install -e "$BACKEND" --quiet
fi

# --- Database migrations (safe to run every time) ---
"$BACKEND/.venv/bin/granite" init || { echo "Could not prepare the database. See the message above."; exit 1; }

# --- First-time admin user setup if database is empty ---
if ! "$BACKEND/.venv/bin/python" -c "from app.core.config import Settings; from app.core.database import make_engine, make_sessions; from app.models import User; from sqlalchemy import select; engine = make_engine(Settings()); s = make_sessions(engine)(); count = len(s.scalars(select(User)).all()); s.close(); exit(0 if count > 0 else 1)" 2>/dev/null; then
  echo ""
  echo "===================================================================="
  echo "  First-Time Setup: No user accounts found."
  echo "  Please create your initial administrator account."
  echo "===================================================================="
  read -p "Enter Admin Email address (e.g. admin@example.com): " ADMIN_EMAIL
  if [ -n "$ADMIN_EMAIL" ]; then
    "$BACKEND/.venv/bin/granite" create-user --email "$ADMIN_EMAIL"
    echo ""
    read -p "Would you like to seed draft granite product categories? (y/n) [y]: " SEED_PROD
    SEED_PROD=${SEED_PROD:-y}
    if [[ "$SEED_PROD" =~ ^[Yy]$ ]]; then
      "$BACKEND/.venv/bin/granite" seed-products
    fi
  fi
  echo ""
fi

# --- Built app files (built once, rebuilt only if missing) ---
if [ ! -d "$FRONTEND/dist" ]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "Node.js/npm is required for the first-time build. Install it from nodejs.org and try again."
    exit 1
  fi
  echo "Building the app for the first time — this can take a minute..."
  (cd "$FRONTEND" && npm ci --silent && npm run build --silent) || { echo "Build failed. See the message above."; exit 1; }
fi

is_running() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

# --- Backend API (also serves the built app, same address) ---
if is_running "$RUNDIR/backend.pid"; then
  echo "Backend already running."
else
  # Matches the app's browser origin so sign-in and form submissions are accepted.
  GRANITE_ALLOWED_ORIGINS="[\"$URL\"]" \
    nohup "$BACKEND/.venv/bin/uvicorn" app.main:app --app-dir "$BACKEND" --host 127.0.0.1 --port "$PORT" \
    > "$RUNDIR/backend.log" 2>&1 &
  disown
  echo $! > "$RUNDIR/backend.pid"
  echo "Backend started."
fi

# --- Background search/collection worker ---
if is_running "$RUNDIR/worker.pid"; then
  echo "Search worker already running."
else
  nohup "$BACKEND/.venv/bin/python" -m app.worker > "$RUNDIR/worker.log" 2>&1 &
  disown
  echo $! > "$RUNDIR/worker.pid"
  echo "Search worker started."
fi

echo "Waiting for the backend to become ready..."
for _ in $(seq 1 20); do
  if curl -fsS "$URL/api/health" >/dev/null 2>&1; then break; fi
  sleep 0.5
done

open "$URL" >/dev/null 2>&1 || true

cat <<MSG

Granite is running at $URL
You can close this window — the app keeps running in the background.
To stop it later, double-click stop.command.
MSG
