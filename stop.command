#!/bin/bash
# Granite — stop the app (double-click this file in Finder).
# Stops the backend API and search worker that start.command started.
set -uo pipefail
cd "$(dirname "$0")"
RUNDIR="$(pwd)/.run"

stop_one() {
  local name="$1" pidfile="$2"
  if [ -f "$pidfile" ]; then
    local pid
    pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null
      echo "Stopped $name (pid $pid)."
    else
      echo "$name was not running."
    fi
    rm -f "$pidfile"
  else
    echo "$name was not running."
  fi
}

stop_one "backend" "$RUNDIR/backend.pid"
stop_one "search worker" "$RUNDIR/worker.pid"
echo "Granite stopped. You can close this window."
