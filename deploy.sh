#!/usr/bin/env bash
# Granite Buyer Intelligence — one-command VPS deployment.
#
# Usage (run as root on a fresh Ubuntu/Debian server):
#   ./deploy.sh                       # interactive; prompts for the domain
#   ./deploy.sh granite.example.com   # non-interactive; pre-fills the domain
#
# Or, from a checkout of this repository on the server:
#   sudo ./deploy.sh
#
# What it does:
#   1. Installs Docker Engine + the Compose plugin (if missing).
#   2. Enables the Docker service.
#   3. Writes /opt/granite/.env from .env.production.example (if absent).
#   4. Builds the image and starts the stack.
#   5. Waits for the health check and prints the public URL.
set -euo pipefail

APP_NAME=granite
APP_DIR="${APP_DIR:-/opt/granite}"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE="docker compose -f ${APP_DIR}/docker-compose.yml"

# Optional positional argument: the public hostname to deploy on.
DOMAIN_ARG="${1:-}"

log()  { echo "==> $*"; }
warn() { echo "!!! $*" >&2; }
die()  { echo "xxx $*" >&2; exit 1; }

if [ "$(id -u)" -ne 0 ]; then
  die "Run as root: sudo $0"
fi

# ---------------------------------------------------------------------------
# 1. Docker
# ---------------------------------------------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  log "Installing Docker Engine..."
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/${ID} ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io \
    docker-buildx-plugin docker-compose-plugin
  log "Docker installed."
else
  log "Docker already present: $(docker --version)"
fi

if ! docker compose version >/dev/null 2>&1; then
  die "Docker Compose v2 plugin is missing. Install docker-compose-plugin and re-run."
fi

log "Enabling and starting the Docker service..."
systemctl enable --now docker >/dev/null 2>&1 || true

# ---------------------------------------------------------------------------
# 2. Application files
# ---------------------------------------------------------------------------
if [ "$SOURCE_DIR" != "$APP_DIR" ]; then
  log "Copying application to ${APP_DIR}..."
  mkdir -p "$APP_DIR"
  if command -v rsync >/dev/null 2>&1; then
    # `.env` is excluded so --delete never destroys server-side secrets.
    rsync -a --delete \
      --exclude '.git' --exclude '.env' --exclude 'backend/.venv' \
      --exclude 'frontend/node_modules' --exclude 'frontend/dist' \
      --exclude 'backend/data' --exclude '.run' \
      "$SOURCE_DIR/" "$APP_DIR/"
  else
    cp -a "$SOURCE_DIR/." "$APP_DIR/"
    rm -rf "$APP_DIR/.git" "$APP_DIR/backend/.venv" "$APP_DIR/frontend/node_modules" \
           "$APP_DIR/frontend/dist" "$APP_DIR/backend/data" "$APP_DIR/.run"
  fi
fi

cd "$APP_DIR"

# ---------------------------------------------------------------------------
# 3. Environment file
# ---------------------------------------------------------------------------
if [ ! -f .env ]; then
  log "Creating .env from .env.production.example"
  cp .env.production.example .env
  chmod 600 .env
  NEW_ENV=1
else
  NEW_ENV=0
fi

# Apply (or update) the domain without touching any other secret.
if [ -n "$DOMAIN_ARG" ]; then
  if grep -q '^DOMAIN=' .env; then
    # `-i.bak` works on both GNU sed (Linux) and BSD sed (macOS).
    sed -i.bak "s|^DOMAIN=.*|DOMAIN=${DOMAIN_ARG}|" .env && rm -f .env.bak
  else
    printf 'DOMAIN=%s\n' "$DOMAIN_ARG" >> .env
  fi
  log "DOMAIN set to ${DOMAIN_ARG}"
fi

if [ "$NEW_ENV" = "1" ]; then
  echo
  echo "  IMPORTANT: edit ${APP_DIR}/.env now and set:"
  echo "    DOMAIN                 -> your hostname (A record must point here)"
  echo "    ACME_EMAIL             -> your email"
  echo "    GRANITE_ADMIN_EMAIL    -> first admin login"
  echo "    GRANITE_ADMIN_PASSWORD -> 12+ characters"
  echo
  read -r -p "  Press Enter once you have edited ${APP_DIR}/.env..." _
fi

# Validate the essentials before starting anything.
# Read DOMAIN without sourcing the whole file: sourcing in bash would
# mangle values containing `$`, backticks or spaces (e.g. a password).
DOMAIN="$(sed -n 's/^DOMAIN=//p' .env | tail -1 | tr -d '"'\''[:space:]')"
export DOMAIN
[ -n "$DOMAIN" ] || die "DOMAIN is not set in ${APP_DIR}/.env"
if ! grep -qE '^ACME_EMAIL=.+' .env; then
  warn "ACME_EMAIL is not set; Caddy will use a default contact address."
fi
if ! grep -qE '^GRANITE_ADMIN_PASSWORD=.+' .env; then
  warn "GRANITE_ADMIN_PASSWORD is empty — no admin account will be created."
  warn "Create one later with:  docker compose exec granite granite create-user --email YOU@EMAIL"
elif grep -E '^GRANITE_ADMIN_PASSWORD=.*CHANGE-ME' .env >/dev/null; then
  die "GRANITE_ADMIN_PASSWORD is still the placeholder."
  die "Edit ${APP_DIR}/.env and set a real password (12+ characters), then re-run."
fi
if grep -E '^GRANITE_ADMIN_EMAIL=.*(your\.email|example\.com)' .env >/dev/null; then
  die "GRANITE_ADMIN_EMAIL is still a placeholder."
  die "Edit ${APP_DIR}/.env and set the real admin email, then re-run."
fi

# ---------------------------------------------------------------------------
# 4. Build and start
# ---------------------------------------------------------------------------
log "Building the image (first build takes a few minutes)..."
$COMPOSE build

log "Starting the stack..."
$COMPOSE up -d --remove-orphans

# ---------------------------------------------------------------------------
# 5. Verify
# ---------------------------------------------------------------------------
log "Waiting for the API health check..."
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
  log "API is healthy."
else
  warn "API did not become healthy. Recent logs:"
  $COMPOSE logs --tail=40 granite migrate || true
  exit 1
fi

log "Waiting for the HTTPS certificate..."
for _ in $(seq 1 45); do
  if curl -fsS "https://${DOMAIN}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 4
done

cat <<MSG

  Granite is deployed.

    URL      https://${DOMAIN}
    API      https://${DOMAIN}/api/health
    Logs     cd ${APP_DIR} && docker compose logs -f granite worker
    Update   cd ${APP_DIR} && git pull && ./deploy.sh
    Backup   cd ${APP_DIR} && docker compose exec backup ls -la /app/backups

MSG
  