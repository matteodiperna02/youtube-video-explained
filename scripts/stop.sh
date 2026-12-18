#!/usr/bin/env bash
# Stop what scripts/start.sh started.
# Usage: scripts/stop.sh [--wipe]      (PORT=8765 scripts/stop.sh if started with --port 8765)
#   --wipe  also delete the MySQL data (docker volume): accounts and history are lost
set -euo pipefail

cd "$(dirname "$0")/.."

PORT="${PORT:-8000}"
FRONTEND_PORT=5173

# API and Vite servers, if they are still running in another terminal.
for p in "$PORT" "$FRONTEND_PORT"; do
  pids="$(lsof -tiTCP:"$p" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    echo "==> Stopping the server on port $p"
    kill $pids
  fi
done

if ! docker info >/dev/null 2>&1; then
  echo "==> Docker is not running: nothing else to stop."
  exit 0
fi

if [[ "${1:-}" == "--wipe" ]]; then
  read -r -p "Delete all MySQL data (accounts, history)? [y/N] " answer
  [[ "$answer" == [yY] ]] || { echo "Cancelled."; exit 1; }
  echo "==> Stopping MySQL and deleting its data"
  docker compose down -v
else
  echo "==> Stopping MySQL (data kept)"
  docker compose down
fi
