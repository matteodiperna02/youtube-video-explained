#!/usr/bin/env bash
# Start everything needed to use the site in the browser:
#   dependencies (uv sync) -> .env -> Docker + MySQL -> migrations -> web server -> browser.
# Usage: scripts/start.sh [--no-browser] [--port 8000]
#   --no-browser  do not open the browser
# Ctrl+C stops the web server; MySQL keeps running (stop it with scripts/stop.sh).
set -euo pipefail

cd "$(dirname "$0")/.."

HOST=127.0.0.1
PORT=8000
OPEN_BROWSER=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-browser) OPEN_BROWSER=0 ;;
    --port) PORT="$2"; shift ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

# Value of KEY in .env (last match, no quotes), empty if missing or commented.
env_value() { grep -E "^$1=" .env 2>/dev/null | tail -n1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//' || true; }

# 1. uv and dependencies
command -v uv >/dev/null || fail "uv is not installed: https://docs.astral.sh/uv/"
info "Installing dependencies (uv sync)"
uv sync --quiet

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
uv run alembic upgrade head

# 4. Web server
if lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  fail "Port $PORT is busy: stop the other server or use --port <n>."
fi

URL="http://$HOST:$PORT/"
if [[ "$OPEN_BROWSER" == 1 ]]; then
  # Open the browser as soon as the server answers.
  (
    for _ in $(seq 1 60); do
      curl -fs -o /dev/null "$URL" && { open "$URL"; exit 0; }
      sleep 0.5
    done
  ) &
fi

info "Site: $URL   API docs: ${URL}docs   (Ctrl+C to stop)"
exec uv run uvicorn app.web.main:create_app --factory --reload --host "$HOST" --port "$PORT"
