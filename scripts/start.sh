#!/usr/bin/env bash
# Start everything needed to use the site in the browser:
#   dependencies (uv sync, npm ci) -> .env -> Docker + MySQL -> migrations -> servers -> browser.
# Usage: scripts/start.sh [--prod] [--no-browser] [--port 8000]
#   (default)     development: API on :8000 with reload + Vite on :5173 (open this one)
#   --prod        build the frontend once and let the API serve it, on one port
#   --no-browser  do not open the browser
#   --port <n>    port of the API (default 8000)
# Ctrl+C stops the servers; MySQL keeps running (stop it with scripts/stop.sh).
set -euo pipefail

cd "$(dirname "$0")/.."

HOST=127.0.0.1
PORT=8000
FRONTEND_PORT=5173
OPEN_BROWSER=1
PROD=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-browser) OPEN_BROWSER=0 ;;
    --prod) PROD=1 ;;
    --port) PORT="$2"; shift ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

# Value of KEY in .env (last match, no quotes), empty if missing or commented.
env_value() { grep -E "^$1=" .env 2>/dev/null | tail -n1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//' || true; }

# 1. Tools and dependencies
command -v uv >/dev/null || fail "uv is not installed: https://docs.astral.sh/uv/"
command -v npm >/dev/null || fail "Node.js is not installed (version 22 or newer): https://nodejs.org/"
node_major="$(node -p 'process.versions.node.split(".")[0]')"
[[ "$node_major" -ge 22 ]] || fail "Node.js $node_major is too old: version 22 or newer is needed."

info "Installing backend dependencies (uv sync)"
(cd backend && uv sync --quiet)

# npm ci only when node_modules is missing or older than the lock file.
if [[ ! -d frontend/node_modules || frontend/package-lock.json -nt frontend/node_modules ]]; then
  info "Installing frontend dependencies (npm ci)"
  (cd frontend && npm ci --no-audit --no-fund --loglevel=error)
  touch frontend/node_modules
fi

# 2. .env
if [[ ! -f .env ]]; then
  cp .env.example .env
  warn ".env created from .env.example: set OPENAI_API_KEY and the MySQL passwords, then run again."
  exit 1
fi
[[ -n "$(env_value OPENAI_API_KEY)" ]] || warn "OPENAI_API_KEY is empty in .env: pages work, new analyses will fail."

# 3. Docker + MySQL + migrations
# The site needs MySQL: accounts, history and jobs live there.
[[ -n "$(env_value DATABASE_URL)" ]] || fail "Set DATABASE_URL in .env (see .env.example)."
command -v docker >/dev/null || fail "Docker is not installed: https://www.docker.com/products/docker-desktop/"
if ! docker info >/dev/null 2>&1; then
  info "Starting Docker Desktop"
  open -a Docker 2>/dev/null || fail "Cannot start Docker: open Docker Desktop by hand."
  for _ in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 2; done
  docker info >/dev/null 2>&1 || fail "Docker did not start within 2 minutes."
fi

info "Starting MySQL (docker compose up -d db)"
docker compose up -d db >/dev/null

info "Waiting for MySQL to be healthy"
for _ in $(seq 1 60); do
  status="$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q db)" 2>/dev/null || echo starting)"
  [[ "$status" == healthy ]] && break
  sleep 2
done
[[ "$status" == healthy ]] || fail "MySQL is not healthy (see: docker compose logs db)."

info "Applying migrations (alembic upgrade head)"
(cd backend && uv run alembic upgrade head)

# 4. Servers
port_free() { ! lsof -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }
port_free "$PORT" || fail "Port $PORT is busy: stop the other server (scripts/stop.sh) or use --port <n>."
API="http://$HOST:$PORT"

if [[ "$PROD" == 1 ]]; then
  info "Building the frontend (npm run build)"
  (cd frontend && npm run build --silent)
  export FRONTEND_DIST="$PWD/frontend/dist"
  URL="$API/"
else
  port_free "$FRONTEND_PORT" || fail "Port $FRONTEND_PORT is busy: stop the other Vite server (scripts/stop.sh)."
  URL="http://$HOST:$FRONTEND_PORT/"
fi

if [[ "$OPEN_BROWSER" == 1 ]]; then
  # Open the browser as soon as the site answers.
  (
    for _ in $(seq 1 120); do
      curl -fs -o /dev/null "$URL" && { open "$URL"; exit 0; }
      sleep 0.5
    done
  ) &
fi

if [[ "$PROD" == 1 ]]; then
  info "Site: $URL   API docs: $API/docs   (Ctrl+C to stop)"
  cd backend
  exec uv run uvicorn app.web.main:create_app --factory --host "$HOST" --port "$PORT"
fi

# Development: two servers; Ctrl+C (or either one stopping) stops both.
(cd backend && exec uv run uvicorn app.web.main:create_app --factory --reload --host "$HOST" --port "$PORT") &
api_pid=$!
(cd frontend && BACKEND_URL="$API" exec npm run dev --silent) &
web_pid=$!

stop_all() {
  trap - INT TERM EXIT
  kill "$api_pid" "$web_pid" 2>/dev/null || true
  # uv and npm forward the signal; this catches a child left behind.
  # Both ports were free at start, so whatever listens there is ours.
  sleep 1
  for p in "$PORT" "$FRONTEND_PORT"; do
    pids="$(lsof -tiTCP:"$p" -sTCP:LISTEN 2>/dev/null || true)"
    [[ -z "$pids" ]] || kill $pids 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap 'stop_all; exit 0' INT TERM
trap stop_all EXIT

info "Site: $URL   API: $API   API docs: $API/docs   (Ctrl+C to stop)"
# bash 3.2 (macOS) has no `wait -n`: poll until one of the two servers ends.
while kill -0 "$api_pid" 2>/dev/null && kill -0 "$web_pid" 2>/dev/null; do
  sleep 1
done
warn "A server stopped: stopping the other one."
